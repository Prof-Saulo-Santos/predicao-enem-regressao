# 🧭 Roteiro Mestre — Projeto Paralelo `enem-TP_ENSINO` (`predicao-enem-regressao`)

**Pasta Local:** `/home/saulo/mba/tcc/predicao-enem-regressao` *(irmã de `/home/saulo/mba/tcc/enem`)*  
**Repositório Alvo:** `Prof-Saulo-Santos/predicao-enem-regressao` *(novo repositório Git independente)*  
**Origem Científica:** Evolução pós-banca do projeto [`mba-tcc-enem`](../README.md) atendendo à sugestão do estatístico da banca para investigação de equidade e políticas públicas com `TP_ENSINO`  
**Criado em:** `30/11/2026`  
**Objetivo deste Documento:** Servir como **guia completo de continuidade (*handoff*)** para que qualquer nova sessão de chat ou janela de trabalho saiba exatamente a motivação científica, as diretrizes de segurança, as etapas ordenadas e o critério de commit de cada marco.

---

## 0. Regras Obrigatórias para o Agente de IA (Qualquer Chat)

1. **Papel:** Atuar como **Professor Orientador de TCC / Pesquisa Científica**, especialista em Engenharia de Dados, Ciência de Dados / Machine Learning e MLOps.
2. **Leitura inicial obrigatória:** Antes de propor ou executar qualquer etapa neste projeto paralelo, leia:
   * Este guia [`docs/passo-a-passo-enem-TP_ENSINO.md`](passo-a-passo-enem-TP_ENSINO.md);
   * O contexto base do projeto [`AGENT.md`](../AGENT.md), [`README.md`](../README.md) e [`docs/nota_tecnica_equidade_banca.md`](nota_tecnica_equidade_banca.md);
   * Os arquivos reais do repositório `predicao-enem-regressao` correspondentes à etapa em andamento.
3. **Colaboração passo a passo (proibida ação autônoma):**
   * **Nunca** crie ou edite código, notebooks, infraestrutura, dados ou commits sem antes explicar o porquê, apresentar alternativas com prós e contras quando aplicável e **aguardar aprovação explícita do Saulo**.
4. **Fidelidade absoluta aos fatos e idioma:** Responda sempre em **Português do Brasil**, citando exclusivamente arquivos, métricas, contratos e saídas reais inspecionadas diretamente nos artefatos do repositório.
5. **Versionamento disciplinado com commits intermediários por operação:** **Após a execução e validação de cada operação individual** (ex.: cada notebook executado/auditado, criação de contrato JSON, configuração DVC, cada bloco de API/testes, Dockerfile, Terraform ou workflow), preparar e executar imediatamente um **commit intermediário granular** no repositório `predicao-enem-regressao` (somente após validar os checks/testes daquela operação e checar `git status` para nunca incluir segredos, dados brutos, `.parquet` ou `.tfstate`). Não acumular várias operações em um único commit.

---

## 1. Escopo Científico e Decisões Metodológicas do `enem-TP_ENSINO`

### 1.1 Perguntas de Pesquisa (Sugestão do Estatístico da Banca)
1. A inclusão da modalidade de ensino (**`TP_ENSINO`**) evidencia diferenças estruturais entre grupos relevantes para políticas públicas de equidade e igualdade educacional?
2. Dado o argumento de eventual colinearidade com `RENDA_PER_CAPITA`, a escolaridade materna (**`Q002`**) deve ser **substituída** por `TP_ENSINO` ou **mantida em conjunto**?
3. Qual o ganho adicional ao incorporar variáveis de equidade social disponíveis na mesma janela (`TP_ESCOLA` e `TP_COR_RACA`)?

### 1.2 Janela Histórica e População-Alvo
* **Janela homologada:** **`2020–2023`** (4 edições homogêneas).
  * *Justificativa:* A partir de `2020`, deixa de existir a opção `3-EJA` e a coleta de `TP_ENSINO` estabiliza-se (`TP_ST_CONCLUSAO = 2` responde `1 = Ensino Regular`, `2 = Educação Especial` ou `NaN = Não informado/Ausente`, enquanto `TP_ST_CONCLUSAO = 1` vem `100% NaN`). Em `2014–2019` ocorrem rupturas de protocolo (`4 = EJA` e anomalia `TP_ENSINO = 2` em 2014; restrição apenas a concluintes em `2015–2017`; mudança em `2018–2019`).
