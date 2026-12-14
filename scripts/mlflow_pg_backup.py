"""Utilitário de backup e restore do PostgreSQL do MLflow com destino S3.

Suporta dois modos de conexão sem expor credenciais em argumentos de CLI:
- `docker`: executa `pg_dump` / `psql` dentro do container PostgreSQL local.
- `direct`: conecta diretamente ao host (ex.: Amazon RDS PostgreSQL com SSL).

Gera dumps `.sql.gz` acompanhados de manifesto `.sha256` verificável antes do restore.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

DEFAULT_BUCKET = "tcc-enem-equidade-mlops-703671922740"
DEFAULT_PREFIX = "mlflow-backups"
DEFAULT_CONTAINER = "predicao-enem-mlflow-postgres"
DEFAULT_DB = "mlflow_equidade"
DEFAULT_USER = "mlflow"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 5433
DEFAULT_REGION = "us-east-1"


@dataclass(frozen=True)
class BackupConfig:
    """Parâmetros operacionais de conexão PostgreSQL e armazenamento S3."""

    connection_mode: str
    bucket: str
    prefix: str
    aws_region: str
    container_name: str
    pg_host: str
    pg_port: int
    pg_user: str
    pg_password: str
    pg_db: str
    pg_sslmode: str = "require"


def extract_bucket_from_s3_uri(s3_uri: str) -> str:
    """Extrai o nome do bucket de uma URI no formato s3://bucket/prefix."""
    clean = s3_uri.strip()
    if not clean.startswith("s3://"):
        return ""
    without_scheme = clean[5:].strip("/")
    if not without_scheme:
        return ""
    return without_scheme.split("/", 1)[0]


def resolve_default_bucket() -> str:
    """Resolve o bucket padrão de backups via MLFLOW_BACKUP_BUCKET ou MLFLOW_ARTIFACT_ROOT."""
    explicit = os.getenv("MLFLOW_BACKUP_BUCKET", "").strip()
    if explicit:
        return explicit
    from_artifact = extract_bucket_from_s3_uri(os.getenv("MLFLOW_ARTIFACT_ROOT", ""))
    return from_artifact or DEFAULT_BUCKET


def build_backup_s3_keys(
    prefix: str,
    db_name: str,
    timestamp: Optional[datetime] = None,
) -> Tuple[str, str]:
    """Monta as chaves S3 versionadas por ano/mês para o dump `.sql.gz` e sidecar `.sha256`."""
    moment = (timestamp or datetime.now(UTC)).astimezone(UTC)
    clean_prefix = prefix.strip("/") or DEFAULT_PREFIX
    stamp = moment.strftime("%Y%m%dT%H%M%SZ")
    filename = f"mlflow_{db_name}_{stamp}.sql.gz"
    base_key = f"{clean_prefix}/{moment:%Y/%m}/{filename}"
    return base_key, f"{base_key}.sha256"


def compute_sha256(file_path: Path) -> str:
    """Calcula digest SHA-256 em streaming sem carregar o arquivo inteiro na RAM."""
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_sha256_manifest(manifest_text: str) -> str:
    """Extrai o hash hexadecimal de 64 caracteres de um arquivo `.sha256`."""
    first_line = manifest_text.strip().splitlines()[0].strip() if manifest_text.strip() else ""
    token = first_line.split()[0].lower() if first_line else ""
    if len(token) != 64 or any(ch not in "0123456789abcdef" for ch in token):
        raise ValueError(f"Conteúdo de manifesto SHA-256 inválido: '{manifest_text.strip()}'")
    return token


def verify_sha256_file(dump_path: Path, sha_path: Path) -> str:
    """Valida a integridade criptográfica do dump antes de qualquer operação de restore."""
    if not dump_path.is_file():
        raise FileNotFoundError(f"Arquivo de dump não encontrado: {dump_path}")
    if not sha_path.is_file():
        raise FileNotFoundError(
            f"Manifesto SHA-256 ausente ({sha_path}); restore abortado (fail-closed)."
        )
    expected = parse_sha256_manifest(sha_path.read_text(encoding="utf-8"))
    actual = compute_sha256(dump_path)
    if actual != expected:
        raise RuntimeError(
            f"Falha de integridade SHA-256 para {dump_path.name}: esperado={expected}, obtido={actual}"
        )
    return actual


