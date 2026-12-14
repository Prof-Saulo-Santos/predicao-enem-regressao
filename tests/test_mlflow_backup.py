"""Testes unitários do utilitário de backup/restore MLflow e governança Terraform F10."""

from __future__ import annotations

import gzip
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pytest

from scripts import mlflow_pg_backup as backup_cli

REPO_ROOT = Path(__file__).resolve().parent.parent


def _cfg(connection_mode: str = "docker") -> backup_cli.BackupConfig:
    """Cria configuração padrão de testes sem credenciais reais."""
    return backup_cli.BackupConfig(
        connection_mode=connection_mode,
        bucket="tcc-enem-equidade-mlops-703671922740",
        prefix="mlflow-backups",
        aws_region="us-east-1",
        container_name="predicao-enem-mlflow-postgres",
        pg_host="127.0.0.1" if connection_mode == "docker" else "mlflow.rds.internal",
        pg_port=5433 if connection_mode == "docker" else 5432,
        pg_user="mlflow",
        pg_password="segredo-nao-exposto-na-cli",
        pg_db="mlflow_equidade",
        pg_sslmode="require",
    )


def test_build_backup_s3_keys_e_resolve_default_bucket(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valida resolução de bucket S3 e chave particionada por ano/mês UTC."""
    monkeypatch.delenv("MLFLOW_BACKUP_BUCKET", raising=False)
    monkeypatch.setenv("MLFLOW_ARTIFACT_ROOT", "s3://meu-bucket-mlops/mlflow-artifacts")
    assert backup_cli.resolve_default_bucket() == "meu-bucket-mlops"

    monkeypatch.setenv("MLFLOW_BACKUP_BUCKET", "bucket-explicito-backup")
    assert backup_cli.resolve_default_bucket() == "bucket-explicito-backup"

    dump_key, sha_key = backup_cli.build_backup_s3_keys(
        prefix="/mlflow-backups/",
        db_name="mlflow_equidade",
        timestamp=datetime(2026, 12, 14, 15, 30, 0, tzinfo=UTC),
    )
    assert dump_key == "mlflow-backups/2026/12/mlflow_mlflow_equidade_20261214T153000Z.sql.gz"
    assert sha_key == f"{dump_key}.sha256"


def test_run_backup_comprime_gera_sha256_e_envia_com_sse_aes256(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Executa pipeline real de compressão + SHA-256 e valida flags --sse AES256 no upload S3."""
    aws_calls: List[List[str]] = []

    def _fake_dump_cmd(_cfg_obj: backup_cli.BackupConfig) -> Tuple[List[str], Dict[str, str]]:
        return (
            [sys.executable, "-c", "print('-- MLflow SQL dump\\nCREATE TABLE runs(id INT);')"],
            {},
        )

    def _fake_aws(args: Any, region: str) -> str:
        assert region == "us-east-1"
        aws_calls.append(list(args))
        return ""

    monkeypatch.setattr(backup_cli, "_build_pg_dump_command", _fake_dump_cmd)
    monkeypatch.setattr(backup_cli, "_run_aws_cli", _fake_aws)

    ts = datetime(2026, 12, 14, 15, 45, 0, tzinfo=UTC)
    res = backup_cli.run_backup(cfg=_cfg(), local_dir=tmp_path, local_only=False, timestamp=ts)

    assert res["status"] == "uploaded"
    assert res["raw_sql_bytes"] > 0
    assert res["gzip_bytes"] > 0
    assert len(aws_calls) == 2
    assert aws_calls[0][:2] == ["s3", "cp"]
    assert "--sse" in aws_calls[0] and "AES256" in aws_calls[0]
    assert aws_calls[1][3].endswith(".sql.gz.sha256")

    dump_local = Path(res["local_dump_path"])
    sha_local = Path(f"{dump_local}.sha256")
    assert backup_cli.verify_sha256_file(dump_local, sha_local) == res["sha256"]
    with gzip.open(dump_local, "rt", encoding="utf-8") as fh:
        assert "CREATE TABLE runs(id INT);" in fh.read()


def test_run_backup_aborta_quando_pg_dump_falha_ou_retorna_vazio(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Garante fail-closed: nunca envia dump corrompido ou vazio ao S3."""
    aws_called = False

    def _fail_aws(_args: Any, region: str) -> str:
        nonlocal aws_called
        aws_called = True
        return ""

    monkeypatch.setattr(backup_cli, "_run_aws_cli", _fail_aws)

    monkeypatch.setattr(
        backup_cli,
        "_build_pg_dump_command",
        lambda _c: ([sys.executable, "-c", "import sys; sys.stderr.write('auth err'); sys.exit(2)"], {}),
    )
    with pytest.raises(RuntimeError, match="pg_dump retornou código 2"):
        backup_cli.run_backup(cfg=_cfg(), local_dir=tmp_path)
    assert aws_called is False
    assert list(tmp_path.glob("*.sql.gz")) == []

    monkeypatch.setattr(
        backup_cli,
        "_build_pg_dump_command",
        lambda _c: ([sys.executable, "-c", "pass"], {}),
    )
    with pytest.raises(RuntimeError, match="saída vazia"):
        backup_cli.run_backup(cfg=_cfg(), local_dir=tmp_path)
    assert aws_called is False


def test_run_restore_exige_confirmacao_e_rejeita_sha256_adulterado(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Impede restore sem `--yes` e bloqueia arquivo adulterado mesmo com `--allow-missing-sha256`."""
    dump_path = tmp_path / "mlflow.sql.gz"
    sha_path = Path(f"{dump_path}.sha256")
    with gzip.open(dump_path, "wb") as gz:
        gz.write(b"-- SQL ok\nSELECT 1;\n")
    digest = backup_cli.compute_sha256(dump_path)
    sha_path.write_text(f"{digest}  {dump_path.name}\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="--yes"):
        backup_cli.run_restore(cfg=_cfg(), local_file=dump_path, assume_yes=False)

    dump_tampered = tmp_path / "adulterado.sql.gz"
    dump_tampered.write_bytes(gzip.compress(b"DROP DATABASE mlflow_equidade;"))
    Path(f"{dump_tampered}.sha256").write_text(f"{digest}  {dump_tampered.name}\n", encoding="utf-8")

    restored_calls = 0

    def _spy_restore(_cfg_obj: backup_cli.BackupConfig, _path: Path) -> None:
        nonlocal restored_calls
        restored_calls += 1

    monkeypatch.setattr(backup_cli, "_restore_gzip_to_postgres", _spy_restore)

    with pytest.raises(RuntimeError, match="Falha de integridade SHA-256"):
        backup_cli.run_restore(
            cfg=_cfg(),
            local_file=dump_tampered,
            assume_yes=True,
            allow_missing_sha256=True,
        )
    assert restored_calls == 0

    ok_res = backup_cli.run_restore(cfg=_cfg(), local_file=dump_path, assume_yes=True)
    assert ok_res["status"] == "restored"
    assert ok_res["sha256"] == digest
    assert restored_calls == 1


def test_run_restore_latest_seleciona_dump_mais_recente_e_protege_senha_rds(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valida seleção do dump S3 mais recente e ausência de senha em args no modo RDS `direct`."""
    cfg_rds = _cfg(connection_mode="direct")
    cmd, env = backup_cli._build_psql_command(cfg_rds)
    assert "segredo-nao-exposto-na-cli" not in " ".join(cmd)
    assert env["PGPASSWORD"] == "segredo-nao-exposto-na-cli"
    assert env["PGSSLMODE"] == "require"

    sample_dump = tmp_path / "src.sql.gz"
    with gzip.open(sample_dump, "wb") as gz:
        gz.write(b"-- dump rds\nSELECT 42;\n")
    sample_sha = backup_cli.compute_sha256(sample_dump)

    key_old = "mlflow-backups/2026/11/mlflow_mlflow_equidade_20261101T030000Z.sql.gz"
    key_new = "mlflow-backups/2026/12/mlflow_mlflow_equidade_20261214T030000Z.sql.gz"

    def _fake_aws(args: Any, region: str) -> str:
        assert region == "us-east-1"
        if args[0] == "s3api":
            return json.dumps(
                {
                    "Contents": [
                        {"Key": key_old, "LastModified": "2026-11-01T03:00:05Z"},
                        {"Key": f"{key_new}.sha256", "LastModified": "2026-12-14T03:00:06Z"},
                        {"Key": key_new, "LastModified": "2026-12-14T03:00:05Z"},
                    ]
                }
            )
        if args[:2] == ["s3", "cp"]:
            src_uri, dst_local = args[2], Path(args[3])
            assert key_new in src_uri
            if src_uri.endswith(".sha256"):
                dst_local.write_text(f"{sample_sha}  {Path(key_new).name}\n", encoding="utf-8")
            else:
                dst_local.write_bytes(sample_dump.read_bytes())
            return ""
        raise AssertionError(f"Comando inesperado: {args}")

    restored_sql: List[str] = []

    def _capture_restore(_cfg_obj: backup_cli.BackupConfig, dump_gz: Path) -> None:
        with gzip.open(dump_gz, "rt", encoding="utf-8") as fh:
            restored_sql.append(fh.read())

    monkeypatch.setattr(backup_cli, "_run_aws_cli", _fake_aws)
    monkeypatch.setattr(backup_cli, "_restore_gzip_to_postgres", _capture_restore)

    res = backup_cli.run_restore(cfg=cfg_rds, latest=True, assume_yes=True)
    assert res["source"] == f"s3://{cfg_rds.bucket}/{key_new}"
    assert res["sha256"] == sample_sha
    assert restored_sql == ["-- dump rds\nSELECT 42;\n"]


def test_terraform_mlflow_rds_e_lifecycle_respeitam_finops_padrao() -> None:
    """Confirma parâmetros FinOps e segurança no Terraform da F10."""
    rds_tf = (REPO_ROOT / "infra" / "mlflow_rds.tf").read_text(encoding="utf-8")
    vars_tf = (REPO_ROOT / "infra" / "variables.tf").read_text(encoding="utf-8")

    assert re.search(r'prefix\s*=\s*"mlflow-backups/"', rds_tf)
    assert re.search(r"publicly_accessible\s*=\s*false", rds_tf)
    assert re.search(r"storage_encrypted\s*=\s*true", rds_tf)
    assert re.search(r"manage_master_user_password\s*=\s*true", rds_tf)
    assert re.search(
        r'variable\s+"enable_mlflow_cloud_rds"\s*\{[^}]*default\s*=\s*false',
        vars_tf,
        re.DOTALL,
    )


def test_cli_aceita_flags_antes_e_depois_do_subcomando(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Garante compatibilidade com o wrapper shell (flags após o subcomando `backup`)."""
    rc_after = backup_cli.main(
        ["backup", "--connection-mode", "direct", "--pg-host", "rds.exemplo", "--dry-run"]
    )
    assert rc_after == 0
    out_after = json.loads(capsys.readouterr().out)
    assert out_after["status"] == "dry_run"
    assert out_after["connection_mode"] == "direct"
    assert "-h rds.exemplo" in out_after["command"]

    rc_before = backup_cli.main(
        ["--bucket", "bucket-cli", "backup", "--prefix", "custom-prefix", "--dry-run"]
    )
    assert rc_before == 0
    out_before = json.loads(capsys.readouterr().out)
    assert out_before["s3_dump_uri"].startswith("s3://bucket-cli/custom-prefix/")
