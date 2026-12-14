"""Testes unitários do verificador pós-deploy no AWS ECS Express Mode."""

import json
from typing import Any, Dict, List
from unittest.mock import MagicMock

import pytest

from scripts import verify_ecs_express_deploy as verifier


def _fake_service_payload(
    image: str,
    endpoint: str = "tc-abc123.ecs.us-east-1.on.aws",
    env: List[Dict[str, str]] | None = None,
    status_code: str = "ACTIVE",
) -> Dict[str, Any]:
    """Monta resposta simulada da API describe-express-gateway-service."""
    primary: Dict[str, Any] = {"image": image, "containerPort": 8000}
    if env is not None:
        primary["environment"] = env
    return {
        "service": {
            "cluster": "arn:aws:ecs:us-east-1:123456789012:cluster/tcc-cluster",
            "status": {"statusCode": status_code},
            "activeConfigurations": [
                {
                    "primaryContainer": primary,
                    "ingressPaths": [{"accessType": "PUBLIC", "endpoint": endpoint}],
                }
            ],
        }
    }


def test_build_primary_container_payload_preserva_env_existente() -> None:
    """Garante preservação das variáveis Terraform (ex.: ENABLE_CLOUDWATCH_EMF)."""
    svc = _fake_service_payload(
        image="ecr/api:old",
        env=[
            {"name": "MODEL_PATH", "value": "/app/models/enem.pkl"},
            {"name": "ENABLE_CLOUDWATCH_EMF", "value": "true"},
        ],
    )
    payload = verifier.build_primary_container_payload(
        service_data=svc,
        image_uri="ecr/api:new-sha",
        container_port=8000,
        default_env=[{"name": "MODEL_PATH", "value": "/app/models/enem.pkl"}],
    )
    assert payload["image"] == "ecr/api:new-sha"
    assert payload["containerPort"] == 8000
    assert {"name": "ENABLE_CLOUDWATCH_EMF", "value": "true"} in payload["environment"]