* **Filtro populacional obrigatório (`TP_ST_CONCLUSAO in {1, 2}`):**
  * **Eliminar** treineiros (`TP_ST_CONCLUSAO = 3`) e candidatos que não concluíram nem cursam o Ensino Médio (`TP_ST_CONCLUSAO = 4`), alinhando integralmente ETL, modelagem e inferência.
  * Manter presentes nas 4 provas objetivas, notas válidas em `[0, 1000]` e questionário completo (`~8,15M–8,18M` registros finais em `2020–2023`, volume muito acima da faixa de saturação empírica da curva de aprendizado do `XGBRegressor`).
* **Alvo oficial:** `TARGET_M4 = (NU_NOTA_CN + NU_NOTA_CH + NU_NOTA_LC + NU_NOTA_MT) / 4.0` (mesmo construto psicométrico do projeto matriz; `NU_ANO` e `NU_INSCRICAO` estritamente fora da matriz `X`).

### 1.3 Resolução da Colisão no ETL (`TP_ENSINO_COD`)
Mesmo após eliminar os códigos `3` e `4` de `TP_ST_CONCLUSAO`, egressos (`TP_ST_CONCLUSAO = 1`) que marcaram `TP_ANO_CONCLUIU = 0` (*"não sei / não informei o ano"*, ex.: `9.453` registros na amostra EDA de 2023) possuem `TP_ENSINO = NaN`, colidindo com concluintes (`TP_ST_CONCLUSAO = 2`) sem modalidade declarada (`TP_ENSINO = NaN`).

Para eliminar a colisão sem inserir `TP_ST_CONCLUSAO` de forma redundante, o ETL deriva a variável categórica **nominal** **`TP_ENSINO_COD`**:
* `1` = Concluinte — Ensino Regular (`TP_ST_CONCLUSAO = 2` e `TP_ENSINO = 1`)
* `2` = Concluinte — Educação Especial (`TP_ST_CONCLUSAO = 2` e `TP_ENSINO = 2`)
* `0` = Concluinte — Modalidade Não Informada (`TP_ST_CONCLUSAO = 2` e `TP_ENSINO = NaN`)
* `-9` = Já Concluiu — Não Aplicável (`TP_ST_CONCLUSAO = 1`)

> **Atenção de Modelagem:** O domínio `{-9, 0, 1, 2}` de `TP_ENSINO_COD` (assim como `TP_ESCOLA` e `TP_COR_RACA`) é **nominal, não ordinal**. Deve ser codificado explicitamente como `category` (`enable_categorical=True` no `XGBRegressor`) ou *One-Hot Encoding*, preservando a mesma representação entre treino e API.

### 1.4 Cenários Experimentais Obrigatórios no Benchmark
1. **Cenário 1 (Baseline):** `6` features originais (`RENDA_PER_CAPITA`, `Q024`, `TP_ANO_CONCLUIU`, `TP_LINGUA`, `TP_SEXO`, `Q002`) na janela `2020–2023` sem códigos `3`/`4`.
2. **Cenário 2 (Hipótese de troca da banca):** Substituição de `Q002` por `TP_ENSINO_COD` (`6` features).
3. **Cenário 3 (Opção A — Núcleo Enxuto Aditivo):** `7` features (`6` originais + `TP_ENSINO_COD`).
4. **Cenário 4 (Opção B — Equidade Social Ampla):** `9` features (`Opção A` + `TP_ESCOLA` + `TP_COR_RACA`) + **Auditoria TreeSHAP de Equidade** em pontos TRI por subgrupo.

---

## 2. Decisões Arquiteturais Homologadas (`30/11/2026`)

