"""Utilitário de deploy e verificação pós-deploy para AWS ECS Express Mode.

Preserva variáveis de ambiente configuradas pelo Terraform, dispara atualização
do container, monitora estado do deployment/rollback e valida o endpoint HTTPS.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

ROLLBACK_FAILURE_STATUSES = {
    "ROLLBACK_REQUESTED",
    "ROLLBACK_IN_PROGRESS",
    "ROLLBACK_SUCCESSFUL",
    "ROLLBACK_FAILED",
    "STOP_REQUESTED",
    "STOPPED",
}


def _run_aws_json(args: Sequence[str]) -> Dict[str, Any]:
    """Executa comando AWS CLI retornando o JSON decodificado."""
    proc = subprocess.run(
        ["aws", *args, "--output", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Falha ao executar aws {' '.join(args)}: {proc.stderr.strip() or proc.stdout.strip()}"
        )
    data = json.loads(proc.stdout or "{}")
    if not isinstance(data, dict):
        raise RuntimeError(f"Resposta inesperada do AWS CLI para {' '.join(args)}.")
    return data


def build_primary_container_payload(
    service_data: Dict[str, Any],
    image_uri: str,
    container_port: int,
    default_env: List[Dict[str, str]],
) -> Dict[str, Any]:
    """Constrói payload primaryContainer preservando variáveis atuais do serviço."""
    service = service_data.get("service") or {}
    active_configs = service.get("activeConfigurations") or []
    current_env: List[Dict[str, str]] = []
    if active_configs and isinstance(active_configs[0], dict):
        pc = active_configs[0].get("primaryContainer") or {}
        raw_env = pc.get("environment") or []
        if isinstance(raw_env, list) and raw_env:
            current_env = [
                {"name": str(item["name"]), "value": str(item["value"])}
                for item in raw_env
                if isinstance(item, dict) and "name" in item and "value" in item
            ]

    return {
        "image": image_uri,
        "containerPort": container_port,
        "environment": current_env if current_env else default_env,
    }


def extract_service_state(service_data: Dict[str, Any]) -> tuple[str, List[str], str]:
    """Extrai statusCode, imagens ativas e URL HTTPS pública do Express Gateway."""
    service = service_data.get("service") or {}
    status_code = str((service.get("status") or {}).get("statusCode", ""))
    active_configs = service.get("activeConfigurations") or []

    active_images: List[str] = []
    endpoint = ""
    for cfg in active_configs:
        if not isinstance(cfg, dict):
            continue
        img = str((cfg.get("primaryContainer") or {}).get("image", ""))
        if img:
            active_images.append(img)
        if not endpoint:
            ingress = cfg.get("ingressPaths") or []
            if ingress and isinstance(ingress[0], dict):
                raw_ep = str(ingress[0].get("endpoint", "")).strip()
                if raw_ep:
                    endpoint = raw_ep if raw_ep.startswith("https://") else f"https://{raw_ep}"

    return status_code, active_images, endpoint


def _check_latest_deployment_status(
    service_arn: str,
    cluster_arn: str,
) -> tuple[Optional[str], str]:
    """Consulta o deployment mais recente no ECS sem falhar se a API não responder."""
    if not cluster_arn:
        return None, ""
    try:
        listed = _run_aws_json(
            [
                "ecs",
                "list-service-deployments",
                "--service",
                service_arn,
                "--cluster",
                cluster_arn,
            ]
        )
        deployments = listed.get("serviceDeployments") or []
        valid = [d for d in deployments if isinstance(d, dict)]
        if not valid:
            return None, ""
        latest = max(valid, key=lambda d: str(d.get("createdAt", "")))
        status_str = str(latest.get("status", ""))
        reason = str(latest.get("statusReason", ""))
        arn = str(latest.get("serviceDeploymentArn", ""))
        if status_str in ROLLBACK_FAILURE_STATUSES and arn:
            try:
                described = _run_aws_json(
                    [
                        "ecs",
                        "describe-service-deployments",
                        "--service-deployment-arns",
                        arn,
                    ]
                )
                details = (described.get("serviceDeployments") or [{}])[0]
                if isinstance(details, dict):
                    reason = str(details.get("statusReason", reason))
            except RuntimeError:
                pass
        return status_str or None, reason
    except RuntimeError:
        return None, ""


def verify_http_endpoint(
    base_url: str,
    mode: str,
    expected_sha256: str = "",
) -> tuple[bool, str]:
    """Executa smoke test HTTP(S) pós-deploy para API ou Frontend Streamlit."""
    base = base_url.rstrip("/")
    try:
        if mode == "api":
            with urllib.request.urlopen(f"{base}/health", timeout=10) as resp:
                if resp.status != 200:
                    return False, f"/health retornou HTTP {resp.status}"
                health = json.loads(resp.read().decode("utf-8"))
            if health.get("status") != "healthy" or health.get("model_loaded") is not True:
                return False, f"/health não saudável: {health}"
            if expected_sha256 and health.get("artifact_sha256") != expected_sha256:
                return (
                    False,
                    f"SHA-256 divergente em /health: {health.get('artifact_sha256')} != "
                    f"{expected_sha256}",
                )
            with urllib.request.urlopen(f"{base}/info", timeout=10) as resp_info:
                if resp_info.status != 200:
                    return False, f"/info retornou HTTP {resp_info.status}"
                info = json.loads(resp_info.read().decode("utf-8"))
            if info.get("cenario_aprovado") != "cenario_5_sensibilidade_tp_escola_8":
                return False, f"Cenário inesperado em /info: {info.get('cenario_aprovado')}"
            return True, f"API HTTPS validada ({base}/health -> 200 healthy, SHA-256 conferido)."

        with urllib.request.urlopen(f"{base}/_stcore/health", timeout=10) as resp_fe:
            body = resp_fe.read().decode("utf-8").strip()
            if resp_fe.status != 200 or body != "ok":
                return False, f"/_stcore/health retornou HTTP {resp_fe.status} ({body!r})"
        return True, f"Frontend HTTPS validado ({base}/_stcore/health -> 200 ok)."
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as exc:
        return False, f"Falha na checagem HTTP(S) em {base}: {exc}"


def _append_summary(summary_file: str, message: str) -> None:
    """Anexa linha no GitHub Step Summary quando o caminho é informado."""
    if summary_file:
        with Path(summary_file).open("a", encoding="utf-8") as fh:
            fh.write(f"{message}\n")


def deploy_and_verify(
    service_arn: str,
    image_uri: str,
    mode: str,
    expected_sha256: str = "",
    timeout_seconds: int = 240,
    poll_interval: int = 10,
    summary_file: str = "",
) -> int:
    """Atualiza serviço ECS Express Mode e valida estabilização + endpoint HTTPS."""
    try:
        current_service = _run_aws_json(
            ["ecs", "describe-express-gateway-service", "--service-arn", service_arn]
        )
    except RuntimeError:
        msg = (
            f"ECS Express Mode desligado (create_ecs=false); apenas ECR atualizado para "
            f"{image_uri}."
        )
        print(msg)
        _append_summary(summary_file, msg)
        return 0

    container_port = 8000 if mode == "api" else 8501
    default_env = (
        [
            {"name": "MODEL_PATH", "value": "/app/models/enem.pkl"},
            {"name": "MODEL_CARD_PATH", "value": "/app/models/enem_model_card.json"},
        ]
        if mode == "api"
        else []
    )
    payload = build_primary_container_payload(
        service_data=current_service,
        image_uri=image_uri,
        container_port=container_port,
        default_env=default_env,
    )

    _run_aws_json(
        [
            "ecs",
            "update-express-gateway-service",
            "--service-arn",
            service_arn,
            "--primary-container",
            json.dumps(payload),
        ]
    )
    print(f"Atualização disparada no ECS Express Mode ({mode}) para {image_uri}.")

    deadline = time.monotonic() + timeout_seconds
    last_reason = "Aguardando nova revisão ficar ativa no ALB..."

    while time.monotonic() <= deadline:
        svc_data = _run_aws_json(
            ["ecs", "describe-express-gateway-service", "--service-arn", service_arn]
        )
        cluster_arn = str((svc_data.get("service") or {}).get("cluster", ""))
        deploy_status, deploy_reason = _check_latest_deployment_status(service_arn, cluster_arn)
        if deploy_status in ROLLBACK_FAILURE_STATUSES:
            raise RuntimeError(
                f"Deploy falhou ou entrou em rollback no ECS (status={deploy_status}"
                f"{f', motivo={deploy_reason}' if deploy_reason else ''})."
            )

        status_code, active_images, endpoint = extract_service_state(svc_data)
        if (
            status_code == "ACTIVE"
            and image_uri in active_images
            and endpoint
            and deploy_status in {None, "SUCCESSFUL"}
        ):
            ok_http, http_msg = verify_http_endpoint(
                base_url=endpoint,
                mode=mode,
                expected_sha256=expected_sha256,
            )
            if ok_http:
                print(http_msg)
                _append_summary(
                    summary_file,
                    f"Serviço {mode} ECS Express Mode atualizado para {image_uri} — {http_msg}",
                )
                return 0
            last_reason = http_msg
        else:
            last_reason = (
                f"status={status_code}, deploy_status={deploy_status}, "
                f"imagens_ativas={active_images}, endpoint={endpoint or 'pendente'}"
            )

        if time.monotonic() + poll_interval > deadline:
            break
        time.sleep(poll_interval)

    raise TimeoutError(
        f"Timeout ({timeout_seconds}s) aguardando estabilização pós-deploy ({mode}): {last_reason}"
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Ponto de entrada CLI para uso no GitHub Actions."""
    parser = argparse.ArgumentParser(
        description="Atualiza ECS Express Gateway e executa verificação pós-deploy."
    )
    parser.add_argument("--service-arn", required=True)
    parser.add_argument("--image-uri", required=True)
    parser.add_argument("--mode", choices=("api", "frontend"), required=True)
    parser.add_argument("--expected-sha256", default="")
    parser.add_argument("--timeout-seconds", type=int, default=240)
    parser.add_argument("--poll-interval", type=int, default=10)
    parser.add_argument("--summary-file", default="")
    args = parser.parse_args(argv)

    return deploy_and_verify(
        service_arn=args.service_arn,
        image_uri=args.image_uri,
        mode=args.mode,
        expected_sha256=args.expected_sha256,
        timeout_seconds=args.timeout_seconds,
        poll_interval=args.poll_interval,
        summary_file=args.summary_file,
    )


if __name__ == "__main__":
    sys.exit(main())
