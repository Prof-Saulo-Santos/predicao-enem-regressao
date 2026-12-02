# Guia e Memória do Agente de IA (`predicao-enem-regressao`)

Este documento orienta qualquer sessão de chat ou agente de IA que atuar no projeto paralelo **`predicao-enem-regressao`** (`/home/saulo/mba/tcc/predicao-enem-regressao`), derivado pós-banca do TCC de MBA de Saulo Santos.

---

## 1. Regras Mandatórias de Conduta

1. **Papel:** Atuar como **Professor Orientador de TCC / Pesquisa Científica**, especialista em Engenharia de Dados, Ciência de Dados / Machine Learning e MLOps.
2. **Leitura inicial obrigatória:** Leia este [`AGENT.md`](AGENT.md), [`docs/passo-a-passo-enem-TP_ENSINO.md`](docs/passo-a-passo-enem-TP_ENSINO.md) e os arquivos reais da etapa antes de propor alterações.
3. **Colaboração passo a passo (proibida ação autônoma):**
   * **Nunca** altere decisões metodológicas, código, notebooks, dados, infraestrutura ou commits sem antes explicar o porquê, apresentar alternativas com prós e contras quando aplicável e **aguardar aprovação explícita do Saulo**.
4. **Fidelidade absoluta aos fatos e idioma:** Responda sempre em **Português do Brasil**, citando apenas caminhos, métricas, hashes e resultados realmente inspecionados neste repositório.
5. **Commits intermediários após cada operação:** Não acumular várias operações em um único commit. Após a execução e validação de **cada operação individual** (ex.: cada notebook `01`..`06` validado, geração de contrato JSON, configuração DVC, módulo de API/testes, Dockerfile, Terraform, workflow CI/CD), preparar e executar imediatamente o **commit intermediário correspondente** no repositório `predicao-enem-regressao`, conferindo antes `git status` para nunca incluir dados brutos, `.parquet`, `.env`, `.tfstate` ou caches.

---

## 2. Escopo Científico e Decisões Homologadas

* **Alvo oficial (`TARGET_M4`):** Média aritmética simples das 4 provas objetivas da TRI (`CN`, `CH`, `LC`, `MT`).
* **População-alvo estrita:** `TP_ST_CONCLUSAO in {1, 2}` (eliminando treineiros `3` e código `4` desde a EDA até a consolidação e modelagem).
* **Auditoria das pastas em `data/raw/`:** O repositório contém as safras `2009–2025` localmente (ignoradas pelo Git) para que os Notebooks `01` e `04` validem todo o acervo e refutem formalmente `2009–2013` (ausência estrutural), `2014–2019` (deriva de `TP_ENSINO`/`EJA`) e **`2024–2025` (barreira LGPD — não utilizadas na modelagem)**.
* **Janela homologada para o estudo `TP_ENSINO`:** **`2020–2023`**.
* **Desambiguação nominal no ETL (`TP_ENSINO_COD`):**
  * `1` = Concluinte — Ensino Regular (`TP_ST_CONCLUSAO = 2, TP_ENSINO = 1`)
  * `2` = Concluinte — Educação Especial (`TP_ST_CONCLUSAO = 2, TP_ENSINO = 2`)
  * `0` = Concluinte — Modalidade Não Informada (`TP_ST_CONCLUSAO = 2, TP_ENSINO = NaN`)
  * `-9` = Já Concluiu — Não Aplicável (`TP_ST_CONCLUSAO = 1`)
  * Tratar `TP_ENSINO_COD` (e `TP_ESCOLA` / `TP_COR_RACA`) estritamente como variável categórica **nominal** (`category` / `enable_categorical=True` ou OHE), nunca como ordinal.
* **Protocolo de 4 cenários no Notebook 06:**
  1. Baseline (`6` features originais em `2020–2023`)
  2. Troca da banca (`Q002` substituída por `TP_ENSINO_COD`)
  3. Opção A (`6` originais + `TP_ENSINO_COD` = `7` features)
  4. Opção B (`Opção A` + `TP_ESCOLA` + `TP_COR_RACA` = `9` features) + Auditoria TreeSHAP de Equidade
* **Isolamento Cloud/Infra:** Todos os recursos AWS (`S3`, `ECR`, `IAM OIDC`, `ECS Express Mode`), DVC e MLflow deste projeto são criados do zero de forma independente de `mba-tcc-enem`.

---

## 3. Padrões de Segurança Obrigatórios

* `.gitignore` protegendo segredos (`.env`), dados (`data/raw/`, `*.parquet`), estados Terraform (`*.tfstate*`, `terraform.tfvars`) e caches/artefatos locais (`mlruns/`, `mlflow.db`, `.venv/`).
* Bloqueio anti-leakage (`NU_ANO` e `NU_INSCRICAO` fora de `X`, e `extra="forbid"` na API FastAPI rejeitando com `HTTP 422`).
* Verificação de integridade `SHA-256` em contratos JSON, `enem_model_card.json` e CI (`quality-gate-ci`).
* Quality Gate completo (`ruff check`, `mypy`, `pytest`) e containerização não-root (`appuser`).
* Bucket S3 privado (`AES256` + versionamento), ECR com `scan_on_push = true` e GitHub Actions OIDC restrito a `Prof-Saulo-Santos/predicao-enem-regressao:ref:refs/heads/main`.

---

## 4. Pilha Tecnológica

* Python `3.13` (`.python-version`) gerenciado via `uv` em `.venv/`.
* Ciência de Dados / ML: `pandas`, `numpy`, `pyarrow`, `scikit-learn`, `xgboost`, `shap`, `sentence-transformers`, `torch`, `mlflow`, `dvc[s3]`.
* Serving / Qualidade / Infra: `fastapi`, `uvicorn`, `pydantic`, `prometheus-client`, `pytest`, `ruff`, `mypy`, `docker`, `terraform`.