* **Localização e nome da pasta local:** `/home/saulo/mba/tcc/predicao-enem-regressao` (pasta **irmã** de `/home/saulo/mba/tcc/enem`, garantindo isolamento completo entre repositórios Git).
* **Dados brutos (`45 GB` em `/home/saulo/mba/tcc/enem/data/raw`):** **cópia integral de todas as pastas de safras (`enem_2009` a `enem_2025`)** para `predicao-enem-regressao/data/raw/`, para que o próprio pipeline valide todas as edições e **refute automaticamente** nos Notebooks `01` e `04` as edições não utilizáveis (`2009–2013` por ausência estrutural de perguntas, `2014–2019` por deriva na coleta de `TP_ENSINO`/`EJA` e **`2024–2025` por impossibilidade de cruzamento imposta pela LGPD** — sem usar os dados de `2024`/`2025` na modelagem).
* **Isolamento AWS / Terraform / OIDC:** **tudo novo e separado** — criar recursos dedicados no Terraform para `predicao-enem-regressao` (novo bucket S3, novo repositório ECR, novo provedor/role IAM OIDC restrita a `Prof-Saulo-Santos/predicao-enem-regressao:ref:refs/heads/main`, novo cluster/serviço ECS Express Mode sob controle FinOps).
* **Protocolo experimental confirmado:** executar no laboratório os **4 cenários** (`Baseline 6`, `Troca Q002 -> TP_ENSINO_COD`, `Opção A: 7 features` e `Opção B: 9 features com TP_ESCOLA e TP_COR_RACA`), validando com o Saulo e o estatístico da banca qual contrato seguirá para a API/produção na Etapa 5.

---

## 3. Padrão Obrigatório de Segurança e Governança (Paridade com `mba-tcc-enem`)

Todas as etapas do novo repositório `predicao-enem-regressao` devem manter integralmente os controles de segurança implementados no projeto original:

1. **Higiene de Repositório e Proteção de Segredos (`.gitignore`):**
   * Bloquear desde o Commit 0: `.env`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `.mypy_cache/`, `.ipynb_checkpoints/`, `mlruns/`, `mlflow.db`, `scratch/`, `data/raw/`, `data/processed/*.parquet`, `data/processed/safras_consolidacao/`, `infra/.terraform/`, `infra/*.tfstate*`, `infra/terraform.tfvars`, `infra/*.tfplan`, `infra/crash.log` e rascunhos privados (`*nao-enviar-github.md`).
   * **Nunca** gravar chaves AWS, senhas de PostgreSQL ou tokens em código, notebooks ou histórico Git.
2. **Integridade Criptográfica e Anti-Leakage:**
   * Bloqueio explícito de `NU_ANO`, `NU_INSCRICAO` e de qualquer nota individual na matriz `X`.
   * Registro de hash **SHA-256** no contrato de consolidação Parquet e no `models/enem_model_card.json`, validado obrigatoriamente no Quality Gate do CI.
   * Split estratificado determinístico (`random_state` fixo) e Validação *Out-of-Time* (`2020–2022 -> 2023`).
3. **Hardening da API REST (`src/api/`):**
   * Pydantic v2 com `ConfigDict(extra="forbid")` para rejeitar com **`HTTP 422`** qualquer campo inesperado ou proibido (`NU_ANO`, `NU_INSCRICAO`, notas).
   * Validação rigorosa de domínio (`ge`/`le` e conjuntos válidos de categorias, incluindo `TP_ENSINO_COD in {-9, 0, 1, 2}`).
   * Métricas Prometheus (`/metrics`) sem explosão de cardinalidade (`route.path`, sem labels por payload/ID).
4. **Hardening de Container (`Dockerfile` e `.dockerignore`):**
   * Build *multi-stage* com `python:3.13-slim` + `uv`, copiando apenas `requirements-api.txt`, `src/api/` e `models/`.
   * Execução obrigatória com usuário **não-root** (`appuser`, UID/GID `1000`), `HEALTHCHECK` nativo e `.dockerignore` bloqueando dados, notebooks, infra e segredos.
