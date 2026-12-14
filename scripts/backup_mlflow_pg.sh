#!/usr/bin/env bash
# =============================================================================
# backup_mlflow_pg.sh
# Wrapper operacional (cron-friendly) para backup do PostgreSQL do MLflow -> S3.
# Carrega .env se existir e delega integralmente para scripts/mlflow_pg_backup.py.
#
# Exemplos:
#   ./scripts/backup_mlflow_pg.sh
#   ./scripts/backup_mlflow_pg.sh --local-only --keep-local ./backups/mlflow
#   ./scripts/backup_mlflow_pg.sh --connection-mode direct --pg-host <rds-endpoint> --pg-port 5432
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

export PATH="/usr/local/bin:/usr/bin:/bin:${PATH}"

if [[ -f "${REPO_ROOT}/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "${REPO_ROOT}/.env"
  set +a
fi

PYTHON_BIN="${REPO_ROOT}/.venv/bin/python"
if [[ ! -x "${PYTHON_BIN}" ]]; then
  PYTHON_BIN="$(command -v python3)"
fi

cd "${REPO_ROOT}"
exec "${PYTHON_BIN}" -m scripts.mlflow_pg_backup backup "$@"
