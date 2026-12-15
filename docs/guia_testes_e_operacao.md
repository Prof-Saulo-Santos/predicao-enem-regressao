# 🧪 Guia Prático — Como Testar a Aplicação (`ENEM Equidade C5`, Front-end & Stack AWS/MLOps)

**Módulos Testados:** [`src/api/`](../src/api/), [`tests/`](../tests/), [`models/enem.pkl`](../models/enem.pkl), [`frontend/`](../frontend/), [`scripts/`](../scripts/), [`Dockerfile`](../Dockerfile), [`docker-compose.yml`](../docker-compose.yml), [`infra/`](../infra/), [`monitoring/`](../monitoring/), [`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml)  
**Modelo Ativo:** `cenario_5_sensibilidade_tp_escola_8` (**C5 — 8 features**, `SHA-256 = 45cbece25905770af717583e9118e13ca04f1c5468c6bb50395f27a7405864f1`)

---

## ⚠️ Regra de Ouro Antes de Começar: 2 Terminais e 2 Ambientes Isolados

Este repositório separa integralmente o projeto de ML/MLOps (`.venv/` na raiz) do cliente web Streamlit (`frontend/.venv/` dentro de [`frontend/`](../frontend/)). Além disso, comandos `docker compose` e `terraform -chdir=infra` devem rodar na **pasta raiz**.

| Terminal | Pasta onde deve ficar | Responsabilidade |
| :--- | :--- | :--- |
| **Terminal 1 (Raiz)** | `/home/saulo/mba/tcc/predicao-enem-regressao` | Quality Gate (`ruff`/`mypy`/`pytest`), `uvicorn`, `docker compose`, AWS CLI e `terraform` |
| **Terminal 2 (Front-end)** | `/home/saulo/mba/tcc/predicao-enem-regressao/frontend` | Ambiente virtual próprio (`frontend/.venv`) e execução do cliente Streamlit (`app.py`) |

---

## 1. Quality Gate Automatizado (Local — sem subir servidor)

**Onde rodar:** **Terminal 1** (raiz `/home/saulo/mba/tcc/predicao-enem-regressao`).

Executa lint/imports (`ruff`), tipagem estrita (`mypy` sobre `14` arquivos) e os **`62` testes automatizados** cobrindo contrato C5, regras cruzadas `1A` (`TP_ENSINO_COD × TP_ESCOLA × TP_ANO_CONCLUIU`), anti-leakage `extra="forbid"`, validação `SHA-256` *fail-closed* e paridade `.ubj`, `/health` `503` se degradado, proteção de borda (`API_AUTH_TOKEN`, `/metrics`, `/docs`, *rate limit*), *chunking* e trava de concorrência `503` em lotes de `10.000` linhas, métricas Prometheus/CloudWatch EMF, os `13` painéis do Grafana, verificação pós-deploy HTTPS/rollback no ECS, *service discovery* (`ecs_file_sd.py` / `aws_up.sh`) e backup/restore `pg_dump` do MLflow ([`tests/test_api_contract.py`](../tests/test_api_contract.py), [`tests/test_model_inference.py`](../tests/test_model_inference.py), [`tests/test_deploy_verification.py`](../tests/test_deploy_verification.py), [`tests/test_ecs_observability.py`](../tests/test_ecs_observability.py) e [`tests/test_mlflow_backup.py`](../tests/test_mlflow_backup.py)):

```bash
.venv/bin/ruff check src tests scripts/verify_ecs_express_deploy.py scripts/mlflow_pg_backup.py monitoring/prometheus/ecs_file_sd.py
.venv/bin/mypy src/api tests scripts/verify_ecs_express_deploy.py scripts/mlflow_pg_backup.py monitoring/prometheus/ecs_file_sd.py
.venv/bin/pytest -v

# Lint opcional do cliente Streamlit (mesma checagem do job frontend-smoke-test):
uvx ruff check frontend/app.py
```

---

## 2. Teste Rápido Direto no Python (`uvicorn` + Swagger UI)

**Onde rodar:** **Terminal 1** (raiz).

```bash
.venv/bin/uvicorn src.api.main:app --host 0.0.0.0 --port 8000
```

* **Swagger UI (testar pelo navegador):** `http://localhost:8000/docs`
* **Endpoint Prometheus:** `http://localhost:8000/metrics`
* Pressione `Ctrl + C` antes de subir a stack Docker na porta `:8000`.

---

## 3. Teste Completo Local: API Docker + Prometheus + Grafana (`13` Painéis) + Front-end

### Passo 3.1 — Subir API + Prometheus + Grafana (**Terminal 1 — raiz**)

```bash
docker compose --profile monitoring up -d --build enem-api prometheus grafana
```

*(Sobe `predicao-enem-api` em `:8000`, `predicao-enem-prometheus` em `:9090` e `predicao-enem-grafana` em `:3000`. Caso o stack `mlops` com MLflow `:5001` e Postgres `:5433` esteja ativo, ele permanece intacto.)*

### Passo 3.2 — Validar Endpoints C5 via `curl` (**Terminal 1 — raiz**)

1. **Saúde e checksum SHA-256 (`GET /health`):**
   ```bash
   curl -s http://localhost:8000/health | python3 -m json.tool
   ```
   *(Esperado: `"status": "healthy"`, `"model_loaded": true`, `"artifact_sha256": "45cbece25905770af717583e9118e13ca04f1c5468c6bb50395f27a7405864f1"`.)*

2. **Governança e Model Card (`GET /info`):**
   ```bash
   curl -s http://localhost:8000/info | python3 -m json.tool
   ```
   *(Esperado: `"cenario_aprovado": "cenario_5_sensibilidade_tp_escola_8"`, `"mlflow_run_id_campeao": "a8454810dd6145e8837dc5c2f00bae62"`.)*

3. **Predição individual C5 (`POST /predict` — Concluinte Ensino Regular, Escola Pública):**
   ```bash
   curl -s -X POST http://localhost:8000/predict \
     -H "Content-Type: application/json" \
     -d '{"RENDA_PER_CAPITA": 1.5, "Q024": 1, "TP_ANO_CONCLUIU": 0, "TP_LINGUA": 0, "TP_COR_RACA": 3, "Q002": 4, "TP_ENSINO_COD": 1, "TP_ESCOLA": 2}' | python3 -m json.tool
   ```
   *(Esperado: `{"target_m4": 541.54, ...}`.)*

4. **Predição vetorial em lote (`POST /predict/batch` — Pública vs. Privada vs. Egresso):**
   ```bash
   curl -s -X POST http://localhost:8000/predict/batch \
     -H "Content-Type: application/json" \
     -d '{
       "candidatos": [
         {"RENDA_PER_CAPITA": 1.5, "Q024": 1, "TP_ANO_CONCLUIU": 0, "TP_LINGUA": 0, "TP_COR_RACA": 3, "Q002": 4, "TP_ENSINO_COD": 1, "TP_ESCOLA": 2},
         {"RENDA_PER_CAPITA": 1.5, "Q024": 1, "TP_ANO_CONCLUIU": 0, "TP_LINGUA": 0, "TP_COR_RACA": 3, "Q002": 4, "TP_ENSINO_COD": 1, "TP_ESCOLA": 3},
         {"RENDA_PER_CAPITA": 1.5, "Q024": 1, "TP_ANO_CONCLUIU": 4, "TP_LINGUA": 0, "TP_COR_RACA": 3, "Q002": 4, "TP_ENSINO_COD": -9, "TP_ESCOLA": 1}
       ]
     }' | python3 -m json.tool
   ```

5. **Bloqueio Anti-Leakage (`NU_ANO` $\rightarrow$ `HTTP 422`):**
   ```bash
   curl -i -X POST http://localhost:8000/predict \
     -H "Content-Type: application/json" \
     -d '{"RENDA_PER_CAPITA": 1.5, "Q024": 1, "TP_ANO_CONCLUIU": 0, "TP_LINGUA": 0, "TP_COR_RACA": 3, "Q002": 4, "TP_ENSINO_COD": 1, "TP_ESCOLA": 2, "NU_ANO": 2023}'
   ```

6. **Bloqueio Inconsistência Cruzada `1A` (`TP_ENSINO_COD=-9` com `TP_ESCOLA=3` $\rightarrow$ `HTTP 422`):**
   ```bash
   curl -i -X POST http://localhost:8000/predict \
     -H "Content-Type: application/json" \
     -d '{"RENDA_PER_CAPITA": 1.5, "Q024": 1, "TP_ANO_CONCLUIU": 2, "TP_LINGUA": 0, "TP_COR_RACA": 3, "Q002": 4, "TP_ENSINO_COD": -9, "TP_ESCOLA": 3}'
   ```

### Passo 3.3 — Abrir o Cliente Web Isolado (**Terminal 2 — pasta `frontend/`**)

```bash
cd frontend
# Apenas na 1ª vez (se frontend/.venv ainda não existir):
uv venv .venv --python 3.13
uv pip install --python .venv/bin/python -r requirements.txt
cp .env.example .env

# Para executar:
source .venv/bin/activate
streamlit run app.py
```

No navegador (`http://localhost:8501`), mantenha **`http://localhost:8000`** na barra lateral e dispare consultas pelas abas **Simulador Individual**, **Lote & Drift de Equidade** e **Governança & Guardrails 422**.

### Passo 3.4 — Conferir Prometheus (`:9090`) e Grafana (`:3000`)
* **Prometheus:** abra `http://localhost:9090/targets` e confirme `enem-equidade-api` em **`UP`**.
* **Grafana:** entre em `http://localhost:3000` (`admin` / `admin`) $\rightarrow$ **`Dashboards` $\rightarrow$ `ENEM Equidade TARGET_M4` $\rightarrow$ `ENEM Equidade C5 — Observabilidade API & Data Drift`** (`13` painéis, incluindo `TP_ENSINO_COD`, `TP_COR_RACA` e `TP_ESCOLA`).

### Passo 3.5 — Encerrar os Containers Locais

```bash
docker compose stop enem-api prometheus grafana
docker compose rm -f enem-api prometheus grafana
```

*(Esse formato encerra apenas a stack da API/observabilidade, preservando `mlflow-server` e `postgres` caso estejam ligados; se quiser derrubar tudo do Compose, use `docker compose --profile monitoring --profile mlops down`.)*

---

## 4. Teste Controlado na Nuvem AWS (ECS Express Mode + FinOps)

1. **Enviar imagens atualizadas para o ECR (API, Frontend, Prometheus, Sidecar ECS SD e Grafana):**
   * **Via GitHub Actions (recomendado, sem precisar de Docker local):** todo `git push` na branch `main` alterando `src/**`, `models/**`, `monitoring/**`, `Dockerfile` ou `frontend/**` constrói, executa os *smoke tests* (incluindo `promtool check config` e Grafana) e envia automaticamente todas as imagens para o ECR via OIDC com a tag SHA do commit.
   * **Ou manualmente via Docker local (use sempre tag imutável por SHA/versão, pois o ECR é `IMMUTABLE`):**
     ```bash
     TAG=$(git rev-parse HEAD)
     aws ecr get-login-password --region us-east-1 | \
       docker login --username AWS --password-stdin 703671922740.dkr.ecr.us-east-1.amazonaws.com
     docker build -t 703671922740.dkr.ecr.us-east-1.amazonaws.com/predicao-enem-regressao-api:"$TAG" .
     docker push 703671922740.dkr.ecr.us-east-1.amazonaws.com/predicao-enem-regressao-api:"$TAG"
     docker build -t 703671922740.dkr.ecr.us-east-1.amazonaws.com/predicao-enem-regressao-frontend:"$TAG" ./frontend
     docker push 703671922740.dkr.ecr.us-east-1.amazonaws.com/predicao-enem-regressao-frontend:"$TAG"
     docker build -t 703671922740.dkr.ecr.us-east-1.amazonaws.com/predicao-enem-regressao-prometheus:"$TAG" ./monitoring/prometheus
     docker push 703671922740.dkr.ecr.us-east-1.amazonaws.com/predicao-enem-regressao-prometheus:"$TAG"
     docker build -f ./monitoring/prometheus/Dockerfile.sd -t 703671922740.dkr.ecr.us-east-1.amazonaws.com/predicao-enem-regressao-prometheus-sd:"$TAG" ./monitoring/prometheus
     docker push 703671922740.dkr.ecr.us-east-1.amazonaws.com/predicao-enem-regressao-prometheus-sd:"$TAG"
     docker build -t 703671922740.dkr.ecr.us-east-1.amazonaws.com/predicao-enem-regressao-grafana:"$TAG" ./monitoring/grafana
     docker push 703671922740.dkr.ecr.us-east-1.amazonaws.com/predicao-enem-regressao-grafana:"$TAG"
     ```
2. **Ligar API + Frontend + Prometheus (VPC privada) + Grafana (HTTPS) juntos (`create_ecs=true`):**
   * **Forma automática recomendada (descobre automaticamente as últimas tags de cada ECR e gera uma senha temporária forte de sessão para o Grafana sem gravá-la em disco, caso `GRAFANA_ADMIN_PASSWORD` / `infra/terraform.tfvars` não estejam definidos):**
     ```bash
     ./scripts/aws_up.sh            # Liga os 4 serviços descobrindo tags e gerando senha temporária
     ./scripts/aws_up.sh status     # Confere endpoints HTTPS (/health, /_stcore/health, /api/health)
     ```
     *(Use `--prompt-password` se preferir digitar manualmente uma senha própria, ou `--auto-approve` para pular a confirmação do Terraform.)*
   * **Ou manualmente via Terraform (definindo senha forte `>= 10` caracteres via `-var` ou em `infra/terraform.tfvars`):**
     ```bash
     TAG=$(git rev-parse HEAD)
     terraform -chdir=infra apply \
       -var="create_ecs=true" \
       -var="image_tag=$TAG" \
       -var="frontend_image_tag=$TAG" \
       -var="prometheus_image_tag=$TAG" \
       -var="prometheus_sd_image_tag=$TAG" \
       -var="grafana_image_tag=$TAG" \
       -var="grafana_admin_password=<DEFINA_SUA_SENHA_FORTE>"
     terraform -chdir=infra output ecs_service_url
     terraform -chdir=infra output frontend_service_url
     terraform -chdir=infra output grafana_service_url
     ```
   *(Com `wait_for_steady_state = false`, aguarde ~2 min até os endpoints HTTPS responderem. O Prometheus descobre dinamicamente todas as tasks ativas da API via `ecs_file_sd.py` dentro da VPC usando Cloud Map privado `prometheus.tcc-enem-equidade-mlops.local:9090`, mantendo a porta `9090` fechada à internet pública, enquanto o Grafana entrega os 13 painéis via `grafana_service_url`.)*
3. *(Opcional)* **Alternativa híbrida local (quando `enable_cloud_prometheus_grafana=false`):** copie [`monitoring/prometheus/prometheus.aws.yml`](../monitoring/prometheus/prometheus.aws.yml) para `monitoring/prometheus/prometheus.aws.local.yml` (ignorado pelo Git), substitua `SEU-SERVICO.ecs.us-east-1.on.aws` pelo domínio de `ecs_service_url` (**sem `https://`**) e rode:
   ```bash
   PROMETHEUS_CONFIG_FILE=./monitoring/prometheus/prometheus.aws.local.yml \
     docker compose --profile monitoring up -d --no-deps --force-recreate prometheus grafana
   ```
4. **Desligamento sob demanda pós-teste (`create_ecs=false`):**
   ```bash
   ./scripts/aws_up.sh down
   # ou: terraform -chdir=infra apply -var="create_ecs=false"
   ```
   *(Desliga **todos** os recursos de compute e rede temporária — API, Streamlit, Prometheus, sidecar SD, Grafana, Cloud Map, Security Groups e ALBs — mantendo S3, dados DVC, backups MLflow e os 5 repositórios ECR protegidos com `force_destroy = false` e `lifecycle { prevent_destroy = true }`.)*

5. *(Recomendado para governança — Backend Remoto S3 do `tfstate`):*
   Para migrar o estado local (`infra/terraform.tfstate`) para S3 versionado com lock nativo (`use_lockfile = true`), provisione o bucket dedicado em `infra/bootstrap-state/`, copie `infra/backend.tf.example` para `infra/backend.tf` e `infra/backend.hcl.example` para `infra/backend.hcl`, e execute:
   ```bash
   terraform -chdir=infra/bootstrap-state init
   terraform -chdir=infra/bootstrap-state apply
   terraform -chdir=infra init -migrate-state -backend-config=backend.hcl
   ```

---

## 5. Governança e Backup do MLflow PostgreSQL (`pg_dump` -> S3 e RDS Opt-in)

Para eliminar o ponto único de falha do volume Docker local (`predicao_enem_postgres_mlflow_data`) mantendo custo zero fora da nuvem:

1. **Executar backup manual ou agendado do PostgreSQL local do MLflow para o S3 (`SSE-AES256` + `.sha256`):**
   ```bash
   # Simulação (dry-run)
   ./scripts/backup_mlflow_pg.sh --dry-run

   # Backup real do container Docker local para s3://tcc-enem-equidade-mlops-703671922740/mlflow-backups/
   ./scripts/backup_mlflow_pg.sh

   # Alternativa local sem upload S3 (gravando em ./backups/mlflow, ignorado no Git)
   ./scripts/backup_mlflow_pg.sh --local-only --keep-local ./backups/mlflow
   ```
   *(Agendamento sugerido em `crontab -e` para execução diária às `03:00`:)*
   ```cron
   0 3 * * * /home/saulo/mba/tcc/predicao-enem-regressao/scripts/backup_mlflow_pg.sh >> /tmp/mlflow_pg_backup.log 2>&1
   ```
   *(O bucket S3 possui regra de ciclo de vida configurada no Terraform expirando backups após `90` dias e versões não atuais após `30` dias, sem afetar `dvc-store/` nem `mlflow-artifacts/`.)*

2. **Listar dumps no S3 e testar *restore* com verificação obrigatória de `SHA-256`:**
   ```bash
   .venv/bin/python -m scripts.mlflow_pg_backup list
   .venv/bin/python -m scripts.mlflow_pg_backup restore --latest --yes
   ```

3. *(Opcional — Nuvem Gerenciada):* **Ativar Amazon RDS PostgreSQL 16 para o MLflow (`enable_mlflow_cloud_rds=true`):**
   ```bash
   terraform -chdir=infra apply -var="enable_mlflow_cloud_rds=true"
   terraform -chdir=infra output mlflow_rds_endpoint
   ```
   *(Provisiona `db.t4g.micro` privado em sub-redes da VPC, criptografado com senha gerenciada no AWS Secrets Manager, `backup_retention_period = 7` dias e logs no CloudWatch; desligue com `-var="enable_mlflow_cloud_rds=false"` para preservar o perfil FinOps.)*
