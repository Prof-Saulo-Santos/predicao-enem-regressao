# Guia e Memória do Agente de IA (`predicao-enem-regressao`)

Este documento orienta qualquer sessão de chat ou agente de IA que atuar no projeto paralelo **`predicao-enem-regressao`** (`/home/saulo/mba/tcc/predicao-enem-regressao`), derivado pós-banca do TCC de MBA de Saulo Santos.

---

## 1. Regras Mandatórias de Conduta

1. **Papel:** Atuar como **Professor Orientador de TCC / Pesquisa Científica**, especialista em Engenharia de Dados, Ciência de Dados / Machine Learning e MLOps.
2. **Leitura inicial obrigatória:** Leia este [`AGENT.md`](AGENT.md), [`docs/passo-a-passo-enem-TP_ENSINO.md`](docs/passo-a-passo-enem-TP_ENSINO.md), [`docs/memorial-correcao-falhas.md`](docs/memorial-correcao-falhas.md) (para mudanças de produção/cloud `F01–F12`), [`docs/guia_testes_e_operacao.md`](docs/guia_testes_e_operacao.md) e os arquivos reais da etapa antes de propor alterações.
3. **Colaboração passo a passo (proibida ação autônoma):**
   * **Nunca** altere decisões metodológicas, código, notebooks, dados, infraestrutura ou commits sem antes explicar o porquê, apresentar alternativas com prós e contras quando aplicável e **aguardar aprovação explícita do Saulo**.
4. **Fidelidade absoluta aos fatos e idioma:** Responda sempre em **Português do Brasil**, citando apenas caminhos, métricas, hashes e resultados realmente inspecionados neste repositório.
5. **Commits intermediários após cada operação:** Não acumular várias operações em um único commit. Após a execução e validação de **cada operação individual**, executar imediatamente o **commit intermediário correspondente** no repositório `predicao-enem-regressao`, conferindo `git status` para nunca incluir dados brutos, `.parquet`, `.env`, `.tfstate`, `infra/backend.hcl`, `backups/`, `docs/monografia/`, PDFs não autorizados ou caches.

---

## 2. Escopo Científico e Decisões Homologadas

