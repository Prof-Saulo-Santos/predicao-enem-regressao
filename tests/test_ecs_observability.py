"""Testes da stack de observabilidade Prometheus (ECS SD) e Grafana on-demand na AWS."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List

import pytest
import yaml

from monitoring.prometheus import ecs_file_sd as sd

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_write_prometheus_runtime_files_gera_config_valida_com_token_e_amp(
    tmp_path: Path,
) -> None:
    """Valida geração atômica de prometheus.yml, sidecar de token e AMP sigv4."""
    paths = sd.write_prometheus_runtime_files(
        sd_dir=tmp_path,
        aws_region="us-east-1",
        scrape_interval="15s",
        metrics_scrape_token="token-segredo-scrape",
        amp_remote_write_url="https://aps-workspaces.us-east-1.amazonaws.com/workspaces/ws-123/api/v1/remote_write",
    )

    assert paths["config"].is_file()
    assert paths["targets"].is_file()
    assert paths["token"].is_file()
    assert paths["token"].read_text(encoding="utf-8") == "token-segredo-scrape"
    assert json.loads(paths["targets"].read_text(encoding="utf-8")) == []

    cfg = yaml.safe_load(paths["config"].read_text(encoding="utf-8"))
    job = cfg["scrape_configs"][0]
    assert job["metrics_path"] == "/metrics"
    assert job["file_sd_configs"][0]["files"] == [str(paths["targets"])]
    assert job["authorization"]["type"] == "Bearer"
    assert job["authorization"]["credentials_file"] == str(paths["token"])
    assert cfg["remote_write"][0]["sigv4"]["region"] == "us-east-1"


def test_discover_ecs_service_targets_filtra_apenas_api_running_multi_task(
    tmp_path: Path,
) -> None:
    """Descobre múltiplas tasks RUNNING da API ignorando Frontend/Grafana e grava targets.json."""

    class _FakeECSClient:
        def list_tasks(self, **_kwargs: Any) -> Dict[str, Any]:
            return {
                "taskArns": [
                    "arn:aws:ecs:us-east-1:123:task/cluster/api-task-1",
                    "arn:aws:ecs:us-east-1:123:task/cluster/api-task-2",
                    "arn:aws:ecs:us-east-1:123:task/cluster/frontend-task-1",
                    "arn:aws:ecs:us-east-1:123:task/cluster/api-task-stopped",
                ]
            }

        def describe_tasks(self, **_kwargs: Any) -> Dict[str, Any]:
            return {
                "tasks": [
                    {
                        "taskArn": "arn:aws:ecs:us-east-1:123:task/cluster/api-task-2",
                        "lastStatus": "RUNNING",
                        "group": "service:tcc-enem-equidade-mlops-api",
                        "availabilityZone": "us-east-1b",
                        "attachments": [
                            {
                                "type": "ElasticNetworkInterface",
                                "details": [{"name": "privateIPv4Address", "value": "172.31.20.12"}],
                            }
                        ],
                    },
                    {
                        "taskArn": "arn:aws:ecs:us-east-1:123:task/cluster/api-task-1",
                        "lastStatus": "RUNNING",
                        "group": "service:tcc-enem-equidade-mlops-api",
                        "availabilityZone": "us-east-1a",
                        "attachments": [
                            {
                                "type": "ElasticNetworkInterface",
                                "details": [{"name": "privateIPv4Address", "value": "172.31.10.11"}],
                            }
                        ],
                    },
                    {
                        "taskArn": "arn:aws:ecs:us-east-1:123:task/cluster/frontend-task-1",
                        "lastStatus": "RUNNING",
                        "group": "service:tcc-enem-equidade-mlops-frontend",
                        "availabilityZone": "us-east-1a",
                        "attachments": [
                            {
                                "type": "ElasticNetworkInterface",
                                "details": [{"name": "privateIPv4Address", "value": "172.31.10.99"}],
                            }
                        ],
                    },
                    {
                        "taskArn": "arn:aws:ecs:us-east-1:123:task/cluster/api-task-stopped",
                        "lastStatus": "STOPPED",
                        "group": "service:tcc-enem-equidade-mlops-api",
                        "availabilityZone": "us-east-1a",
                        "attachments": [
                            {
                                "type": "ElasticNetworkInterface",
                                "details": [{"name": "privateIPv4Address", "value": "172.31.10.77"}],
                            }
                        ],
                    },
                ]
            }

    count = sd.sync_targets_once(
        ecs_client=_FakeECSClient(),
        sd_dir=tmp_path,
        cluster_name="tcc-enem-equidade-mlops-cluster",
        service_name="tcc-enem-equidade-mlops-api",
        container_port=8000,
    )
    assert count == 2

    targets: List[Dict[str, Any]] = json.loads((tmp_path / "targets.json").read_text("utf-8"))
    assert [t["targets"][0] for t in targets] == ["172.31.10.11:8000", "172.31.20.12:8000"]
    assert {t["labels"]["availability_zone"] for t in targets} == {"us-east-1a", "us-east-1b"}


def test_grafana_aws_datasource_e_terraform_observabilidade_on_demand() -> None:
    """Confirma datasource AWS parametrizado e isolamento de rede/segurança no Terraform."""
    ds_aws = yaml.safe_load(
        (REPO_ROOT / "monitoring" / "grafana" / "provisioning" / "datasources" / "datasource.aws.yml")
        .read_text(encoding="utf-8")
    )
    assert ds_aws["datasources"][0]["uid"] == "prometheus"
    assert ds_aws["datasources"][0]["url"] == "$PROMETHEUS_URL"

    obs_tf = (REPO_ROOT / "infra" / "observability_stack.tf").read_text(encoding="utf-8")
    assert re.search(r"count\s*=\s*local\.ecs_monitoring_active\s*\?\s*1\s*:\s*0", obs_tf)
    assert 'GF_AUTH_ANONYMOUS_ENABLED' in obs_tf
    assert 'from_port       = 9090' in obs_tf
    assert 'prevent_destroy = true' in obs_tf
    assert 'ecs_workload[0].id' in obs_tf
    assert 'user      = "0"' in obs_tf


def test_write_prometheus_runtime_files_ajusta_chown_quando_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Garante chown para UID 65534 no /sd quando init container executa como root."""
    chown_calls: List[tuple[Path, int, int]] = []
    monkeypatch.setattr(os, "geteuid", lambda: 0, raising=False)
    monkeypatch.setattr(
        os,
        "chown",
        lambda p, uid, gid: chown_calls.append((Path(p), uid, gid)),
        raising=False,
    )

    paths = sd.write_prometheus_runtime_files(
        sd_dir=tmp_path,
        aws_region="us-east-1",
        metrics_scrape_token="tok-123",
    )
    assert (tmp_path, 65534, 65534) in chown_calls
    assert (paths["config"], 65534, 65534) in chown_calls
    assert (paths["targets"], 65534, 65534) in chown_calls
    assert (paths["token"], 65534, 65534) in chown_calls


