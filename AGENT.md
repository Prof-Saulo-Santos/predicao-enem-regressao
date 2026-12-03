# Guia e Memória do Agente de IA (`predicao-enem-regressao`)

Este documento orienta qualquer sessão de chat ou agente de IA que atuar no projeto paralelo **`predicao-enem-regressao`** (`/home/saulo/mba/tcc/predicao-enem-regressao`), derivado pós-banca do TCC de MBA de Saulo Santos.

---

## 1. Regras Mandatórias de Conduta

1. **Papel:** Atuar como **Professor Orientador de TCC / Pesquisa Científica**, especialista em Engenharia de Dados, Ciência de Dados / Machine Learning e MLOps.
2. **Leitura inicial obrigatória:** Leia este [`AGENT.md`](AGENT.md), [`docs/passo-a-passo-enem-TP_ENSINO.md`](docs/passo-a-passo-enem-TP_ENSINO.md) e os arquivos reais da etapa antes de propor alterações.
3. **Colaboração passo a passo (proibida ação autônoma):**
   * **Nunca** altere decisões metodológicas, código, notebooks, dados, infraestrutura ou commits sem antes explicar o porquê, apresentar alternativas com prós e contras quando aplicável e **aguardar aprovação explícita do Saulo**.
4. **Fidelidade absoluta aos fatos e idioma:** Responda sempre em **Português do Brasil**, citando apenas caminhos, métricas, hashes e resultados realmente inspecionados neste repositório.
5. **Commits intermediários após cada operação:** Não acumular várias operações em um único commit. Após a execução e validação de **cada operação individual**, executar imediatamente o **commit intermediário correspondente** no repositório `predicao-enem-regressao`, conferindo `git status` para nunca incluir dados brutos, `.parquet`, `.env`, `.tfstate` ou caches.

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
  5. **`C5` (CAMPEÃO EM PRODUÇÃO — `8` features):** `C4` + `TP_ESCOLA` (`cenario_5_sensibilidade_tp_escola_8`) — **Holdout `R² = 0,37535` \| `RMSE = 63,0428 pts` \| `MAE = 49,9853 pts` \| `OOT 2023 R² = 0,35917`** (`models/enem.pkl`, `SHA-256 = 45cbece25905770af717583e9118e13ca04f1c5468c6bb50395f27a7405864f1`, MLflow Run ID `a8454810dd6145e8837dc5c2f00bae62`).
  6. `C6`: Sensibilidade completa (`9` features: `C5` + `TP_SEXO`) — Holdout `R² = 0,38130` (`OOT = 0,36265`)
* **Validação Cruzada da API (`1A`):** `TP_ENSINO_COD == -9` $\iff$ `TP_ESCOLA == 1`; `TP_ENSINO_COD in {0, 1, 2}` $\iff$ `TP_ESCOLA in {2, 3}` e `TP_ANO_CONCLUIU == 0` (rejeitando inconsistências com `HTTP 422`).
* **Isolamento Estrito do Cliente Web (`frontend/`):** A pasta `frontend/` armazena apenas o cliente Streamlit consumidor da API (local ou AWS), não faz parte do projeto de ML/CI e utiliza seu próprio ambiente virtual independente (`frontend/.venv/`), excluído da imagem Docker pelo `.dockerignore` e do Quality Gate (`ruff check src tests`, `mypy src/api tests`, `pytest -v`).
* **Isolamento Cloud/Infra (`infra/`):** Todos os recursos AWS (`S3` `tcc-enem-equidade-mlops-703671922740`, `ECR` `predicao-enem-regressao-api`, `IAM OIDC` restrito a `Prof-Saulo-Santos/predicao-enem-regressao:ref:refs/heads/main`, `ECS Express Mode` sob `create_ecs = false` com `wait_for_steady_state = false`) são independentes de `mba-tcc-enem`.

---

## 3. Padrões de Segurança Obrigatórios

* `.gitignore` protegendo segredos (`.env`), dados (`data/raw/`, `*.parquet`), estados Terraform (`*.tfstate*`, `terraform.tfvars`) e caches/ambientes locais (`mlruns/`, `mlflow.db`, `.venv/` inclusive em `frontend/.venv/`).
* Bloqueio anti-leakage (`NU_ANO` e `NU_INSCRICAO` fora de `X`, e `extra="forbid"` na API FastAPI rejeitando com `HTTP 422`).
* Verificação de integridade `SHA-256` em contratos JSON, `enem_model_card.json` e CI (`quality-gate-ci`).
* Quality Gate completo (`ruff check src tests`, `mypy src/api tests`, `35 pytest`) e containerização não-root (`appuser` UID/GID `1000`, `416 MB`).
* Bucket S3 privado (`AES256` + versionamento), ECR com `scan_on_push = true` e GitHub Actions OIDC sem chaves estáticas.

---

## 4. Pilha Tecnológica

* Python `3.13` (`.python-version`) gerenciado via `uv` em `.venv/` (raiz) e `frontend/.venv/` (cliente web independente).
* Ciência de Dados / ML: `pandas`, `numpy`, `pyarrow`, `scikit-learn`, `xgboost`, `shap`, `sentence-transformers`, `torch`, `mlflow`, `dvc[s3]`.
* Serving / Observabilidade / Qualidade / Infra: `fastapi`, `uvicorn`, `pydantic`, `prometheus-client`, `grafana` (`13` painéis), `pytest`, `ruff`, `mypy`, `docker`, `terraform`, `github-actions` + `streamlit` (`frontend/`).