5. **Hardening de Infraestrutura Cloud e CI/CD (`infra/` + `.github/workflows/`):**
   * Bucket **Amazon S3** com bloqueio total de acesso público (`block_public_acls`, `block_public_policy`, `ignore_public_acls`, `restrict_public_buckets`), criptografia `AES256` em repouso e versionamento ativo.
   * **Amazon ECR** com `scan_on_push = true` e política de retenção FinOps.
   * Autenticação **GitHub Actions -> AWS via IAM OIDC** (`sts:AssumeRoleWithWebIdentity`) sem chaves estáticas, com condição restrita exclusivamente a `repo:Prof-Saulo-Santos/predicao-enem-regressao:ref:refs/heads/main` e menor privilégio (*least privilege*).
   * Pipeline de 3 jobs: `quality-gate-ci` (`SHA-256` + `ruff check` + `mypy` + `pytest`) $\rightarrow$ `docker-smoke-test` (build + teste HTTP `/health`, `/predict` e bloqueio `422`) $\rightarrow$ `deploy-aws` condicional.

---

## 4. Plano Sequencial de Execução (Com Critério de Commit por Etapa)

### Etapa 0 — Bootstrap do Repositório `predicao-enem-regressao` e Fundação de Segurança
* **Ações:**
  1. Criar a pasta independente em `/home/saulo/mba/tcc/predicao-enem-regressao` (irmã de `enem/`) e inicializar `git init -b main`.
  2. Configurar remote `origin` para `Prof-Saulo-Santos/predicao-enem-regressao` (quando criado no GitHub).
  3. Criar estrutura base (`data/raw`, `data/processed`, `notebooks`, `src/api`, `tests`, `models`, `monitoring`, `infra`, `docs`, `.github/workflows`).
  4. Criar arquivos de segurança e governança: `.gitignore`, `.dockerignore`, `.python-version` (`3.13`), `pyproject.toml` (`ruff` + `mypy`), `requirements.txt`, `requirements-api.txt`, `README.md`, `AGENT.md` e copiar este roteiro para `docs/passo-a-passo-enem-TP_ENSINO.md`.
  5. Copiar todas as pastas de safras (`enem_2009` a `enem_2025`, `~45 GB`) de `/home/saulo/mba/tcc/enem/data/raw/` para `/home/saulo/mba/tcc/predicao-enem-regressao/data/raw/` para validação integral no Notebook 01 e refutação formal nos Notebooks 01/04 (incluindo barreira LGPD em `2024–2025`), e inicializar `.venv` com `uv` (Python `3.13`).
* **Critério de validação:** `git status` limpo de arquivos sensíveis/dados brutos; `uv run python --version` em `3.13`; cópia de `enem_2009..enem_2025` validada.
* **Commit esperado:** `chore(init): estrutura inicial do repositorio predicao-enem-regressao e controles de seguranca`