def _build_pg_dump_command(cfg: BackupConfig) -> Tuple[List[str], Dict[str, str]]:
    """Constrói comando `pg_dump` e variáveis seguras de ambiente conforme o modo."""
    pg_args = [
        "pg_dump",
        "--format=plain",
        "--no-owner",
        "--no-acl",
        "--clean",
        "--if-exists",
        "-U",
        cfg.pg_user,
        cfg.pg_db,
    ]
    env = dict(os.environ)
    if cfg.connection_mode == "docker":
        cmd = [
            "docker",
            "exec",
            "-i",
            "-e",
            f"PGPASSWORD={cfg.pg_password}",
            cfg.container_name,
            *pg_args,
        ]
        return cmd, env

    if cfg.connection_mode == "direct":
        env["PGPASSWORD"] = cfg.pg_password
        if cfg.pg_sslmode:
            env["PGSSLMODE"] = cfg.pg_sslmode
        cmd = [
            pg_args[0],
            "-h",
            cfg.pg_host,
            "-p",
            str(cfg.pg_port),
            *pg_args[1:],
        ]
        return cmd, env

    raise ValueError(f"Modo de conexão inválido: {cfg.connection_mode}")


def _build_psql_command(cfg: BackupConfig) -> Tuple[List[str], Dict[str, str]]:
    """Constrói comando `psql` com parada em erro (`ON_ERROR_STOP=1`) sem expor senha na CLI."""
    psql_args = [
        "psql",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        cfg.pg_user,
        "-d",
        cfg.pg_db,
    ]
    env = dict(os.environ)
    if cfg.connection_mode == "docker":
        cmd = [
            "docker",
            "exec",
            "-i",
            "-e",
            f"PGPASSWORD={cfg.pg_password}",
            cfg.container_name,
            *psql_args,
        ]
        return cmd, env

    if cfg.connection_mode == "direct":
        env["PGPASSWORD"] = cfg.pg_password
        if cfg.pg_sslmode:
            env["PGSSLMODE"] = cfg.pg_sslmode
        cmd = [
            psql_args[0],
            "-h",
            cfg.pg_host,
            "-p",
            str(cfg.pg_port),
            *psql_args[1:],
        ]
        return cmd, env

    raise ValueError(f"Modo de conexão inválido: {cfg.connection_mode}")


def _run_aws_cli(args: Sequence[str], region: str) -> str:
    """Executa subcomando da AWS CLI e retorna stdout validado."""
    env = dict(os.environ)
    env["AWS_DEFAULT_REGION"] = region
    proc = subprocess.run(
        ["aws", *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    if proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip()
        raise RuntimeError(f"Falha no AWS CLI (`aws {' '.join(args)}`): {detail}")
    return proc.stdout


def _dump_postgres_to_gzip(cfg: BackupConfig, output_gz: Path) -> int:
    """Executa `pg_dump` e grava saída comprimida em `.sql.gz`, retornando bytes SQL crus."""
    cmd, env = _build_pg_dump_command(cfg)
    output_gz.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    assert proc.stdout is not None
    assert proc.stderr is not None

    raw_bytes = 0
    try:
        with gzip.open(output_gz, mode="wb", compresslevel=6) as gz_out:
            while True:
                chunk = proc.stdout.read(1 << 16)
                if not chunk:
                    break
                raw_bytes += len(chunk)
                gz_out.write(chunk)
    finally:
        proc.stdout.close()
        stderr_bytes = proc.stderr.read()
        proc.stderr.close()
        returncode = proc.wait()

    if returncode != 0:
        output_gz.unlink(missing_ok=True)
        stderr_msg = stderr_bytes.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"pg_dump retornou código {returncode}: {stderr_msg}")

    if raw_bytes == 0:
        output_gz.unlink(missing_ok=True)
        raise RuntimeError("pg_dump produziu saída vazia (0 bytes); backup abortado.")

    return raw_bytes


def _restore_gzip_to_postgres(cfg: BackupConfig, dump_gz: Path) -> None:
    """Descomprime `.sql.gz` em streaming diretamente para o `psql` alvo."""
    cmd, env = _build_psql_command(cfg)
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    assert proc.stdin is not None
    assert proc.stdout is not None
    assert proc.stderr is not None

    try:
        with gzip.open(dump_gz, mode="rb") as gz_in:
            shutil.copyfileobj(gz_in, proc.stdin, length=1 << 16)
    except BrokenPipeError:
        pass
    finally:
        proc.stdin.close()

    stdout_bytes = proc.stdout.read()
    stderr_bytes = proc.stderr.read()
    proc.stdout.close()
    proc.stderr.close()
    returncode = proc.wait()

    if returncode != 0:
        detail = (stderr_bytes or stdout_bytes).decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"psql falhou no restore (exit {returncode}): {detail}")


