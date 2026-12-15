#!/usr/bin/env bash
# =============================================================================
# aws_up.sh
# Automação on-demand para ligar/desligar toda a stack na AWS:
#   - Consulta automaticamente a tag mais recente publicada em cada um dos 5 ECRs
#   - Garante senha forte do Grafana: usa TF_VAR/GRAFANA_ADMIN_PASSWORD/tfvars,
#     aceita --prompt-password ou gera senha temporaria aleatoria (nao gravada em disco)
#   - Executa `terraform apply` (create_ecs=true / create_ecs=false)
#
# Uso:
#   ./scripts/aws_up.sh                 # Descobre tags no ECR, gera senha se preciso e sobe a stack
#   ./scripts/aws_up.sh --dry-run       # Apenas consulta tags e exibe comando planejado
#   ./scripts/aws_up.sh down            # Desliga toda a stack (create_ecs=false)
#   ./scripts/aws_up.sh status          # Verifica clusters ECS e endpoints HTTPS ativos
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
INFRA_DIR="${REPO_ROOT}/infra"
TFVARS_FILE="${TFVARS_FILE:-${INFRA_DIR}/terraform.tfvars}"
ENV_FILE="${AWS_UP_ENV_FILE:-${REPO_ROOT}/.env}"
AWS_REGION="${AWS_REGION:-us-east-1}"
PROJECT_PREFIX="${PROJECT_PREFIX:-predicao-enem-regressao}"

usage() {
  cat <<'EOF'
Uso: ./scripts/aws_up.sh [comando] [opcoes]

Comandos:
  up (padrao)   Consulta ultimas tags no ECR e executa terraform apply (create_ecs=true)
  down          Desliga todos os servicos ECS na AWS (create_ecs=false)
  status        Mostra clusters ECS, outputs Terraform e testa endpoints HTTPS

Opcoes (para 'up' ou 'down'):
  --dry-run          Mostra tags descobertas e comando Terraform sem aplicar mudancas
  --auto-approve     Repassa -auto-approve ao terraform apply
  --prompt-password  Solicita a senha do Grafana no terminal em vez de gerar temporaria
  -h, --help         Exibe esta ajuda

Variaveis opcionais:
  GRAFANA_ADMIN_PASSWORD  Senha fixa do Grafana (>= 10 chars, != admin). Se omitida e
                          ausente em infra/terraform.tfvars, uma senha temporaria forte e
                          gerada automaticamente para a sessao (sem gravar em arquivo).
  AWS_REGION              Regiao AWS (padrao: us-east-1)
EOF
}

if [[ -f "${ENV_FILE}" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "${ENV_FILE}"
  set +a
fi

ACTION="up"
DRY_RUN="false"
PROMPT_PASSWORD="false"
GENERATED_GRAFANA_PASSWORD=""
PASSWORD_SOURCE="sessao"
EXTRA_TF_ARGS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    up|down|status)
      ACTION="$1"
      shift
      ;;
    --dry-run)
      DRY_RUN="true"
      shift
      ;;
    --auto-approve)
      EXTRA_TF_ARGS+=("-auto-approve")
      shift
      ;;
    --prompt-password)
      PROMPT_PASSWORD="true"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      EXTRA_TF_ARGS+=("$1")
      shift
      ;;
  esac
done

get_latest_ecr_tag() {
  local suffix="$1"
  local repo="${PROJECT_PREFIX}-${suffix}"
  local tag
  tag="$(aws ecr describe-images \
    --region "${AWS_REGION}" \
    --repository-name "${repo}" \
    --query 'sort_by(imageDetails[?imageTags!=`null`], &imagePushedAt)[-1].imageTags[0]' \
    --output text 2>/dev/null || true)"
  if [[ -z "${tag}" || "${tag}" == "None" || "${tag}" == "null" ]]; then
    echo "[ERRO] Nenhuma imagem com tag encontrada no repositorio ECR '${repo}' (${AWS_REGION})." >&2
    return 1
  fi
  printf '%s' "${tag}"
}

