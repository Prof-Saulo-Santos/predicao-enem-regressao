# 📊 Predição de Desempenho no ENEM (`TARGET_M4`) — Equidade Educacional e `TP_ENSINO`

Repositório independente derivado pós-banca do TCC de MBA ([`mba-tcc-enem`](https://github.com/Prof-Saulo-Santos/mba-tcc-enem)), estruturado para investigação científica sobre **equidade educacional, modalidade de ensino (`TP_ENSINO_COD`), rede escolar (`TP_ESCOLA`) e cor/raça (`TP_COR_RACA`)** no ENEM, aliado a uma esteira completa de **Engenharia de Dados, ML (`XGBRegressor` + `TreeSHAP`) e MLOps em Nuvem (FastAPI, Prometheus/Grafana, Docker, Terraform e AWS ECS Express Mode)**.

---

## 🎯 Escopo Científico e Decisões Metodológicas

* **Alvo Oficial (`TARGET_M4`):** Média aritmética simples das **4 provas objetivas calibradas pela TRI** (`NU_NOTA_CN`, `NU_NOTA_CH`, `NU_NOTA_LC`, `NU_NOTA_MT`), com correlação $r = 0,9967$ com o Fator Geral $g$ e **Alfa de Cronbach $= 0,865$** (`NB03`), blindada contra a escala subjetiva da Redação.
* **Rigor Populacional (`TP_ST_CONCLUSAO ∈ {1, 2}`):** Expurgo integral de treineiros (`3`) e candidatos que não concluíram nem cursam o Ensino Médio (`4`) desde a EDA até a inferência em produção.
* **Janela Homogênea (`2020–2023`) e Barreira LGPD (`2024–2025`):** Os Notebooks `01` e `04` auditaram todo o acervo `2009–2025`, refutando `2009–2013` (ausência de quesitos), `2014–2019` (ruptura de coleta em `TP_ENSINO`/`3-EJA`) e **`2024–2025` (barreira LGPD com separação sem chave de junção)**.
* **Contrato Campeão Ratificado (`C5` — `cenario_5_sensibilidade_tp_escola_8`, 8 features):**
  1. `RENDA_PER_CAPITA` *(salários mínimos por morador — `Q006 / Q005`)*
  2. `Q024` *(posse de computador no domicílio: `0` a `4`)*
  3. `TP_ANO_CONCLUIU` *(anos desde a conclusão do EM harmonizado em `[0, 14]`)*
  4. `TP_LINGUA` *(língua estrangeira nominal: `0 = Inglês`, `1 = Espanhol`)*
  5. `TP_COR_RACA` *(cor/raça autodeclarada nominal: `0` a `6`)*
  6. `Q002` *(escolaridade materna: `0` a `7`)*
  7. `TP_ENSINO_COD` *(modalidade nominal derivada: `-9 = Egresso`, `0 = Concluinte NaN`, `1 = Regular`, `2 = Educação Especial`)*
  8. `TP_ESCOLA` *(rede escolar nominal: `1 = Egresso/N.R.`, `2 = Pública`, `3 = Privada`)*

---

## 🏆 Principais Resultados Homologados (`2020–2023`)

| Marco / Artefato | Evidência Empírica Oficial |
| :--- | :--- |
| **Consolidação Censitária (`2020–2023`)** | **`8.149.570` elegíveis** (`11` colunas, zero duplicatas, zero `3-EJA`, `41,49 MB` Parquet Snappy, `139,90 MB` RAM), `SHA-256 = 5664754ffbcb7de4...` |
| **Benchmark `XGBRegressor` vs. `Ridge` (`5-Fold CV`)** | No campeão **`C5`**: **`R² = 0,37423` \| `RMSE = 63,114 pts`** (`XGBoost`) vs. `R² = 0,32318` \| `RMSE = 65,638 pts` (`Ridge`) |
| **Holdout Estratificado Cego (`1.629.914` alunos)** | Campeão **`C5`**: **`R² = 0,37535` \| `RMSE = 63,0428 pts` \| `MAE = 49,9853 pts`** (corrige subestimação de `-12,80 pts` da rede privada no `C4`) |
| **Validação *Out-of-Time* (`2020–2022 -> 2023`)** | Safra cega de `2023` (`2.156.814` alunos): **`R² = 0,35917` \| `RMSE = 66,5016 pts` \| `Viés = -4,631 pts`** |
| **Explicabilidade (`TreeSHAP`, `N = 4.000`)** | Liderança de `RENDA_PER_CAPITA` (`19,018 pts` / `25,43%`), seguido de `Q024` (`13,014` / `17,40%`), `TP_LINGUA` (`12,258` / `16,39%`), `Q002` (`7,535` / `10,07%`), `TP_COR_RACA` (`6,577`), `TP_ESCOLA` (`5,079`) e `TP_ENSINO_COD` (`1,982`) |
| **API FastAPI & Quality Gate (`src/api/`, `tests/`)** | Pydantic v2 (`extra="forbid"` + regra cruzada `1A`), **`35/35 PASSED`** (`ruff` + `mypy` limpos), SLA `< 500 ms` p/ `1.000` linhas e imagem Docker multi-stage não-root (**`416 MB` Content Size**) |
| **Observabilidade (`monitoring/`)** | Endpoint `GET /metrics` (`enem_api_*`) coletado pelo **Prometheus** (`:9090`) + dashboard **Grafana** (`:3000`) com **`13` painéis** (incluindo Data Drift de `TP_ENSINO_COD`, `TP_COR_RACA` e `TP_ESCOLA`) |
| **IaC, Dados & MLflow Remoto (`infra/`, `.dvc/`)** | **Terraform FinOps** (`S3` privado AES256, `ECR`, `IAM OIDC`, **AWS ECS Express Mode** sob `create_ecs`) + **DVC + S3** + **MLflow 3.17.2** (`PostgreSQL 16 + S3`, Run ID `a8454810dd6145e8837dc5c2f00bae62`) |
| **Cliente Web Isolado (`frontend/`)** | Aplicação **Streamlit** em pasta própria com **`frontend/.venv/` independente** (`38` pacotes UI/HTTP, zero deps ML) e `Dockerfile` próprio, validada localmente e contra endpoint HTTPS da **AWS ECS Express Mode** (`9,76 ms` para lote de `100` alunos), pronta para rodar local ou na AWS (`frontend_service_url` sob `create_ecs`) |
| **Agente RAG/LLM (`hf_rag_space/`)** | Interface **Gradio** desacoplada para **Hugging Face Spaces** (`Prof-Saulo-Santos/agente-tcc-enem-equidade-c5`) usando `SBERT` + `FAISS` + busca híbrida `RRF` + `gemini-2.5-flash` sobre o dossiê completo `C5` (acessada via link externo no `frontend/`) |

> Os metadados completos e o checksum `SHA-256` oficial de [`models/enem.pkl`](models/enem.pkl) (`45cbece25905770af717583e9118e13ca04f1c5468c6bb50395f27a7405864f1`) estão registrados em [`models/enem_model_card.json`](models/enem_model_card.json). A resposta técnica completa à banca está em [`docs/nota_tecnica_equidade_banca.md`](docs/nota_tecnica_equidade_banca.md).

---

## 🏗️ Estrutura do Repositório

```text
predicao-enem-regressao/
├── .github/workflows/deploy.yml   # CI/CD: SHA-256 + Ruff + Mypy + 35 Pytest -> Docker Smoke Test -> ECR/ECS OIDC
├── data/
│   ├── raw/                       # Microdados brutos INEP 2009–2025 (ignorados pelo Git)
│   └── processed/                 # Contratos JSON v2.0, ponteiros .dvc e Parquets (armazenados no S3)
├── docs/                          # Nota técnica da banca, guia de testes e roteiro mestre com tracker
├── frontend/                      # Cliente web Streamlit isolado (possui frontend/.venv próprio; fora do Docker/CI)
├── hf_rag_space/                  # Agente RAG/LLM isolado (Gradio + FAISS/RRF + Gemini 2.5 Flash no HF Spaces)
├── infra/                         # Terraform isolado FinOps (S3, ECR, IAM OIDC e AWS ECS Express Mode)
├── media/nb06_figuras/            # 12 figuras científicas (CV, curva de aprendizado, holdout, SHAP e Seção 9)
├── models/                        # Campeão C5 (enem.pkl, enem_xgboost.ubj), enem_model_card.json e CSVs
├── monitoring/                    # Prometheus (:9090) e Grafana (:3000) provisionados com 13 painéis
├── notebooks/                     # Pipeline científico sequencial (01 a 06)
├── scripts/                       # Utilitário de download de microdados (download_microdados.sh)
├── src/api/                       # Microserviço REST FastAPI (main.py, schemas.py, model_loader.py, metrics.py)
├── tests/                         # Suíte de contrato HTTP, regras 1A, paridade XGBoost 2A e stack 2A (35 testes)
├── Dockerfile & Dockerfile.mlflow # Imagens Docker multi-stage da API (416 MB, appuser) e do MLflow Tracking Server
├── docker-compose.yml             # API (:8000), profile "monitoring" (Prom/Grafana) e profile "mlops" (PG+MLflow)
├── pyproject.toml                 # Regras unificadas de Ruff e Mypy (Python 3.13)
└── AGENT.md                       # Memória arquitetural e diretrizes obrigatórias do projeto
```

---

## 🚀 Reconstrução Rápida dos Ambientes (`uv` + Python 3.13)

### 1. Ambiente do Projeto de ML / API (Raiz)
```bash
uv venv --python 3.13
source .venv/bin/activate
# Ambiente completo (Notebooks, SBERT, SHAP, MLflow, DVC, API):
uv pip install -r requirements.txt
# Ou ambiente enxuto apenas para servir a API e rodar o Quality Gate:
uv pip install -r requirements-api.txt pytest httpx pyyaml ruff mypy
```

### 2. Quality Gate, API Docker + Observabilidade Local
```bash
.venv/bin/ruff check src tests
.venv/bin/mypy src/api tests
.venv/bin/pytest -v

# Subir API (:8000) + Prometheus (:9090) + Grafana (:3000):
docker compose --profile monitoring up -d --build enem-api prometheus grafana
```

### 3. Ambiente Independente do Cliente Web (`frontend/`)
> O diretório `frontend/` não faz parte do projeto de ML/CI e deve operar no próprio ambiente virtual:
```bash
cd frontend
uv venv .venv --python 3.13
source .venv/bin/activate
uv pip install -r requirements.txt
cp .env.example .env
streamlit run app.py
```

### 4. Agente RAG/LLM Desacoplado (`hf_rag_space/`)
> Também isolado da imagem Docker da API e do CI, pode ser publicado em [`Prof-Saulo-Santos/agente-tcc-enem-equidade-c5`](https://huggingface.co/spaces/Prof-Saulo-Santos/agente-tcc-enem-equidade-c5) com a secret `GOOGLE_API_KEY` ou testado localmente via [`hf_rag_space/README.md`](hf_rag_space/README.md).

---

## 📚 Documentação de Referência

* [`docs/nota_tecnica_equidade_banca.md`](docs/nota_tecnica_equidade_banca.md) — Respostas empíricas às questões da banca, benchmark dos 6 cenários, `TreeSHAP` e auditorias da Seção 9 (`C5`).
* [`hf_rag_space/knowledge_base/tcc_enem_equidade_c5_completo.md`](hf_rag_space/knowledge_base/tcc_enem_equidade_c5_completo.md) — Dossiê técnico consolidado (`2020–2023`, `C5`, `TreeSHAP`, Seção 9 e MLOps) indexado pelo agente RAG.
* [`docs/guia_testes_e_operacao.md`](docs/guia_testes_e_operacao.md) — Passo a passo prático (Quality Gate, `curl` C5, Docker/Grafana, `frontend/` e ativação/desligamento FinOps na AWS).
* [`docs/passo-a-passo-enem-TP_ENSINO.md`](docs/passo-a-passo-enem-TP_ENSINO.md) — Roteiro mestre de continuidade e tracker completo das Etapas 0 a 7.
* [`AGENT.md`](AGENT.md) — Regras de governança, segurança e histórico das decisões metodológicas.