def list_s3_backups(bucket: str, prefix: str, region: str) -> List[Dict[str, Any]]:
    """Lista dumps `.sql.gz` armazenados no bucket S3 em ordem cronológica crescente."""
    clean_prefix = prefix.strip("/") or DEFAULT_PREFIX
    raw_json = _run_aws_cli(
        [
            "s3api",
            "list-objects-v2",
            "--bucket",
            bucket,
            "--prefix",
            f"{clean_prefix}/",
            "--output",
            "json",
        ],
        region=region,
    )
    payload = json.loads(raw_json or "{}")
    contents = payload.get("Contents") or []
    dumps = [obj for obj in contents if str(obj.get("Key", "")).endswith(".sql.gz")]
    dumps.sort(key=lambda item: (str(item.get("LastModified", "")), str(item.get("Key", ""))))
    return dumps


def run_backup(
    cfg: BackupConfig,
    local_dir: Optional[Path] = None,
    local_only: bool = False,
    dry_run: bool = False,
    timestamp: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Executa o fluxo completo de backup (`pg_dump` -> `.sql.gz` + `.sha256` -> S3 SSE-S3)."""
    dump_key, sha_key = build_backup_s3_keys(cfg.prefix, cfg.pg_db, timestamp=timestamp)
    filename = Path(dump_key).name
    s3_dump_uri = f"s3://{cfg.bucket}/{dump_key}"
    s3_sha_uri = f"s3://{cfg.bucket}/{sha_key}"

    if dry_run:
        cmd, _ = _build_pg_dump_command(cfg)
        return {
            "status": "dry_run",
            "connection_mode": cfg.connection_mode,
            "s3_dump_uri": s3_dump_uri,
            "s3_sha_uri": s3_sha_uri,
            "command": " ".join(cmd),
        }

    managed_tmp: Optional[tempfile.TemporaryDirectory[str]] = None
    if local_dir is None:
        managed_tmp = tempfile.TemporaryDirectory(prefix="mlflow_pg_backup_")
        target_dir = Path(managed_tmp.name)
    else:
        target_dir = local_dir
        target_dir.mkdir(parents=True, exist_ok=True)

    try:
        dump_path = target_dir / filename
        sha_path = target_dir / f"{filename}.sha256"

        raw_bytes = _dump_postgres_to_gzip(cfg, dump_path)
        sha256_hex = compute_sha256(dump_path)
        sha_path.write_text(f"{sha256_hex}  {filename}\n", encoding="utf-8")

        if not local_only:
            _run_aws_cli(
                ["s3", "cp", str(dump_path), s3_dump_uri, "--sse", "AES256", "--only-show-errors"],
                region=cfg.aws_region,
            )
            _run_aws_cli(
                ["s3", "cp", str(sha_path), s3_sha_uri, "--sse", "AES256", "--only-show-errors"],
                region=cfg.aws_region,
            )

        return {
            "status": "local_only" if local_only else "uploaded",
            "connection_mode": cfg.connection_mode,
            "raw_sql_bytes": raw_bytes,
            "gzip_bytes": dump_path.stat().st_size,
            "sha256": sha256_hex,
            "local_dump_path": str(dump_path) if local_dir is not None else None,
            "s3_dump_uri": None if local_only else s3_dump_uri,
            "s3_sha_uri": None if local_only else s3_sha_uri,
        }
    finally:
        if managed_tmp is not None:
            managed_tmp.cleanup()


def run_restore(
    cfg: BackupConfig,
    s3_key: Optional[str] = None,
    latest: bool = False,
    local_file: Optional[Path] = None,
    assume_yes: bool = False,
    allow_missing_sha256: bool = False,
) -> Dict[str, Any]:
    """Baixa (ou lê local), verifica SHA-256 e restaura o dump no PostgreSQL do MLflow."""
    if not assume_yes:
        raise RuntimeError("Operação destrutiva bloqueada: informe --yes para confirmar o restore.")

    sources = sum([bool(s3_key), bool(latest), local_file is not None])
    if sources != 1:
        raise ValueError("Informe exatamente uma origem: --s3-key, --latest ou --local-file.")

    if local_file is not None:
        sha_file = Path(f"{local_file}.sha256")
        if allow_missing_sha256 and not sha_file.exists():
            verified_sha = compute_sha256(local_file)
        else:
            verified_sha = verify_sha256_file(local_file, sha_file)
        _restore_gzip_to_postgres(cfg, local_file)
        return {
            "status": "restored",
            "source": str(local_file),
            "sha256": verified_sha,
            "connection_mode": cfg.connection_mode,
        }

    resolved_key = s3_key
    if latest:
        backups = list_s3_backups(cfg.bucket, cfg.prefix, cfg.aws_region)
        if not backups:
            raise RuntimeError(
                f"Nenhum dump .sql.gz encontrado em s3://{cfg.bucket}/{cfg.prefix.strip('/')}/"
            )
        resolved_key = str(backups[-1]["Key"])

    assert resolved_key is not None
    clean_key = resolved_key.lstrip("/")
    s3_dump_uri = f"s3://{cfg.bucket}/{clean_key}"
    s3_sha_uri = f"{s3_dump_uri}.sha256"

    with tempfile.TemporaryDirectory(prefix="mlflow_pg_restore_") as tmpdir:
        tmp_path = Path(tmpdir)
        local_dump = tmp_path / Path(clean_key).name
        local_sha = tmp_path / f"{local_dump.name}.sha256"

        _run_aws_cli(
            ["s3", "cp", s3_dump_uri, str(local_dump), "--only-show-errors"],
            region=cfg.aws_region,
        )
        has_sha_sidecar = True
        try:
            _run_aws_cli(
                ["s3", "cp", s3_sha_uri, str(local_sha), "--only-show-errors"],
                region=cfg.aws_region,
            )
        except RuntimeError:
            if not allow_missing_sha256:
                raise
            has_sha_sidecar = False

        if has_sha_sidecar:
            verified_sha = verify_sha256_file(local_dump, local_sha)
        else:
            verified_sha = compute_sha256(local_dump)

        _restore_gzip_to_postgres(cfg, local_dump)
        return {
            "status": "restored",
            "source": s3_dump_uri,
            "sha256": verified_sha,
            "connection_mode": cfg.connection_mode,
        }


def _add_common_args(target_parser: argparse.ArgumentParser, use_suppress: bool = False) -> None:
    """Registra opções comuns para aceitar flags antes ou depois do subcomando."""
    d_mode: Any = argparse.SUPPRESS if use_suppress else os.getenv("MLFLOW_BACKUP_MODE", "docker")
    d_bucket: Any = argparse.SUPPRESS if use_suppress else resolve_default_bucket()
    d_prefix: Any = argparse.SUPPRESS if use_suppress else os.getenv("MLFLOW_BACKUP_PREFIX", DEFAULT_PREFIX)
    d_region: Any = (
        argparse.SUPPRESS
        if use_suppress
        else os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", DEFAULT_REGION))
    )
    d_cont: Any = argparse.SUPPRESS if use_suppress else os.getenv("MLFLOW_PG_CONTAINER", DEFAULT_CONTAINER)
    d_host: Any = argparse.SUPPRESS if use_suppress else os.getenv("MLFLOW_PG_HOST", DEFAULT_HOST)
    d_port: Any = (
        argparse.SUPPRESS
        if use_suppress
        else int(os.getenv("MLFLOW_PG_PORT", str(DEFAULT_PORT)))
    )
    d_user: Any = argparse.SUPPRESS if use_suppress else os.getenv("MLFLOW_PG_USER", DEFAULT_USER)
    d_pass: Any = argparse.SUPPRESS if use_suppress else os.getenv("MLFLOW_PG_PASSWORD", DEFAULT_USER)
    d_db: Any = argparse.SUPPRESS if use_suppress else os.getenv("MLFLOW_PG_DB", DEFAULT_DB)
    d_ssl: Any = argparse.SUPPRESS if use_suppress else os.getenv("MLFLOW_PG_SSLMODE", "require")

    target_parser.add_argument(
        "--connection-mode",
        choices=["docker", "direct"],
        default=d_mode,
        help="Modo de acesso ao PostgreSQL (`docker` local ou `direct` para RDS/host).",
    )
    target_parser.add_argument("--bucket", default=d_bucket)
    target_parser.add_argument("--prefix", default=d_prefix)
    target_parser.add_argument("--region", default=d_region)
    target_parser.add_argument("--container", default=d_cont)
    target_parser.add_argument("--pg-host", default=d_host)
    target_parser.add_argument("--pg-port", type=int, default=d_port)
    target_parser.add_argument("--pg-user", default=d_user)
    target_parser.add_argument("--pg-password", default=d_pass)
    target_parser.add_argument("--pg-db", default=d_db)
    target_parser.add_argument("--pg-sslmode", default=d_ssl)


def _build_parser() -> argparse.ArgumentParser:
    """Define interface CLI para backup, restore e listagem."""
    parser = argparse.ArgumentParser(
        description="Backup e restore automatizado do PostgreSQL do MLflow para Amazon S3."
    )
    _add_common_args(parser, use_suppress=False)

    sub = parser.add_subparsers(dest="command", required=True)

    p_backup = sub.add_parser("backup", help="Executa pg_dump comprimido e envia ao S3.")
    _add_common_args(p_backup, use_suppress=True)
    p_backup.add_argument(
        "--keep-local",
        type=Path,
        default=None,
        help="Diretório opcional para manter cópia local além do envio ao S3.",
    )
    p_backup.add_argument(
        "--local-only",
        action="store_true",
        help="Gera `.sql.gz` e `.sha256` localmente sem enviar para o S3.",
    )
    p_backup.add_argument(
        "--dry-run",
        action="store_true",
        help="Exibe o comando e destino S3 planejados sem executar o dump.",
    )

    p_restore = sub.add_parser("restore", help="Valida SHA-256 e restaura dump no PostgreSQL.")
    _add_common_args(p_restore, use_suppress=True)
    p_restore.add_argument("--s3-key", default=None, help="Chave S3 exata do arquivo `.sql.gz`.")
    p_restore.add_argument("--latest", action="store_true", help="Restaura o dump mais recente.")
    p_restore.add_argument("--local-file", type=Path, default=None, help="Arquivo `.sql.gz` local.")
    p_restore.add_argument("--yes", action="store_true", help="Confirma sobrescrita do banco.")
    p_restore.add_argument(
        "--allow-missing-sha256",
        action="store_true",
        help="Permite restaurar dumps legados sem sidecar `.sha256`.",
    )

    p_list = sub.add_parser("list", help="Lista dumps `.sql.gz` disponíveis no bucket S3.")
    _add_common_args(p_list, use_suppress=True)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Ponto de entrada CLI."""
    args = _build_parser().parse_args(argv)
    cfg = BackupConfig(
        connection_mode=args.connection_mode,
        bucket=args.bucket,
        prefix=args.prefix,
        aws_region=args.region,
        container_name=args.container,
        pg_host=args.pg_host,
        pg_port=args.pg_port,
        pg_user=args.pg_user,
        pg_password=args.pg_password,
        pg_db=args.pg_db,
        pg_sslmode=args.pg_sslmode,
    )

    try:
        if args.command == "backup":
            if args.local_only and args.keep_local is None:
                args.keep_local = Path("backups/mlflow")
            result = run_backup(
                cfg=cfg,
                local_dir=args.keep_local,
                local_only=args.local_only,
                dry_run=args.dry_run,
            )
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0

        if args.command == "restore":
            result = run_restore(
                cfg=cfg,
                s3_key=args.s3_key,
                latest=args.latest,
                local_file=args.local_file,
                assume_yes=args.yes,
                allow_missing_sha256=args.allow_missing_sha256,
            )
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0

        if args.command == "list":
            backups = list_s3_backups(cfg.bucket, cfg.prefix, cfg.aws_region)
            print(json.dumps(backups, ensure_ascii=False, indent=2, default=str))
            return 0
    except Exception as exc:
        print(f"[ERRO MLFLOW BACKUP] {exc}", file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