def test_deploy_and_verify_ignora_com_sucesso_quando_ecs_desligado(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Respeita trava FinOps (create_ecs=false) retornando 0 quando serviço não existe."""

    def _raise_missing(_args: Any) -> Dict[str, Any]:
        raise RuntimeError("ServiceNotFoundException")

    monkeypatch.setattr(verifier, "_run_aws_json", _raise_missing)
    rc = verifier.deploy_and_verify(
        service_arn="arn:aws:ecs:us-east-1:123:service/c/api",
        image_uri="ecr/api:sha",
        mode="api",
    )
    assert rc == 0


def test_deploy_and_verify_falha_imediatamente_em_rollback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Interrompe pipeline caso o ECS entre em rollback ou falha de deployment."""
    nova_img = "ecr/api:new-sha"

    def _fake_aws(args: Any) -> Dict[str, Any]:
        cmd = args[1]
        if cmd == "describe-express-gateway-service":
            return _fake_service_payload(image="ecr/api:old-sha")
        if cmd == "update-express-gateway-service":
            return {"service": {}}
        if cmd == "list-service-deployments":
            return {
                "serviceDeployments": [
                    {
                        "serviceDeploymentArn": "arn:dep/1",
                        "createdAt": "2026-12-14T10:00:00Z",
                        "status": "ROLLBACK_IN_PROGRESS",
                    }
                ]
            }
        if cmd == "describe-service-deployments":
            return {
                "serviceDeployments": [
                    {"status": "ROLLBACK_IN_PROGRESS", "statusReason": "Health check failed"}
                ]
            }
        raise AssertionError(f"Comando inesperado: {args}")

    monkeypatch.setattr(verifier, "_run_aws_json", _fake_aws)
    with pytest.raises(RuntimeError, match="ROLLBACK_IN_PROGRESS"):
        verifier.deploy_and_verify(
            service_arn="arn:aws:ecs:us-east-1:123:service/c/api",
            image_uri=nova_img,
            mode="api",
            timeout_seconds=1,
            poll_interval=2,
        )


def test_deploy_and_verify_valida_health_e_sha256_pos_deploy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Confirma sucesso apenas após imagem ativa + HTTPS /health com SHA-256 oficial."""
    nova_img = "ecr/api:new-sha"
    sha_oficial = "45cbece25905770af717583e9118e13ca04f1c5468c6bb50395f27a7405864f1"
    chamadas = {"describe": 0}

    def _fake_aws(args: Any) -> Dict[str, Any]:
        cmd = args[1]
        if cmd == "describe-express-gateway-service":
            chamadas["describe"] += 1
            img = "ecr/api:old-sha" if chamadas["describe"] < 2 else nova_img
            return _fake_service_payload(image=img)
        if cmd == "update-express-gateway-service":
            return {"service": {}}
        if cmd == "list-service-deployments":
            return {
                "serviceDeployments": [
                    {
                        "serviceDeploymentArn": "arn:dep/2",
                        "createdAt": "2026-12-14T10:05:00Z",
                        "status": "SUCCESSFUL" if chamadas["describe"] >= 2 else "IN_PROGRESS",
                    }
                ]
            }
        raise AssertionError(f"Comando inesperado: {args}")

    def _fake_urlopen(url: str, timeout: int = 10) -> MagicMock:
        resp = MagicMock()
        resp.status = 200
        if url.endswith("/health"):
            payload = {
                "status": "healthy",
                "model_loaded": True,
                "artifact_sha256": sha_oficial,
            }
        else:
            payload = {"cenario_aprovado": "cenario_5_sensibilidade_tp_escola_8"}
        resp.read.return_value = json.dumps(payload).encode("utf-8")
        resp.__enter__.return_value = resp
        return resp

    monkeypatch.setattr(verifier, "_run_aws_json", _fake_aws)
    monkeypatch.setattr(verifier.urllib.request, "urlopen", _fake_urlopen)
    monkeypatch.setattr(verifier.time, "sleep", lambda _s: None)

    rc = verifier.deploy_and_verify(
        service_arn="arn:aws:ecs:us-east-1:123:service/c/api",
        image_uri=nova_img,
        mode="api",
        expected_sha256=sha_oficial,
        timeout_seconds=10,
        poll_interval=1,
    )
    assert rc == 0
    assert chamadas["describe"] >= 2


def test_deploy_and_verify_falha_quando_sha256_https_diverge(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rejeita deploy se endpoint HTTPS responder com SHA-256 antigo/divergente."""
    nova_img = "ecr/api:new-sha"

    def _fake_aws(args: Any) -> Dict[str, Any]:
        cmd = args[1]
        if cmd == "describe-express-gateway-service":
            return _fake_service_payload(image=nova_img)
        if cmd == "update-express-gateway-service":
            return {"service": {}}
        if cmd == "list-service-deployments":
            return {"serviceDeployments": [{"status": "SUCCESSFUL", "createdAt": "2026"}]}
        raise AssertionError(f"Comando inesperado: {args}")

    def _fake_urlopen(_url: str, timeout: int = 10) -> MagicMock:
        resp = MagicMock()
        resp.status = 200
        resp.read.return_value = json.dumps(
            {
                "status": "healthy",
                "model_loaded": True,
                "artifact_sha256": "hash_errado",
            }
        ).encode("utf-8")
        resp.__enter__.return_value = resp
        return resp

    monkeypatch.setattr(verifier, "_run_aws_json", _fake_aws)
    monkeypatch.setattr(verifier.urllib.request, "urlopen", _fake_urlopen)
    monkeypatch.setattr(verifier.time, "sleep", lambda _s: None)

    with pytest.raises(TimeoutError, match="SHA-256 divergente"):
        verifier.deploy_and_verify(
            service_arn="arn:aws:ecs:us-east-1:123:service/c/api",
            image_uri=nova_img,
            mode="api",
            expected_sha256="hash_esperado",
            timeout_seconds=1,
            poll_interval=2,
        )


def test_deploy_and_verify_grafana_express_mode_valida_api_health(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valida deploy do Grafana no ECS Express Mode verificando /api/health (porta 3000)."""
    nova_img = "ecr/grafana:new-sha"

    def _fake_aws(args: Any) -> Dict[str, Any]:
        cmd = args[1]
        if cmd == "describe-express-gateway-service":
            return _fake_service_payload(
                image=nova_img,
                endpoint="gf-123.ecs.us-east-1.on.aws",
            )
        if cmd == "update-express-gateway-service":
            return {"service": {}}
        if cmd == "list-service-deployments":
            return {"serviceDeployments": [{"status": "SUCCESSFUL", "createdAt": "2026"}]}
        raise AssertionError(f"Comando inesperado: {args}")

    def _fake_urlopen(url: str, timeout: int = 10) -> MagicMock:
        assert url == "https://gf-123.ecs.us-east-1.on.aws/api/health"
        resp = MagicMock()
        resp.status = 200
        resp.read.return_value = json.dumps({"database": "ok"}).encode("utf-8")
        resp.__enter__.return_value = resp
        return resp

    monkeypatch.setattr(verifier, "_run_aws_json", _fake_aws)
    monkeypatch.setattr(verifier.urllib.request, "urlopen", _fake_urlopen)
    monkeypatch.setattr(verifier.time, "sleep", lambda _s: None)

    rc = verifier.deploy_and_verify(
        service_arn="arn:aws:ecs:us-east-1:123:service/c/grafana",
        image_uri=nova_img,
        mode="grafana",
        timeout_seconds=5,
        poll_interval=1,
    )
    assert rc == 0


def test_deploy_prometheus_standard_service_atualiza_containers_e_ignora_inativo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Atualiza ambas as imagens (prometheus + sidecars sd) e respeita trava FinOps."""
    monkeypatch.setattr(
        verifier,
        "_run_aws_json",
        lambda _args: {"services": []},
    )
    assert (
        verifier.deploy_prometheus_standard_service(
            service_arn="arn:aws:ecs:us-east-1:123:service/c/tcc-prometheus",
            prometheus_image_uri="ecr/prom:sha1",
            sd_image_uri="ecr/prom-sd:sha1",
        )
        == 0
    )

    registered_tds: List[Dict[str, Any]] = []

    def _fake_aws_active(args: Any) -> Dict[str, Any]:
        cmd = args[1]
        if cmd == "describe-services":
            return {
                "services": [
                    {
                        "status": "ACTIVE",
                        "taskDefinition": "arn:td:1",
                        "deployments": [
                            {
                                "status": "PRIMARY",
                                "taskDefinition": "arn:td:2",
                                "rolloutState": "COMPLETED",
                            }
                        ],
                    }
                ]
            }
        if cmd == "describe-task-definition":
            return {
                "taskDefinition": {
                    "family": "prom",
                    "taskDefinitionArn": "arn:td:1",
                    "revision": 1,
                    "status": "ACTIVE",
                    "containerDefinitions": [
                        {"name": "prometheus-sd-init", "image": "ecr/prom-sd:old"},
                        {"name": "prometheus-sd", "image": "ecr/prom-sd:old"},
                        {"name": "prometheus", "image": "ecr/prom:old"},
                    ],
                }
            }
        if cmd == "register-task-definition":
            payload = json.loads(args[3])
            registered_tds.append(payload)
            return {"taskDefinition": {"taskDefinitionArn": "arn:td:2"}}
        if cmd == "update-service":
            return {"service": {}}
        raise AssertionError(f"Comando inesperado: {args}")

    monkeypatch.setattr(verifier, "_run_aws_json", _fake_aws_active)
    monkeypatch.setattr(verifier.time, "sleep", lambda _s: None)
    rc = verifier.deploy_prometheus_standard_service(
        service_arn="arn:aws:ecs:us-east-1:123:service/c/tcc-prometheus",
        prometheus_image_uri="ecr/prom:new",
        sd_image_uri="ecr/prom-sd:new",
        timeout_seconds=5,
        poll_interval=1,
    )
    assert rc == 0
    imgs = {c["name"]: c["image"] for c in registered_tds[0]["containerDefinitions"]}
    assert imgs == {
        "prometheus-sd-init": "ecr/prom-sd:new",
        "prometheus-sd": "ecr/prom-sd:new",
        "prometheus": "ecr/prom:new",
    }