def test_aws_up_script_descobre_tags_ecr_e_falha_fechado_sem_imagem(
    tmp_path: Path,
) -> None:
    """Valida scripts/aws_up.sh --dry-run com mock da AWS CLI e fail-closed para ECR vazio."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_aws = fake_bin / "aws"
    fake_aws.write_text(
        "#!/usr/bin/env bash\n"
        "if [[ \"$*\" == *\"predicao-enem-regressao-prometheus-sd\"* ]]; then\n"
        "  echo \"d874b2e-sd\"\n"
        "elif [[ \"$*\" == *\"describe-images\"* ]]; then\n"
        "  echo \"991013f-app\"\n"
        "fi\n",
        encoding="utf-8",
    )
    fake_aws.chmod(0o755)

    env = dict(os.environ)
    env["PATH"] = f"{fake_bin}:{env.get('PATH', '')}"

    proc = subprocess.run(
        ["bash", str(REPO_ROOT / "scripts" / "aws_up.sh"), "--dry-run"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert '-var="image_tag=991013f-app"' in proc.stdout
    assert '-var="prometheus_sd_image_tag=d874b2e-sd"' in proc.stdout

    # Simula repositório ECR sem nenhuma imagem (fail-closed)
    fake_aws.write_text("#!/usr/bin/env bash\necho \"None\"\n", encoding="utf-8")
    proc_fail = subprocess.run(
        ["bash", str(REPO_ROOT / "scripts" / "aws_up.sh"), "--dry-run"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert proc_fail.returncode != 0
    assert "Nenhuma imagem com tag encontrada" in proc_fail.stderr


def test_aws_up_script_gera_senha_temporaria_e_respeita_override(
    tmp_path: Path,
) -> None:
    """Valida geração automática de senha temporária e override seguro via ambiente."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()

    fake_aws = fake_bin / "aws"
    fake_aws.write_text(
        "#!/usr/bin/env bash\n"
        "echo \"991013f-tag\"\n",
        encoding="utf-8",
    )
    fake_aws.chmod(0o755)

    captured_pwd = tmp_path / "captured_pwd.txt"
    captured_args = tmp_path / "captured_args.txt"
    fake_tf = fake_bin / "terraform"
    fake_tf.write_text(
        "#!/usr/bin/env bash\n"
        "if [[ \"$*\" == *\" output -raw \"* ]]; then\n"
        "  echo \"https://fake-service.ecs.us-east-1.on.aws\"\n"
        "  exit 0\n"
        "fi\n"
        f"printf '%s' \"${{TF_VAR_grafana_admin_password:-}}\" > \"{captured_pwd}\"\n"
        f"printf '%s' \"$*\" > \"{captured_args}\"\n",
        encoding="utf-8",
    )
    fake_tf.chmod(0o755)

    base_env = dict(os.environ)
    base_env["PATH"] = f"{fake_bin}:{base_env.get('PATH', '')}"
    base_env["TFVARS_FILE"] = str(tmp_path / "absent.tfvars")
    base_env["AWS_UP_ENV_FILE"] = str(tmp_path / "absent.env")
    base_env.pop("GRAFANA_ADMIN_PASSWORD", None)
    base_env.pop("TF_VAR_grafana_admin_password", None)

    # 1) Sem senha configurada -> gera senha temporária forte e exibe ao final
    proc_auto = subprocess.run(
        ["bash", str(REPO_ROOT / "scripts" / "aws_up.sh"), "--auto-approve"],
        capture_output=True,
        text=True,
        env=base_env,
        check=False,
    )
    assert proc_auto.returncode == 0, proc_auto.stderr
    generated = captured_pwd.read_text(encoding="utf-8")
    assert len(generated) >= 10
    assert generated.lower() != "admin"
    assert generated not in captured_args.read_text(encoding="utf-8")
    assert f"Grafana Senha (sessao): {generated}" in proc_auto.stdout

    # 2) Com GRAFANA_ADMIN_PASSWORD explícita -> usa valor informado sem vazar em stdout
    env_override = dict(base_env)
    env_override["GRAFANA_ADMIN_PASSWORD"] = "MinhaSenhaSuperForte123"
    proc_override = subprocess.run(
        ["bash", str(REPO_ROOT / "scripts" / "aws_up.sh"), "--auto-approve"],
        capture_output=True,
        text=True,
        env=env_override,
        check=False,
    )
    assert proc_override.returncode == 0, proc_override.stderr
    assert captured_pwd.read_text(encoding="utf-8") == "MinhaSenhaSuperForte123"
    assert "MinhaSenhaSuperForte123" not in proc_override.stdout
    assert "(variavel GRAFANA_ADMIN_PASSWORD)" in proc_override.stdout

    # 3) Senha explícita curta (< 10 chars) falha imediatamente antes de chamar Terraform
    env_invalid = dict(base_env)
    env_invalid["GRAFANA_ADMIN_PASSWORD"] = "curta"
    proc_invalid = subprocess.run(
        ["bash", str(REPO_ROOT / "scripts" / "aws_up.sh")],
        capture_output=True,
        text=True,
        env=env_invalid,
        check=False,
    )
    assert proc_invalid.returncode != 0
    assert "Senha invalida" in proc_invalid.stderr