### Etapa 1 — Investigação Estrutural e EDA de Equidade (`01` e `02`)
* **Ações:**
  1. Adaptar `notebooks/01_investigacao_estrutural.ipynb` para auditar o recorte `2020–2023` (colunas `TP_ST_CONCLUSAO`, `TP_ENSINO`, `TP_ESCOLA`, `TP_COR_RACA`, `TP_ANO_CONCLUIU`, `Q002`, `Q006`, `Q005`, `Q024`, `TP_LINGUA`, `TP_SEXO` e notas objetivas).
  2. Adaptar `notebooks/02_eda.ipynb`: manter filtro `TP_ST_CONCLUSAO.isin([1, 2])`, **remover `TP_ENSINO` da lista de descarte**, preservar `TP_ESCOLA` e `TP_COR_RACA`, aprofundar análise bivariada/tamanhos de efeito (*Cohen's d*) entre grupos de ensino (`Regular`, `Especial`, `Concluinte NaN`, `Já Concluiu`), rede (`TP_ESCOLA`) e raça (`TP_COR_RACA`).
  3. Gerar `data/processed/enem_2023_eda_purificado.parquet` e validar ausência de códigos `3` e `4`.
* **Critério de validação:** Notebook executado de ponta a ponta sem erros; zero registros com `TP_ST_CONCLUSAO in {3, 4}` no Parquet Silver.
* **Commits intermediários esperados (por operação):**
  1. Após validar o `01_investigacao_estrutural.ipynb`: `feat(nb01): auditoria estrutural 2009-2025 e deteccao da ruptura LGPD`
  2. Após validar o `02_eda.ipynb` + Parquet Silver: `feat(nb02): eda de equidade 2023 com TP_ENSINO sem treineiros`

### Etapa 2 — Engenharia de Features, `TP_ENSINO_COD` e Mapeamento Semântico (`03` e `04`)
* **Ações:**
  1. Adaptar `notebooks/03_engenharia_features.ipynb`: implementar derivação da variável nominal **`TP_ENSINO_COD`** (`1`, `2`, `0`, `-9`) resolvendo a colisão de egressos com `TP_ANO_CONCLUIU = 0`; testar correlação/colinearidade entre `Q002` e `RENDA_PER_CAPITA`; executar ablação preliminar em 2023 comparando os 4 cenários.
  2. Exportar `data/processed/contrato_features_modelagem.json` documentando `TP_ENSINO_COD` e (se aprovado para estudo) `TP_ESCOLA` e `TP_COR_RACA`, com especificação clara de tipos nominais vs. ordinais.
  3. Adaptar `notebooks/04_varredura_semantica.ipynb` para gerar `data/processed/schema_mapping_historico.json` restrito à janela homogênea **`2020–2023`**, validando estabilidade de domínio e ausência de `3-EJA`.
* **Critério de validação:** Zero colisão entre egressos e concluintes sem modalidade; contratos JSON válidos e alinhados.
* **Commits intermediários esperados (por operação):**
  1. Após validar `03_engenharia_features.ipynb` + `contrato_features_modelagem.json`: `feat(nb03): engenharia de TP_ENSINO_COD e contrato de features`
  2. Após validar `04_varredura_semantica.ipynb` + `schema_mapping_historico.json`: `feat(nb04): varredura semantica 2009-2025 e homologacao da janela 2020-2023`

### Etapa 3 — Consolidação Censitária `2020–2023` e Versionamento DVC (`05`)
* **Ações:**
  1. Adaptar `notebooks/05_consolidacao_historica.ipynb` para processar em *chunks* exclusivamente os anos **`2020` a `2023`**.
  2. Aplicar explicitamente `TP_ST_CONCLUSAO.isin([1, 2])` em `processar_chunk_enem`, derivar `TP_ENSINO_COD` (`int8`/`category`), `RENDA_PER_CAPITA` deflacionada em Salários Mínimos, e (para suportar o Cenário 4) incluir `TP_ESCOLA` e `TP_COR_RACA` com *downcasting* compacto.
  3. Gerar `data/processed/enem_2020_2023_consolidado.parquet` (`~8,15M–8,18M` registros, zero nulos, zero duplicatas) e `data/processed/contrato_consolidacao_2020_2023.json` com **SHA-256**.
  4. Configurar DVC (`.dvc/config`) e versionar os arquivos `.parquet` com ponteiros `.dvc` rastreados no Git (mantendo os `.parquet` fora do Git).
* **Critério de validação:** Contagens anuais (`2020–2023`) auditadas contra os dados brutos; zero códigos `3`, `4` ou `EJA`; `SHA-256` registrado; `.parquet` ignorado pelo `git status`.
* **Commits intermediários esperados (por operação):**
  1. Após validar `05_consolidacao_historica.ipynb` + contrato JSON: `feat(nb05): consolidacao censitaria 2020-2023 sem treineiros e contrato sha256`
  2. Após configurar DVC e gerar ponteiros `.dvc`: `chore(dvc): versionamento das camadas silver e gold via S3`

### Etapa 4 — Treinamento Comparativo, Ablação da Banca, OOT e TreeSHAP de Equidade (`06`)
* **Ações:**
  1. Configurar MLflow Tracking remoto (`PostgreSQL + S3` ou ambiente isolado definido na Seção 2).
  2. Adaptar `notebooks/06_treinamento_modelo.ipynb` para executar sob exatamente o mesmo split estratificado (`72%` Fit / `8%` ES / `20%` Holdout, `NU_ANO` bloqueado de `X`) os **4 cenários experimentais**:
     * Cenário 1: Baseline `6` features (`2020–2023`);
     * Cenário 2: Troca `Q002 -> TP_ENSINO_COD` (`6` features);
     * Cenário 3: Opção A — `7` features (`6` + `TP_ENSINO_COD`);
     * Cenário 4: Opção B — `9` features (`Opção A` + `TP_ESCOLA` + `TP_COR_RACA`).
  3. Garantir tratamento categórico nominal correto (`enable_categorical=True` ou OHE) para `TP_ENSINO_COD` (e `TP_ESCOLA`/`TP_COR_RACA`).
  4. Executar Validação *Out-of-Time* (`2020–2022 -> 2023`), auditoria por edição (`2020` e `2021` pandêmicos, `2022`, `2023`) e **Auditoria TreeSHAP de Equidade** (impacto marginal em pontos TRI por subgrupo de ensino, rede e raça).
  5. Com aval do Saulo sobre o modelo vencedor (Opção A vs. Opção B), exportar `models/enem.pkl`, `models/enem_xgboost.ubj`, `models/enem_model_card.json` (com SHA-256 e métricas dos cenários), CSV de auditoria anual e figuras em `media/`.
* **Critério de validação:** Run campeão auditado no MLflow; `enem_model_card.json` sincronizado; erro de aditividade SHAP verificado; tabela comparativa completa dos 4 cenários gerada.
* **Commits intermediários esperados (por operação):**
  1. Após subir/validar infraestrutura MLflow remota (`Dockerfile.mlflow` / compose): `chore(mlflow): configuracao do tracking server postgresql e s3`
  2. Após concluir benchmark dos 4 cenários + OOT + TreeSHAP + exportar `models/`: `feat(nb06): benchmark 4 cenarios, OOT 2023, TreeSHAP de equidade e model card`

### Etapa 5 — API FastAPI, Observabilidade e Testes Automatizados (`src/api/`, `monitoring/`, `tests/`)
* **Ações:**
  1. Atualizar `src/api/schemas.py` (`CandidatoInput` com `extra="forbid"` e validação estrita de `TP_ENSINO_COD in {-9, 0, 1, 2}` e demais campos conforme cenário vencedor).
  2. Atualizar `src/api/model_loader.py` garantindo tipagem/codificação idêntica à do Notebook 06 (paridade matemática bit-a-bit).
  3. Atualizar `src/api/metrics.py` e `monitoring/` (Prometheus + dashboard Grafana) com as novas dimensões sem explosão de cardinalidade.
  4. Atualizar `tests/test_api_contract.py` e `tests/test_model_inference.py` validando `SHA-256`, bloqueio `HTTP 422` (`NU_ANO`, `NU_INSCRICAO`, códigos inválidos de `TP_ENSINO_COD`), paridade com `joblib.load`, direcionalidade sociológica e SLA de latência.
* **Critério de validação:** `ruff check src tests` limpo, `mypy src/api tests` sem erros e `pytest` com `100% PASSED`.
* **Commits intermediários esperados (por operação):**
  1. Após implementar e validar `src/api/` (`schemas.py`, `model_loader.py`, `main.py`, `metrics.py`): `feat(api): servico FastAPI com contrato nominal e metricas Prometheus`
  2. Após configurar `monitoring/` e passar `pytest`, `ruff` e `mypy`: `test(api): suite de contrato, paridade XGBoost e stack Prometheus/Grafana`

### Etapa 6 — Containerização Multi-Stage, Terraform FinOps & CI/CD AWS
* **Ações:**
  1. Atualizar `Dockerfile`, `requirements-api.txt` e `docker-compose.yml` mantendo usuário não-root `appuser`, imagem enxuta e profiles `monitoring`/`mlops`.
  2. Adaptar `infra/` (`main.tf`, `variables.tf`, `outputs.tf`) para o novo projeto `predicao-enem-regressao` (S3 privado/AES256, ECR com scan on push, OIDC restrito a `Prof-Saulo-Santos/predicao-enem-regressao:ref:refs/heads/main`, ECS Express Mode FinOps sob `create_ecs`).
  3. Configurar `.github/workflows/deploy.yml` com os 3 jobs (`quality-gate-ci` -> `docker-smoke-test` -> `deploy-aws`) e hash `SHA-256` atualizado.
* **Critério de validação:** Build Docker local e smoke test HTTP (`200` em `/health` e `/predict`, `422` com `NU_ANO`) aprovados; `terraform validate` limpo.
* **Commits intermediários esperados (por operação):**
  1. Após validar build e smoke test local do `Dockerfile` / `docker-compose.yml`: `build(docker): container multi-stage non-root e compose de servico`
  2. Após validar `infra/` (`terraform fmt` e `terraform validate`): `infra(terraform): provisionamento isolado S3, ECR, OIDC e ECS Express FinOps`
  3. Após criar/validar `.github/workflows/deploy.yml`: `ci(actions): pipeline quality gate sha256, smoke test e deploy aws`

### Etapa 7 — Documentação Final e Síntese Científica (Artigo / Resposta à Banca)
* **Ações:**
  1. Atualizar `README.md`, `AGENT.md` e `visao_geral_projeto.md` do novo repositório com todas as métricas reais obtidas.
  2. Redigir nota técnica comparativa respondendo às duas questões da banca (impacto de `TP_ENSINO_COD` em políticas públicas e veredito empírico sobre manter vs. substituir `Q002`, além do ganho com `TP_ESCOLA` e `TP_COR_RACA`).
* **Critério de validação:** Links internos verificados e total aderência aos números do `enem_model_card.json`.
* **Commit intermediário esperado:** `docs: documentacao final e sintese cientifica de equidade para publicacao`

---

## 5. Tracker de Progresso do Novo Projeto (`predicao-enem-regressao`)

| Etapa | Escopo Resumido | Status | Commit Hash |
| :---: | :--- | :---: | :---: |
| **0** | Estrutura base, governança/segurança, cópia `data/raw` (`45G`), `.venv` Python `3.13.9` (`226` deps validadas) e Commit 0 | ✅ Concluída | `1abfdcd` |
| **1** | Investigação estrutural (`01` validado) & EDA de equidade `2023` sem `3`/`4` (`02` restaurado; Silver `212.386 × 54`) | ✅ Concluída | `62d2384` *(NB01)*, `5eb4c5c` *(NB02)* |
| **2** | `TP_ENSINO_COD`, ablação inicial & contrato v2.0 (`03`); varredura semântica `2009–2025` & homologação `2020–2023` (`04`) | ✅ Concluída | `b7488d6` *(NB03)*, `d4bbf0c` *(NB04)* |
| **3** | Consolidação censitária Gold `2020–2023` (`8.149.570 × 11`, SHA-256) (`05`) & DVC + S3 (`tcc-enem-equidade-mlops-703671922740`) | ✅ Concluída | `378e5ff` *(NB05)*, `2e6ecf1` *(DVC)* |
| **4** | Treinamento `6` cenários do Contrato v2.0, OOT `2023`, TreeSHAP, campeão `C5` (`enem.pkl`) & Seção 9 (`06`) | ✅ Concluída | `2c40039` *(MLflow)*, `ab00562` *(NB06+C5)*, `8ca8fc6` *(Seção 9)* |
| **5** | API FastAPI (`C5`), métricas Prometheus (`13` painéis Grafana `2A`) & `35/35 PASSED` (`Pytest`/`Ruff`/`Mypy`) | ✅ Concluída | `4df040d` *(API C5)*, `953c0c2` *(Testes/Mon.)* |
| **6** | Docker multi-stage non-root (`416 MB`), CI/CD GitHub Actions, `frontend/` isolado, ECR push & validação live AWS ECS (`create_ecs=true/false`) | ✅ Concluída | `1f826c6` *(Infra)*, `ffa91f1` *(Docker)*, `a2eaa4a` *(CI/CD)*, `cca7861` *(Frontend)*, `6e81223` *(Fix Waiter)* |
| **7** | Documentação final, guia operacional, limpeza `2A` & nota científica para artigo/banca (`C5`) | ✅ Concluída | `10674f9` |