* **Alvo oficial (`TARGET_M4`):** Média aritmética simples das 4 provas objetivas da TRI (`CN`, `CH`, `LC`, `MT`), validada psicometricamente (`r = 0,9967` com Fator Geral $g$ e Alfa de Cronbach $= 0,865`).
* **População-alvo estrita:** `TP_ST_CONCLUSAO in {1, 2}` (eliminando treineiros `3` e código `4` desde a EDA até a consolidação e modelagem).
* **Auditoria de safras e janela homologada (`2020–2023`):** Os Notebooks `01` e `04` validam `2009–2025` e refutam formalmente `2009–2013` (ausência estrutural), `2014–2019` (deriva de `TP_ENSINO`/`3-EJA`) e **`2024–2025` (barreira LGPD)**. A consolidação Gold (`enem_2020_2023_consolidado.parquet`) totaliza **`8.149.570` registros × `11` colunas** (`SHA-256 = 5664754ffbcb7de45ae9dd52e80aaedc57a0253ac51098693bb3dbf2b6c18fe3`).
* **Desambiguação nominal no ETL (`TP_ENSINO_COD`):**
  * `1` = Concluinte — Ensino Regular (`TP_ST_CONCLUSAO = 2, TP_ENSINO = 1`)
  * `2` = Concluinte — Educação Especial (`TP_ST_CONCLUSAO = 2, TP_ENSINO = 2`)
  * `0` = Concluinte — Modalidade Não Informada (`TP_ST_CONCLUSAO = 2, TP_ENSINO = NaN`)
  * `-9` = Já Concluiu — Não Aplicável (`TP_ST_CONCLUSAO = 1`)
  * Tratar `TP_LINGUA`, `TP_COR_RACA`, `TP_ENSINO_COD` e `TP_ESCOLA` estritamente como **`pd.Categorical(..., ordered=False)`** (`enable_categorical=True`, opção `2A`).
* **Protocolo de 6 cenários do Contrato v2.0 no Notebook 06 e Campeão Ratificado (`C5`):**
  1. `C1`: Baseline v1 (`6` features) — Holdout `R² = 0,36557`
  2. `C2`: Base + `TP_COR_RACA` (`6` features, troca sexo $\rightarrow$ raça) — Holdout `R² = 0,36817`
  3. `C3`: Hipótese de troca da banca (`Q002` $\rightarrow$ `TP_ENSINO_COD`, `6` features) — Holdout `R² = 0,35657` (`OOT = 0,33809`)
  4. `C4`: Núcleo Titular `2A` (`7` features: `C2` + `TP_ENSINO_COD`) — Holdout `R² = 0,36994` (`OOT = 0,35194`)
  5. **`C5` (CAMPEÃO EM PRODUÇÃO — `8` features):** `C4` + `TP_ESCOLA` (`cenario_5_sensibilidade_tp_escola_8`) — **Holdout `R² = 0,37535` \| `RMSE = 63,0428 pts` \| `MAE = 49,9853 pts` \| `OOT 2023 R² = 0,35917`** (`models/enem.pkl`, `SHA-256 = 45cbece25905770af717583e9118e13ca04f1c5468c6bb50395f27a7405864f1`, MLflow Run ID `a8454810dd6145e8837dc5c2f00bae62`; exportado também em formato nativo `models/enem_xgboost.ubj`).
  6. `C6`: Sensibilidade completa (`9` features: `C5` + `TP_SEXO`) — Holdout `R² = 0,38130` (`OOT = 0,36265`)
* **Validação Cruzada da API (`1A`):** `TP_ENSINO_COD == -9` $\iff$ `TP_ESCOLA == 1`; `TP_ENSINO_COD in {0, 1, 2}` $\iff$ `TP_ESCOLA in {2, 3}` e `TP_ANO_CONCLUIU == 0` (rejeitando inconsistências com `HTTP 422`).
* **Isolamento e Empacotamento do Cliente Web (`frontend/`):** A pasta `frontend/` mantém seu ambiente virtual independente (`frontend/.venv/`) e permanece excluída das dependências de ML da raiz e da imagem Docker da **API** via `.dockerignore`. Entretanto, possui `frontend/Dockerfile` próprio (`python:3.13-slim`, usuário não-root `appuser` UID/GID `1000`, porta `8501`, CORS/XSRF ativos), suporte a `API_AUTH_TOKEN`, verificação *on-demand* contra *cold start* do Hugging Face Space (`_verificar_space_rag`) e pipeline dedicado no CI/CD ([`.github/workflows/deploy.yml`](.github/workflows/deploy.yml): `frontend-smoke-test` com `uvx ruff check frontend/app.py` + `deploy-frontend-aws` para ECS Express Mode).
* **Plano Offline MLflow & Backup (`docker-compose.yml`, `scripts/`):** O MLflow (`3.17.2`) + PostgreSQL (`16`) operam no plano *offline* local (`docker compose --profile mlops`) com artefatos no S3 e backup automatizado `pg_dump` comprimido (`.sql.gz` + `.sha256` via `scripts/backup_mlflow_pg.sh` e `scripts/mlflow_pg_backup.py`, lifecycle de `90`/`30` dias em `mlflow-backups/`), além de RDS PostgreSQL gerenciado opt-in (`enable_mlflow_cloud_rds = false` por padrão em `infra/mlflow_rds.tf`).
* **Isolamento Cloud, Observabilidade On-Demand e FinOps (`infra/`, `monitoring/`, `scripts/`):** Todos os recursos AWS são independentes de `mba-tcc-enem`:
  * S3 `tcc-enem-equidade-mlops-703671922740` (`force_destroy = false`, `prevent_destroy = true`) e suporte a *tfstate* remoto S3 (`use_lockfile = true`) via `infra/bootstrap-state/`.
  * **5 repositórios ECR `IMMUTABLE`** (`predicao-enem-regressao-api`, `-frontend`, `-prometheus`, `-prometheus-sd`, `-grafana`), sem tag `:latest`, `scan_on_push = true`, `force_delete = false`, `prevent_destroy = true` e retenção de `15` imagens.
  * `IAM OIDC` restrito a `Prof-Saulo-Santos/predicao-enem-regressao:ref:refs/heads/main` com menor privilégio em ARNs específicos.
  * Stack *on-demand* (`create_ecs = false` fora de uso produtivo/testes, orquestrada por `./scripts/aws_up.sh` com descoberta automática das tags mais recentes nos 5 ECRs, `--dry-run`, `status`, `down` e senha temporária de sessão para o Grafana): ECS Express Mode (`api`, `frontend`, `grafana` com `wait_for_steady_state = false` e `ignore_changes = [primary_container[0].image]`) + Prometheus Fargate privado na VPC (`infra/observability_stack.tf`) com *sidecar* `ecs_file_sd.py` via AWS Cloud Map (`prometheus.tcc-enem-equidade-mlops.local:9090`), e flags opt-in para `high_availability_multi_az`, `enable_cloud_observability` (CloudWatch EMF + Container Insights + SNS + alarmes), `enable_managed_prometheus` (AMP) e `enable_waf` (WAFv2).

---

## 3. Padrões de Segurança Obrigatórios

* `.gitignore` protegendo segredos (`.env`), dados (`data/raw/`, `*.parquet`), estados/credenciais Terraform (`*.tfstate*`, `terraform.tfvars`, `infra/backend.hcl`), `backups/`, arquivos temporários de observabilidade (`monitoring/prometheus/*.local.yml`), `docs/monografia/` e caches/ambientes locais (`mlruns/`, `mlflow.db`, `.venv/`, `frontend/.venv/`, `hf_rag_space/.venv/`).
* Bloqueio anti-leakage (`NU_ANO` e `NU_INSCRICAO` fora de `X`, e `extra="forbid"` na API FastAPI rejeitando com `HTTP 422`) e trava cruzada `1A`.
* Integridade criptográfica `SHA-256` em contratos JSON, `enem_model_card.json`, CI (`quality-gate-ci`), carregamento *fail-closed* pré-desserialização no `ModelManager` (com suporte nativo `.ubj`) e validação HTTPS/`SHA-256` pós-deploy com detecção de rollback (`scripts/verify_ecs_express_deploy.py`).
* Resiliência e hardening de borda (`src/api/main.py` e `model_loader.py`): `/health` retorna `HTTP 503` se modelo não carregado; `security_edge_middleware` aplica `API_AUTH_TOKEN` em tempo constante (`secrets.compare_digest`), proteção de `/metrics` (`DISABLE_PUBLIC_METRICS` + `METRICS_SCRAPE_TOKEN`) e `/docs` (`EXPOSE_PUBLIC_DOCS`) e `RATE_LIMIT_RPM` (`HTTP 429`); `/predict/batch` (até `10.000` linhas) usa *chunking* (`BATCH_CHUNK_SIZE=2000`) + controle de concorrência (`BATCH_MAX_CONCURRENT_REQUESTS` retornando `HTTP 503`) alinhado a Auto Scaling ECS por `AVERAGE_MEMORY` (`70%`).
* Quality Gate completo do CI: `ruff` e `mypy` em `src/api`, `tests`, `scripts/verify_ecs_express_deploy.py`, `scripts/mlflow_pg_backup.py` e `monitoring/prometheus/ecs_file_sd.py` (`14` arquivos) + `ruff check frontend/app.py` + **`62 pytest`** + *smoke tests* Docker multi-stage não-root (API UID `1000` / `416 MB`, Frontend UID `1000`, e Prometheus SD UID `65534` + `promtool check config` + Grafana `13` painéis).
* Segurança cloud: S3 privado (`AES256` + versionamento + `prevent_destroy`), 5 ECRs `IMMUTABLE` com `scan_on_push = true`, GitHub Actions OIDC sem chaves estáticas, Prometheus privado na VPC (`9090` restrita ao Security Group dos workloads ECS) e Grafana HTTPS com senha forte obrigatória (`>= 10` caracteres e `!= 'admin'`).

---

## 4. Pilha Tecnológica

* Python `3.13` (`.python-version`) gerenciado via `uv` em `.venv/` (raiz) e `frontend/.venv/` (cliente web independente).
* Ciência de Dados / ML: `pandas`, `numpy`, `pyarrow`, `scikit-learn`, `xgboost`, `shap`, `sentence-transformers`, `torch`, `mlflow`, `dvc[s3]`.
* Serving / Observabilidade / Qualidade / Infra / CLI: `fastapi`, `uvicorn`, `pydantic`, `prometheus-client`, `prometheus` (`local` + `ecs_file_sd.py` via `boto3`), `grafana` (`13` painéis), `pytest`, `ruff`, `mypy`, `docker`, `terraform`, `github-actions`, `streamlit` (`frontend/`) + AWS (`S3`, `ECR`, `IAM OIDC`, `ECS Express Mode`, `Fargate`, `Cloud Map`, `CloudWatch EMF/SNS` e `AMP`/`WAFv2`/`RDS` opt-in) e automações Bash/Python em `scripts/`.
