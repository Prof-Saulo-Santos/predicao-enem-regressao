"""Descoberta de alvos Fargate ECS via file_sd_configs para Prometheus multi-task.

Consulta `RUNNING` tasks do serviço da API no cluster ECS alvo, extrai seus IPs
privados na VPC e grava `/sd/targets.json` + `/sd/prometheus.yml` atomicamente.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import yaml

MODEL_LABEL = "cenario_5_sensibilidade_tp_escola_8"
SERVICE_LABEL = "enem-equidade-api"
ENV_LABEL = "aws-ecs-express"


def _create_ecs_client(region_name: str) -> Any:
    """Importa boto3 sob demanda para manter compatibilidade com ambientes enxutos de CI."""
    import boto3

    return boto3.client("ecs", region_name=region_name)


def _atomic_write_text(target: Path, content: str, mode: int = 0o644) -> None:
    """Grava arquivo atomicamente no mesmo diretório para evitar leitura parcial."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=f".{target.name}.")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.chmod(tmp_path, mode)
        os.replace(tmp_path, target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def build_prometheus_config(
    targets_file: Path,
    aws_region: str,
    scrape_interval: str = "15s",
    token_file: Optional[Path] = None,
    amp_remote_write_url: str = "",
) -> Dict[str, Any]:
    """Constrói estrutura YAML do Prometheus com file_sd_configs e AMP opcional."""
    scrape_job: Dict[str, Any] = {
        "job_name": "enem-api-aws-ecs",
        "metrics_path": "/metrics",
        "scrape_interval": scrape_interval,
        "file_sd_configs": [
            {
                "files": [str(targets_file)],
                "refresh_interval": scrape_interval,
            }
        ],
    }
    if token_file is not None:
        scrape_job["authorization"] = {
            "type": "Bearer",
            "credentials_file": str(token_file),
        }

    config: Dict[str, Any] = {
        "global": {
            "scrape_interval": scrape_interval,
            "evaluation_interval": scrape_interval,
        },
        "scrape_configs": [scrape_job],
    }

    clean_remote_url = amp_remote_write_url.strip()
    if clean_remote_url:
        config["remote_write"] = [
            {
                "url": clean_remote_url,
                "sigv4": {"region": aws_region},
                "queue_config": {
                    "capacity": 2500,
                    "max_shards": 200,
                    "max_samples_per_send": 1000,
                },
            }
        ]
    return config


def write_prometheus_runtime_files(
    sd_dir: Path,
    aws_region: str,
    scrape_interval: str = "15s",
    metrics_scrape_token: str = "",
    amp_remote_write_url: str = "",
) -> Dict[str, Path]:
    """Escreve `prometheus.yml` e sidecar opcional de token no volume compartilhado."""
    config_path = sd_dir / "prometheus.yml"
    targets_path = sd_dir / "targets.json"
    token_path: Optional[Path] = None

    clean_token = metrics_scrape_token.strip()
    if clean_token:
        token_path = sd_dir / "metrics_scrape_token"
        _atomic_write_text(token_path, clean_token, mode=0o644)

    config_dict = build_prometheus_config(
        targets_file=targets_path,
        aws_region=aws_region,
        scrape_interval=scrape_interval,
        token_file=token_path,
        amp_remote_write_url=amp_remote_write_url,
    )
    yaml_text = yaml.safe_dump(config_dict, sort_keys=False, allow_unicode=False)
    _atomic_write_text(config_path, yaml_text, mode=0o644)

    if not targets_path.exists():
        _atomic_write_text(targets_path, "[]\n", mode=0o644)

    if hasattr(os, "geteuid") and os.geteuid() == 0:
        os.chown(sd_dir, 65534, 65534)
        for item in (config_path, targets_path, token_path):
            if item is not None and item.exists():
                os.chown(item, 65534, 65534)

    paths: Dict[str, Path] = {"config": config_path, "targets": targets_path}
    if token_path is not None:
        paths["token"] = token_path
    return paths


def _extract_task_private_ip(task: Dict[str, Any]) -> str:
    """Extrai IPv4 privado da ENI principal ou interfaces de container da task Fargate."""
    for attachment in task.get("attachments") or []:
        if not isinstance(attachment, dict):
            continue
        if attachment.get("type") == "ElasticNetworkInterface":
            for detail in attachment.get("details") or []:
                if isinstance(detail, dict) and detail.get("name") == "privateIPv4Address":
                    ip = str(detail.get("value", "")).strip()
                    if ip:
                        return ip

    for container in task.get("containers") or []:
        if not isinstance(container, dict):
            continue
        for iface in container.get("networkInterfaces") or []:
            if isinstance(iface, dict):
                ip = str(iface.get("privateIpv4Address", "")).strip()
                if ip:
                    return ip
    return ""


def discover_ecs_service_targets(
    ecs_client: Any,
    cluster_name: str,
    service_name: str,
    container_port: int = 8000,
) -> List[Dict[str, Any]]:
    """Lista tasks `RUNNING` do serviço da API no cluster e gera entradas file_sd."""
    task_arns: List[str] = []
    next_token: Optional[str] = None
    while True:
        params: Dict[str, Any] = {
            "cluster": cluster_name,
            "desiredStatus": "RUNNING",
        }
        if next_token:
            params["nextToken"] = next_token
        listed = ecs_client.list_tasks(**params)
        batch_arns = [str(a) for a in (listed.get("taskArns") or [])]
        task_arns.extend(batch_arns)
        next_token = listed.get("nextToken")
        if not next_token:
            break

    if not task_arns:
        return []

    expected_group = f"service:{service_name}"
    targets: List[Dict[str, Any]] = []

    for offset in range(0, len(task_arns), 100):
        chunk = task_arns[offset : offset + 100]
        described = ecs_client.describe_tasks(cluster=cluster_name, tasks=chunk)
        for task in described.get("tasks") or []:
            if not isinstance(task, dict):
                continue
            if str(task.get("lastStatus", "")) != "RUNNING":
                continue
            if str(task.get("group", "")) != expected_group:
                continue
            private_ip = _extract_task_private_ip(task)
            if not private_ip:
                continue

            task_arn = str(task.get("taskArn", ""))
            task_id = task_arn.rsplit("/", 1)[-1] if "/" in task_arn else task_arn
            az = str(task.get("availabilityZone", "unknown"))
            targets.append(
                {
                    "targets": [f"{private_ip}:{container_port}"],
                    "labels": {
                        "environment": ENV_LABEL,
                        "service": SERVICE_LABEL,
                        "modelo": MODEL_LABEL,
                        "ecs_cluster": cluster_name,
                        "ecs_service": service_name,
                        "ecs_task_id": task_id,
                        "availability_zone": az,
                    },
                }
            )

    targets.sort(key=lambda item: str(item["targets"][0]))
    return targets


def sync_targets_once(
    ecs_client: Any,
    sd_dir: Path,
    cluster_name: str,
    service_name: str,
    container_port: int = 8000,
) -> int:
    """Atualiza `/sd/targets.json` atomicamente e retorna total de alvos ativos."""
    entries = discover_ecs_service_targets(
        ecs_client=ecs_client,
        cluster_name=cluster_name,
        service_name=service_name,
        container_port=container_port,
    )
    payload = json.dumps(entries, indent=2, ensure_ascii=False) + "\n"
    _atomic_write_text(sd_dir / "targets.json", payload, mode=0o644)
    return len(entries)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Gerador de configuração e Service Discovery ECS para Prometheus."
    )
    parser.add_argument(
        "--mode",
        choices=("init", "watch"),
        default="watch",
        help="`init` grava prometheus.yml e sai; `watch` atualiza targets.json continuamente.",
    )
    parser.add_argument("--sd-dir", type=Path, default=Path(os.getenv("SD_DIR", "/sd")))
    parser.add_argument(
        "--region",
        default=os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "us-east-1")),
    )
    parser.add_argument(
        "--cluster",
        default=os.getenv("ECS_CLUSTER_NAME", "tcc-enem-equidade-mlops-cluster"),
    )
    parser.add_argument(
        "--service-name",
        default=os.getenv("API_ECS_SERVICE_NAME", "tcc-enem-equidade-mlops-api"),
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("API_CONTAINER_PORT", "8000")),
    )
    parser.add_argument(
        "--scrape-interval",
        default=os.getenv("PROMETHEUS_SCRAPE_INTERVAL", "15s"),
    )
    parser.add_argument(
        "--refresh-seconds",
        type=int,
        default=int(os.getenv("ECS_SD_REFRESH_SECONDS", "15")),
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Ponto de entrada CLI para containers `init` e `watch` no ECS."""
    args = _build_parser().parse_args(argv)
    scrape_token = os.getenv("METRICS_SCRAPE_TOKEN", "")
    amp_url = os.getenv("AMP_REMOTE_WRITE_URL", "")

    write_prometheus_runtime_files(
        sd_dir=args.sd_dir,
        aws_region=args.region,
        scrape_interval=args.scrape_interval,
        metrics_scrape_token=scrape_token,
        amp_remote_write_url=amp_url,
    )

    if args.mode == "init":
        try:
            ecs_client = _create_ecs_client(args.region)
            count = sync_targets_once(
                ecs_client=ecs_client,
                sd_dir=args.sd_dir,
                cluster_name=args.cluster,
                service_name=args.service_name,
                container_port=args.port,
            )
            print(f"[ecs-sd init] Config gerada em {args.sd_dir}; alvos iniciais={count}.")
        except Exception as exc:
            print(
                f"[ecs-sd init] Config gerada em {args.sd_dir}; aguardando tasks da API ({exc})."
            )
        return 0

    ecs_client = _create_ecs_client(args.region)

    running = True

    def _stop(_signum: int, _frame: Any) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    last_count: Optional[int] = None
    while running:
        try:
            count = sync_targets_once(
                ecs_client=ecs_client,
                sd_dir=args.sd_dir,
                cluster_name=args.cluster,
                service_name=args.service_name,
                container_port=args.port,
            )
            if count != last_count:
                print(f"[ecs-sd watch] Alvos ativos descobertos para {args.service_name}: {count}")
                last_count = count
        except Exception as exc:
            print(f"[ecs-sd watch] Erro temporário consultando ECS: {exc}", file=sys.stderr)

        for _ in range(max(1, args.refresh_seconds)):
            if not running:
                break
            time.sleep(1)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