tfvars_has_grafana_password() {
  [[ -f "${TFVARS_FILE}" ]] && grep -Eq '^[[:space:]]*grafana_admin_password[[:space:]]*=' "${TFVARS_FILE}"
}

validate_grafana_password() {
  local pwd_value="$1"
  if [[ ${#pwd_value} -lt 10 || "${pwd_value,,}" == "admin" ]]; then
    echo "[ERRO] Senha invalida: informe >= 10 caracteres e diferente de 'admin'." >&2
    return 1
  fi
}

generate_temp_grafana_password() {
  if command -v python3 >/dev/null 2>&1; then
    python3 -c 'import secrets; print(secrets.token_urlsafe(15))'
  else
    LC_ALL=C od -An -N12 -tx1 /dev/urandom | tr -d ' \n'
  fi
}

resolve_grafana_password() {
  if [[ -n "${TF_VAR_grafana_admin_password:-}" ]]; then
    validate_grafana_password "${TF_VAR_grafana_admin_password}"
    PASSWORD_SOURCE="variavel TF_VAR_grafana_admin_password"
    return 0
  fi
  if [[ -n "${GRAFANA_ADMIN_PASSWORD:-}" ]]; then
    validate_grafana_password "${GRAFANA_ADMIN_PASSWORD}"
    export TF_VAR_grafana_admin_password="${GRAFANA_ADMIN_PASSWORD}"
    PASSWORD_SOURCE="variavel GRAFANA_ADMIN_PASSWORD"
    return 0
  fi
  if tfvars_has_grafana_password; then
    PASSWORD_SOURCE="infra/terraform.tfvars"
    return 0
  fi

  if [[ "${PROMPT_PASSWORD}" == "true" ]]; then
    if [[ ! -t 0 ]]; then
      echo "[ERRO] --prompt-password exige terminal interativo ou GRAFANA_ADMIN_PASSWORD." >&2
      return 1
    fi
    local input_pass=""
    read -rsp "Digite a senha de admin para o Grafana (>= 10 chars, != 'admin'): " input_pass
    echo "" >&2
    validate_grafana_password "${input_pass}"
    export TF_VAR_grafana_admin_password="${input_pass}"
    PASSWORD_SOURCE="informada manualmente"
    return 0
  fi

  GENERATED_GRAFANA_PASSWORD="$(generate_temp_grafana_password)"
  validate_grafana_password "${GENERATED_GRAFANA_PASSWORD}"
  export TF_VAR_grafana_admin_password="${GENERATED_GRAFANA_PASSWORD}"
  PASSWORD_SOURCE="temporaria gerada automaticamente"
  echo "Senha temporaria gerada para esta sessao do Grafana (sera exibida ao final com a URL)."
}

cd "${REPO_ROOT}"

if [[ "${ACTION}" == "down" ]]; then
  echo "Desligando toda a stack ECS na AWS (${AWS_REGION})..."
  if [[ "${DRY_RUN}" == "true" ]]; then
    echo "[DRY-RUN] terraform -chdir=infra apply -var=\"create_ecs=false\" ${EXTRA_TF_ARGS[*]:-}"
    exit 0
  fi
  terraform -chdir=infra apply -var="create_ecs=false" ${EXTRA_TF_ARGS[@]+"${EXTRA_TF_ARGS[@]}"}
  echo "Clusters ECS ativos em ${AWS_REGION}:"
  aws ecs list-clusters --region "${AWS_REGION}" --output json
  exit 0
fi

if [[ "${ACTION}" == "status" ]]; then
  echo "=== Clusters ECS em ${AWS_REGION} ==="
  aws ecs list-clusters --region "${AWS_REGION}" --output json
  echo ""
  echo "=== Outputs Terraform ==="
  terraform -chdir=infra output
  API_URL="$(terraform -chdir=infra output -raw ecs_service_url 2>/dev/null || true)"
  FE_URL="$(terraform -chdir=infra output -raw frontend_service_url 2>/dev/null || true)"
  GF_URL="$(terraform -chdir=infra output -raw grafana_service_url 2>/dev/null || true)"
  if [[ -n "${API_URL}" && "${API_URL}" != "null" ]]; then
    echo ""
    echo "=== Teste HTTPS Endpoints ==="
    echo -n "API /health: "
    curl -s -o /dev/null -w "HTTP %{http_code}\n" "${API_URL}/health" || true
    echo -n "Frontend /_stcore/health: "
    curl -s -o /dev/null -w "HTTP %{http_code}\n" "${FE_URL}/_stcore/health" || true
    echo -n "Grafana /api/health: "
    curl -s -o /dev/null -w "HTTP %{http_code}\n" "${GF_URL}/api/health" || true
  fi
  exit 0
fi

echo "Consultando ultimas tags publicadas nos 5 repositorios ECR (${AWS_REGION})..."
API_TAG="$(get_latest_ecr_tag "api")"
FE_TAG="$(get_latest_ecr_tag "frontend")"
PROM_TAG="$(get_latest_ecr_tag "prometheus")"
SD_TAG="$(get_latest_ecr_tag "prometheus-sd")"
GF_TAG="$(get_latest_ecr_tag "grafana")"

echo "  - api:           ${API_TAG}"
echo "  - frontend:      ${FE_TAG}"
echo "  - prometheus:    ${PROM_TAG}"
echo "  - prometheus-sd: ${SD_TAG}"
echo "  - grafana:       ${GF_TAG}"

if [[ "${DRY_RUN}" == "true" ]]; then
  echo ""
  echo "[DRY-RUN] Comando Terraform planejado:"
  echo "terraform -chdir=infra apply -var=\"create_ecs=true\" \\"
  echo "  -var=\"image_tag=${API_TAG}\" \\"
  echo "  -var=\"frontend_image_tag=${FE_TAG}\" \\"
  echo "  -var=\"prometheus_image_tag=${PROM_TAG}\" \\"
  echo "  -var=\"prometheus_sd_image_tag=${SD_TAG}\" \\"
  echo "  -var=\"grafana_image_tag=${GF_TAG}\" ${EXTRA_TF_ARGS[*]:-}"
  exit 0
fi

resolve_grafana_password

echo ""
echo "Subindo stack ECS + Prometheus + Grafana na AWS..."
terraform -chdir=infra apply \
  -var="create_ecs=true" \
  -var="image_tag=${API_TAG}" \
  -var="frontend_image_tag=${FE_TAG}" \
  -var="prometheus_image_tag=${PROM_TAG}" \
  -var="prometheus_sd_image_tag=${SD_TAG}" \
  -var="grafana_image_tag=${GF_TAG}" \
  ${EXTRA_TF_ARGS[@]+"${EXTRA_TF_ARGS[@]}"}

echo ""
echo "=== URLs Geradas (aguarde ~2 min para os containers responderem HTTP 200) ==="
echo "API (Swagger/Health): $(terraform -chdir=infra output -raw ecs_service_url)/docs"
echo "Frontend Streamlit:   $(terraform -chdir=infra output -raw frontend_service_url)"
echo "Grafana (user=admin): $(terraform -chdir=infra output -raw grafana_service_url)"
if [[ -n "${GENERATED_GRAFANA_PASSWORD}" ]]; then
  echo "Grafana Senha (sessao): ${GENERATED_GRAFANA_PASSWORD}"
  echo "  -> Guarde apenas durante esta sessao; nada foi gravado em disco e ela expira no 'down'."
else
  echo "Grafana Senha:        (${PASSWORD_SOURCE})"
fi
echo "Prometheus (VPC):     $(terraform -chdir=infra output -raw prometheus_internal_url)"
