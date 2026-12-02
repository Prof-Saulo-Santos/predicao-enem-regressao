# 📊 Predição de Desempenho no ENEM (`TARGET_M4`) — Equidade Educacional e `TP_ENSINO`

Repositório independente derivado do TCC de MBA ([`mba-tcc-enem`](https://github.com/Prof-Saulo-Santos/mba-tcc-enem)), estruturado para investigação científica pós-banca sobre **equidade, políticas públicas e modalidade de ensino (`TP_ENSINO_COD`)** no ENEM, mantendo esteira completa de **Engenharia de Dados, Machine Learning (`XGBRegressor` + TreeSHAP) e MLOps em Nuvem (FastAPI + Docker + Terraform + AWS ECS Express Mode)**.

---

## 🎯 Escopo Científico e Hipóteses Investigadas

1. **Modalidade de Ensino (`TP_ENSINO` / `TP_ENSINO_COD`):** Avaliar se a inclusão da modalidade de ensino evidencia diferenças estruturais relevantes entre grupos (`Ensino Regular`, `Educação Especial`, `Concluinte Não Informado` e `Já Concluiu`) visando políticas públicas de equidade.
2. **Papel da Escolaridade Materna (`Q002`):** Testar empiricamente se `Q002` deve ser substituída por `TP_ENSINO_COD` ou mantida em conjunto frente à renda per capita (`RENDA_PER_CAPITA`).
3. **Equidade Ampla (`TP_ESCOLA` e `TP_COR_RACA`):** Medir em ablação controlada o ganho preditivo e os efeitos marginais (`TreeSHAP`) ao incorporar tipo de escola e cor/raça.
4. **Rigor Amostral (`TP_ST_CONCLUSAO in {1, 2}`):** Expurgar integralmente treineiros (`3`) e candidatos que não concluíram nem cursam o Ensino Médio (`4`) desde a consolidação histórica até o modelo em produção.
5. **Janela Homogênea (`2020–2023`) e Barreira LGPD (`2024–2025`):** Os Notebooks `01` e `04` auditam todo o acervo histórico (`2009–2025`) e refutam formalmente as safras `2009–2013` (ausência estrutural de perguntas), `2014–2019` (ruptura na coleta de `TP_ENSINO`/`EJA`) e `2024–2025` (separação sem chave pela LGPD).

---

## 🛡️ Segurança e Governança de Engenharia

Este repositório reproduz os controles de segurança e governança do projeto matriz:
* **Higiene Git e Proteção de Segredos:** `.gitignore` bloqueia `.env`, `data/raw/`, `*.parquet`, `infra/.terraform/`, `*.tfstate*`, `terraform.tfvars`, `mlruns/` e `mlflow.db`.
* **Anti-Leakage & Contratos:** `NU_ANO` e `NU_INSCRICAO` permanecem fora da matriz `X`; contratos JSON e artefatos são auditados por **SHA-256**.
* **API Hardened (`src/api/`):** Pydantic v2 com `extra="forbid"` bloqueando colunas proibidas com `HTTP 422`.
* **Containerização & Cloud:** Imagem *multi-stage* com usuário não-root (`appuser`), qualidade estática (`ruff` + `mypy` + `pytest`), bucket S3 privado (`AES256`) e autenticação AWS via **IAM OIDC** sem chaves estáticas (recursos isolados para `Prof-Saulo-Santos/predicao-enem-regressao`).

---

## 🗂️ Estrutura do Projeto

```text
predicao-enem-regressao/
├── .github/workflows/   # Esteira CI/CD (SHA-256, Ruff, Mypy, Pytest, Smoke Test Docker, Deploy AWS)
├── data/
│   ├── raw/             # Microdados brutos do INEP (2009–2025, ignorados pelo Git)
│   └── processed/       # Contratos JSON, ponteiros .dvc e camadas Silver/Gold (DVC + S3)
├── docs/                # Roteiro mestre (passo-a-passo-enem-TP_ENSINO.md) e estudos
├── infra/               # Terraform isolado (S3, ECR, IAM OIDC e AWS ECS Express Mode FinOps)
├── media/               # Figuras científicas, SHAP e diagramas
├── models/              # Artefatos campeões (.pkl, .ubj) e enem_model_card.json
├── monitoring/          # Prometheus e Grafana provisionados
├── notebooks/           # Esteira científica (01 a 06)
├── scripts/             # Utilitários de ingestão
├── src/api/             # Microserviço REST FastAPI
└── tests/               # Suíte automatizada de contrato, paridade e integridade
```

---

## 🚀 Reconstrução Rápida do Ambiente (`uv` + Python 3.13)

```bash
uv venv --python 3.13
uv pip install -r requirements.txt
```

Consulte [`docs/passo-a-passo-enem-TP_ENSINO.md`](docs/passo-a-passo-enem-TP_ENSINO.md) para acompanhar o plano sequencial e o histórico de progresso por etapa.
