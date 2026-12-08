# Dossiê Técnico Completo — TCC MBA (`predicao-enem-regressao`: Equidade Educacional, `TP_ENSINO_COD` e Modelo `C5`)

**Autor:** Saulo Santos  
**Repositório:** `Prof-Saulo-Santos/predicao-enem-regressao` *(evolução pós-banca do projeto `mba-tcc-enem`)*  
**Alvo Oficial:** `TARGET_M4` *(Média aritmética simples das 4 provas objetivas calibradas pela TRI: `CN`, `CH`, `LC`, `MT`)*  
**Janela Censitária Homologada:** `2020–2023` (`4` edições homogêneas, `8.149.570` candidatos elegíveis)  
**Modelo Campeão em Produção (`C5`):** `cenario_5_sensibilidade_tp_escola_8` (`8` features, `XGBRegressor` com `tree_method="hist"` e `enable_categorical=True`, `models/enem.pkl`)  
**Arquitetura MLOps:** Arquitetura Desacoplada por Planos (*Local-to-Cloud MLOps* — Workstation Containerizada + AWS ECS Express Mode FinOps + Hugging Face Spaces)

---

## 1. Visão Geral, Questões da Banca e Tese Sociológica

Este projeto paralelo pós-banca investiga como **equidade educacional, modalidade de ensino (`TP_ENSINO_COD`), rede escolar (`TP_ESCOLA`) e cor/raça (`TP_COR_RACA`)** condicionam o desempenho no ENEM (`TARGET_M4`), unindo rigor estatístico/psicométrico e uma esteira completa de MLOps em nuvem.

### 1.1 As Questões Centrais Levantadas na Banca Examinadora
1. **Desigualdade estrutural em `TP_ENSINO_COD`:** A inclusão da modalidade de ensino evidencia diferenças estruturais relevantes para políticas públicas de equidade educacional?
   * **Veredito empírico:** **Sim** — após resolver a colisão entre egressos e concluintes sem modalidade (`TP_ENSINO_COD ∈ {-9, 0, 1, 2}`), que ocultava um *gap* de **`+84,90` pontos** em Matemática (`NB03`), o `TreeSHAP` mostra efeitos marginais de **`-24,24 pts`** para concluintes sem modalidade declarada (`0`) e **`-17,11 pts`** para Educação Especial (`2`), contra **`+0,89 pts`** no Ensino Regular (`1`) no núcleo `C4`.
2. **Substituição vs. manutenção conjunta de `Q002` e `TP_ENSINO_COD`:** Dado eventual compartilhamento de variância com a renda, a escolaridade materna (`Q002`) deve ser substituída por `TP_ENSINO_COD` ou mantida em conjunto?
   * **Veredito empírico:** **Manter ambas em conjunto.** Substituir `Q002` (`C3`) derruba o Holdout de `R² = 0,36557` (`C1`) para **`0,35657`** (`OOT = 0,33809`), enquanto mantê-las juntas eleva para **`0,36994`** (`C4`) e **`0,37535`** (`C5`), com `VIF(Q002) = 1,243` no `NB03` (`VIF = 1,245` reportado na síntese técnica) e impacto `|SHAP| médio = 7,535 pts` (`10,07%`) no campeão `C5`.
3. **Ganho adicional de `TP_COR_RACA` e `TP_ESCOLA`:** Qual o benefício preditivo e de equidade ao incluir raça/cor e rede escolar na janela `2020–2023`?
   * **Veredito empírico:** **Ratificação do Campeão `C5` (`8` features).** O cenário `C5` atinge **`R² = 0,37535`**, **`RMSE = 63,0428 pts`** e **`MAE = 49,9853 pts`** no Holdout (`1.629.914` alunos), além de **`OOT 2023 R² = 0,35917`**, corrigindo a subestimação de **`-12,80 pts`** que o núcleo `C4` sofria na rede privada e preservando parcimônia superior ao `C6` (`+TP_SEXO`).

### 1.2 Fundamentação Sociológica (Pierre Bourdieu)
* O modelo comprova empiricamente o peso conjunto do **capital econômico** (`RENDA_PER_CAPITA`, `25,43%` do impacto `TreeSHAP` no `C5`) e do **capital cultural, digital e institucional** (`Q024`, `TP_LINGUA`, `Q002`, `TP_COR_RACA`, `TP_ESCOLA` e `TP_ENSINO_COD`) antes mesmo do início da prova.

---

## 2. Investigação Estrutural, EDA de Equidade e Saneamento (`Notebooks 01 e 02`)

### 2.1 Rigor Populacional (`TP_ST_CONCLUSAO ∈ {1, 2}`)
* Desde a Análise Exploratória (`NB02`, ano-base `2023`) até a consolidação e a inferência em produção, foram **expurgados integralmente**:
  * **Treineiros (`TP_ST_CONCLUSAO = 3`)**;
  * **Candidatos que não concluíram nem cursam o Ensino Médio (`TP_ST_CONCLUSAO = 4`)**.
* Foram mantidos apenas candidatos elegíveis com presença integral nas 4 provas objetivas (`TP_PRESENCA_* == 1`), notas válidas em `[0, 1000]` e questionário socioeconômico válido.
* Ao contrário da linha de base anterior, **`TP_ENSINO` foi retirada da lista de descarte** no `NB02` apesar de possuir `52,68%` de `NaN`s brutos, pois esses ausentes refletem majoritariamente egressos do Ensino Médio (padrão estrutural, e não erro aleatório).
* **Camada Silver (`data/processed/enem_2023_eda_purificado.parquet`):** **`212.386` candidatos × `54` colunas** (`26,86 MB`), com zero registros `TP_ST_CONCLUSAO ∈ {3, 4}`. Distribuição bruta de `TP_ENSINO`: `100.079` em `1.0` (Ensino Regular), `420` em `2.0` (Educação Especial) e `111.887` em `NaN`.

### 2.2 Tamanhos de Efeito (*Cohen's d* em Matemática — `2023`, `N = 212.386`)
* **Tipo de Escola (Privada vs. Pública):** `d = 1,079` (**efeito grande**, superior a 1 desvio-padrão).
* **Cor/Raça (Branca vs. Preta):** `d = 0,625` (**efeito médio**).
* **Sexo (Masculino vs. Feminino em Matemática):** `d = 0,377` (**efeito pequeno**).

---

## 3. Engenharia de Features, `TP_ENSINO_COD` e Psicometria (`Notebook 03`)

### 3.1 Validação Psicométrica e Eleição de `TARGET_M4`
* Comparando `6` alvos potenciais (`TARGET_MT`, `TARGET_LC`, `TARGET_CN`, `TARGET_CH`, `TARGET_M2` e `TARGET_M4`) sob **5-Fold CV** (`N = 50.000` em `2023`, `20` features) usando **`HistGradientBoostingRegressor`** como avaliador fixo:
  * **`TARGET_M4`** venceu em **`5/5` folds** sobre `TARGET_M2` (`+0,82 p.p.` médio) e sobre `TARGET_MT` (`+4,13 p.p.` médio), atingindo `R² médio = 0,3746` e menor erro relativo (`RMSE/σ = 0,7908`).
* **Consistência psicométrica:** As `4` provas objetivas calibradas pela **Teoria de Resposta ao Item (TRI)** apresentam **Alfa de Cronbach $= 0,865$**, 1º componente principal retendo `74,48%` da variância conjunta e correlação **`r = 0,9967`** de `TARGET_M4` com o Fator Geral `g`.
* **Exclusão *a priori* da Redação (`NU_NOTA_REDACAO`):** A Redação segue **Teoria Clássica dos Testes (TCT)** em passos discretos de `40` pontos (`0` a `1000`) com maior ruído subjetivo de correção, sendo psicometricamente incompatível com a escala contínua TRI.

### 3.2 Desambiguação Nominal de `TP_ENSINO_COD` (Opção `1A`)
* Dos `111.887` registros com `TP_ENSINO = NaN` na base Silver de `2023`, **`109.852` (`98,18%`) são egressos (`TP_ST_CONCLUSAO = 1`)** — incluindo `9.453` egressos que responderam `TP_ANO_CONCLUIU = 0` (*"não informado"*) — e **`2.035` (`1,82%`) são concluintes de 2023 sem modalidade declarada (`TP_ST_CONCLUSAO = 2`)**.
* Sem desambiguação, um `fillna(0)` simples misturaria esses dois grupos, apagando um diferencial médio de **`+84,90` pontos em Matemática** (`536,36` dos egressos vs. `451,46` dos concluintes sem modalidade).
* **Codificação nominal oficial (`TP_ENSINO_COD ∈ {-9, 0, 1, 2}`):**
  * **`-9`:** Já Concluiu — Não Aplicável / Egresso (`TP_ST_CONCLUSAO = 1`)
  * **`0`:** Concluinte — Modalidade Não Informada (`TP_ST_CONCLUSAO = 2` e `TP_ENSINO = NaN`)
  * **`1`:** Concluinte — Ensino Regular (`TP_ST_CONCLUSAO = 2` e `TP_ENSINO = 1`)
  * **`2`:** Concluinte — Educação Especial (`TP_ST_CONCLUSAO = 2` e `TP_ENSINO = 2`)

### 3.3 Auditoria da Pré-Banca e Contrato Canônico v2.0 (`NB03`)
* **Colinearidade no Núcleo Titular `2A` (`7` features, `N = 212.386`):** `VIF máximo = 1,486` (`VIF(Q002) = 1,243`, `VIF(RENDA_PER_CAPITA) = 1,413`). Variância compartilhada reduzida com renda (`r² < 13%` para `Q002` e `η² < 7%` / `V de Cramér < 0,15` para `TP_COR_RACA`).
* **Sinal incremental além de `RENDA_PER_CAPITA + Q024`:** `Q002` adiciona `+1,56 p.p.` de `R²` linear, `TP_COR_RACA` adiciona `+1,72 p.p.` e ambas juntas adicionam `+3,03 p.p.`.
* **Contrato v2.0 (`data/processed/contrato_features_modelagem.json`):** Definiu `TP_COR_RACA` no lugar de `TP_SEXO` no núcleo titular (`7` features) e preservou `TP_ESCOLA` e `TP_SEXO` como variáveis de sensibilidade para arbitragem censitária em `NB06`.

---

## 4. Varredura Semântica com Hugging Face `SBERT` e Barreira LGPD (`Notebook 04`)

### 4.1 Alinhamento Semântico com `SBERT` (`2009–2025`) e `HITL`
* O Notebook `04_varredura_semantica.ipynb` auditou as **19 variáveis brutas do Contrato v2.0** em todos os **17 dicionários oficiais do INEP (`2009–2025`)**.
* Foi utilizado o modelo **Hugging Face `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`** (`384` dimensões, *Mean Pooling* com normalização de cosseno, em CPU com `seed = 42`), combinado a regras de curadoria humana documentada (*Human-in-the-Loop — `HITL`*) e trava de injetividade `1-para-1`.
* **Mutações detectadas e registradas:** `2014` (`Q006 → Q003`, `Q005 → Q004`, `Q024 → Q010`) e `2024–2025` (`Q006 → Q007`, `Q024 → Q021`, `TP_ESCOLA → Q023`).

### 4.2 Auditoria Histórica de Safras e Homologação da Janela `2020–2023`
O arquivo [`data/processed/schema_mapping_historico.json`](../data/processed/schema_mapping_historico.json) formaliza o veredito de cada bloco temporal:
1. **`2009–2013` (Rejeitadas):** Ausência estrutural de quesitos essenciais, colisões semânticas (`2009–2010`) e incompatibilidades cadastrais (`TP_SEXO` `0/1` em `2012`, `ANO_CONCLUIU` em `2013`, `TP_ESCOLA` binário).
2. **`2014–2019` (Restritas para Equidade v2.0):** Apesar de lerem tecnicamente as 19 colunas, sofrem **deriva crítica em `TP_ENSINO` e `TP_ESCOLA`**: presença da categoria descontinuada **`3-EJA`** (`2015–2018`), anomalia/inversão em `2014`, e inversão silenciosa de códigos em `TP_ESCOLA` em `2018` (`3=Exterior` / `4=Privada`).
3. **`2024–2025` (Barreira LGPD — Inutilizáveis para Junção `X ↔ y`):** Por adequação à **LGPD**, o INEP separou os dados em tabelas distintas (`PARTICIPANTES_*` e `RESULTADOS_*`) **sem chave de junção (`NU_INSCRICAO`)** e com ordenação independente, tornando técnica e legalmente impossível unir questionário socioeconômico (`X`) e notas (`y`) de um candidato.
4. **`2020–2023` (Janela Homologada — `4` edições):** Única janela contígua com **`0%` de `3-EJA`**, `TP_ENSINO` restrito a concluintes (`{1, 2, NaN}`), `TP_COR_RACA` e `TP_ESCOLA` (`{1, 2, 3}`) estáveis e integridade física validada.

---

## 5. Consolidação Censitária Gold (`2020–2023`) e Versionamento DVC (`Notebook 05`)

### 5.1 Streaming em Chunks e Downcasting (`data/processed/enem_2020_2023_consolidado.parquet`)
* Leitura em *chunks* de `500.000` linhas das `4` edições (`2020–2023`): **`16.583.001` inscritos brutos varridos**, com expurgo de **`2.205.388` treineiros (`3`) e não concluintes (`4`)** e confirmação de **`0` códigos `3-EJA` ou `4`**.
* **Base Gold consolidada (`312,5 s` de processamento):**
  * **`8.149.570` candidatos elegíveis × `11` colunas** (`NU_ANO`, `9` features + `TARGET_M4`), zero nulos, zero duplicatas (`NU_INSCRICAO` auditado por edição e descartado da persistência final).
  * **Tamanho em disco:** **`41,49 MB`** (Parquet Snappy, frente a `6,41 GB` brutos); **consumo em RAM:** **`139,90 MB`** (`18,00 bytes/linha`).
  * **Checksum `SHA-256`:** `5664754ffbcb7de45ae9dd52e80aaedc57a0253ac51098693bb3dbf2b6c18fe3` (`contrato_consolidacao_2020_2023.json`).
  * **Estatística global de `TARGET_M4` (`2020–2023`):** média **`517,2091` pts** e desvio padrão **`79,7629` pts**.
* **Retidos por edição:** `2020`: `2.207.726` (de `5.783.109`); `2021`: `1.864.206` (de `3.389.832`); `2022`: `1.920.824` (de `3.476.105`); `2023`: `2.156.814` (de `3.933.955`).

### 5.2 Regras de Harmonização e Versionamento DVC + S3
* **Deflação de `RENDA_PER_CAPITA`:** Conversão das faixas `A..Q` (`Q006`) para múltiplos do Salário Mínimo vigente divididos por `Q005` (`0,0` a `22,5` SM).
* **Teto estacionário em `TP_ANO_CONCLUIU` (`[0, 14]`):** Impede vazamento temporal de `NU_ANO` via códigos `15..17`.
* **Escala completa `Q024` (`0..4`):** `0` = Nenhum até `4` = 4 ou mais computadores.
* **`TP_ESCOLA` estrito (`{1, 2, 3}`):** `1` = Não Respondeu (Egresso), `2` = Pública, `3` = Privada (expurgo de resíduo `4 = Exterior`).
* **DVC + Amazon S3:** `.dvc/config` aponta para `s3://tcc-enem-equidade-mlops-703671922740/dvc-store` (`us-east-1`), versionando os Parquets Silver e Gold fora do Git.

---

## 6. Modelagem em Escala Censitária, Benchmark `C1–C6`, OOT e `TreeSHAP` (`Notebook 06`)

### 6.1 Tipagem Nominal Estrita (`Opção 2A`) e Particionamento Anti-Leakage
* **`NU_ANO` e `NU_INSCRICAO` estritamente fora da matriz `X`:** `NU_ANO` é usado apenas para estratificação e auditoria.
* **Tipagem `Opção 2A`:** `TP_LINGUA`, `TP_COR_RACA`, `TP_ENSINO_COD`, `TP_ESCOLA` (e `TP_SEXO` no `C6`) tratados estritamente como **`pd.Categorical(..., ordered=False)`** (`enable_categorical=True` no `XGBRegressor`; `OneHotEncoder` para `Ridge` e `RandomForestRegressor`).
* **Split estratificado por `NU_ANO` e decis de `TARGET_M4`:**
  * `df_fit` (`72%`): **`5.867.691`** candidatos;
  * `df_val_es` (`8%`): **`651.965`** candidatos (exclusivo para *Early Stopping* e curva de aprendizado);
  * `df_test` (`20%`): **`1.629.914`** candidatos (**Holdout Cego**).

### 6.2 Batalha de Algoritmos (`5-Fold CV`, `N = 1.000.000` no Núcleo Titular `C4`) e Tuning (`3-Fold CV`)
* **Modelos efetivamente avaliados no Notebook `06` (sobre `C4`):**
  1. `DummyRegressor`: `R² = -0,00001` | `RMSE = 79,785 pts` | `MAE = 64,763 pts`
  2. `Ridge` (*Regressão Linear L2 + OHE*): `R² = 0,32024` | `RMSE = 65,781 pts` | `MAE = 52,379 pts`
  3. `RandomForestRegressor` (*Bagging + OHE*): `R² = 0,36495` | `RMSE = 63,581 pts` | `MAE = 50,523 pts`
  4. `XGBRegressor` (*Boosting `hist` + `enable_categorical=True`*): **`R² = 0,36866`** | **`RMSE = 63,395 pts`** | **`MAE = 50,297 pts`**
* *(Nota: no `NB03`, utilizou-se apenas `HistGradientBoostingRegressor` como avaliador fixo para eleição de `TARGET_M4` e ablação inicial. Algoritmos como `LightGBM`, `CatBoost` ou redes neurais **não** foram treinados/avaliados neste estudo.)*
* **Melhores hiperparâmetros (`Tuning 3-Fold CV` no MLflow):**
  * `XGBoost` (`XGB-01`, `R² = 0,36850`, `RMSE = 63,4028`): `learning_rate=0.10`, `max_depth=5`, `min_child_weight=30`, `subsample=0.80`, `colsample_bytree=0.80`, `reg_lambda=1.0` (escalado no treino censitário para `n_estimators=650` com *Early Stopping*, atingindo `best_iteration = 649` no campeão `C5`).
  * `Random Forest` (`RF-03`, `R² = 0,36508`, `RMSE = 63,5744`): `n_estimators=120`, `max_depth=14`, `min_samples_leaf=20`, `max_features=0.50`.
* **Curva de aprendizado (`C4`, `50k` $\rightarrow$ `5.867.691`):** `R²` de validação evolui monotonicamente de `0,36240` (`RMSE Treino=62,218` / `Val=63,731`) até **`0,37029`** (`RMSE Treino=63,311` / `Val=63,336`), comprovando ausência de *overfitting*.

### 6.3 Benchmark Oficial dos 6 Cenários (`Contrato v2.0`) e Campeão `C5`

| Cenário | Features | CV R² (XGB \| Ridge) | Holdout R² (`1,63M`) | Holdout RMSE (pts) | Holdout MAE (pts) | OOT 2023 R² | OOT 2023 RMSE | Latência / 10k (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`C1`: Baseline v1** *(renda, Q024, ano, língua, sexo, Q002)* | 6 | `0,36430` \| `0,30529` | `0,36557` | `63,5347` | `50,3657` | `—` | `—` | `138,594` |
| **`C2`: Base + Raça** *(troca sexo $\rightarrow$ raça)* | 6 | `0,36684` \| `0,31326` | `0,36817` | `63,4045` | `50,2894` | `—` | `—` | `144,658` |
| **`C3`: Troca `Q002 -> TP_ENSINO_COD`** *(banca)* | 6 | `0,35561` \| `0,30605` | `0,35657` | `63,9835` | `50,7852` | `0,33809` | `67,5869` | `163,178` |
| **`C4`: Núcleo Titular `2A`** *(`C2` + `TP_ENSINO_COD`)* | 7 | `0,36866` \| `0,32024` | `0,36994` | `63,3156` | `50,2083` | `0,35194` | `66,8757` | `156,167` |
| **`C5`: Campeão `+ TP_ESCOLA` (`enem.pkl`)** | **8** | **`0,37423` \| `0,32318`** | **`0,37535`** | **`63,0428`** | **`49,9853`** | **`0,35917`** | **`66,5016`** | **`190,103`** |
| **`C6`: Completo `+ TP_SEXO`** | 9 | `0,38018` \| `0,32788` | `0,38130` | `62,7422` | `49,6950` | `0,36265` | `66,3209` | `223,749` |

* **Estabilidade anual do campeão `C5` no Holdout:**
  * `2020` (`441.545`): `R² = 0,38540` | `RMSE = 62,8748` | Viés `+0,59 pts`
  * `2021` (`372.841`): `R² = 0,37593` | `RMSE = 63,5298` | Viés `+7,20 pts` *(pandemia)*
  * `2022` (`384.165`): `R² = 0,37410` | `RMSE = 58,6073` | Viés `-4,31 pts`
  * `2023` (`431.363`): `R² = 0,36111` | `RMSE = 66,5080` | Viés `-3,47 pts`
* **Validação *Out-of-Time* (`2020–2022 -> 2023` integral, `2.156.814` candidatos):** `C5` alcança **`R² = 0,35917`**, `RMSE = 66,5016 pts`, `MAE = 52,0299 pts`, `RMSE/σ = 0,80052`, viés médio `-4,631 pts`.
* **Artefato homologado (`Checkpoint 4A`):** `models/enem.pkl` (`1,86 MB`, `SHA-256 = 45cbece25905770af717583e9118e13ca04f1c5468c6bb50395f27a7405864f1`), registrado no MLflow (`PostgreSQL 16 + S3`) como `enem_equidade_tp_ensino_producao` v1 (`Run ID = a8454810dd6145e8837dc5c2f00bae62`).

### 6.4 Explicabilidade e Equidade via `TreeSHAP` (`N = 4.000`, `E[f(X)] = 517,17 pts`)
* Erro máximo de aditividade de Shapley no campeão `C5`: **`1,60e-03` pontos TRI**.
* **Ranking global no campeão `C5` (`|SHAP|` médio em pontos TRI e participação %):**
  1. `RENDA_PER_CAPITA`: `19,018 pts` (`25,43%`) | `-42,39` a `+91,22`
  2. `Q024` (Computador): `13,014 pts` (`17,40%`) | `-21,95` a `+42,62`
  3. `TP_LINGUA` (Inglês/Espanhol): `12,258 pts` (`16,39%`) | `-30,85` a `+16,00`
  4. `TP_ANO_CONCLUIU`: `9,336 pts` (`12,48%`) | `-17,68` a `+31,04`
  5. `Q002` (Escolaridade Materna): `7,535 pts` (`10,07%`) | `-35,35` a `+21,51`
  6. `TP_COR_RACA`: `6,577 pts` (`8,79%`) | `-25,76` a `+15,51`
  7. `TP_ESCOLA`: `5,079 pts` (`6,79%`) | `-13,09` a `+27,98`
  8. `TP_ENSINO_COD`: `1,982 pts` (`2,65%`) | `-30,13` a `+3,85`
* **Efeitos marginais por subgrupo:**
  * `TP_ENSINO_COD` em `C4`: `1` Regular (`+0,89 pts`), `-9` Egresso (`-0,32 pts`), **`2` Educação Especial (`-17,11 pts`)** e **`0` Concluinte `NaN` (`-24,24 pts`)**. Mesmo com `TP_ESCOLA` presente (`C6`), mantém separação nítida: Regular (`+1,53`), Especial (`-14,08`), Concluinte `NaN` (`-23,47`).
  * `TP_COR_RACA` em `C4`: `1` Branca (`+8,02 pts`), `0` Não Declarado (`+5,25`), `4` Amarela (`-1,46`), `3` Parda (`-4,68`), `2` Preta (`-9,25`), `5` Indígena (`-20,64 pts`).
  * `TP_ESCOLA` em `C6`: `3` Privada (`+14,46 pts`), `1` Não Respondeu/Egresso (`+1,41`), `2` Pública (`-6,33 pts`).

---

## 7. As 3 Auditorias Estatísticas da Seção 9 (`NB06` — Defesa do Campeão `C5`)

1. **Auditoria 1 — `TP_ESCOLA × RENDA_PER_CAPITA` (`N = 8.149.570`):**
   * Na população global, $\eta^2 = 0,12980$ (`log1p`: `0,15776`). Entre concluintes (`Pública [2]` vs. `Privada [3]`, `N = 3.661.029`), a correlação ponto-bisserial é moderada-forte ($r = 0,5103$, $r^2 = 26,04\%$; $\rho_{\text{Spearman}} = 0,4916$), com **`VIF(ESCOLA_PRIV_3) = 1,47`** (`VIF(RENDA_PER_CAPITA) = 1,71`), descartando multicolinearidade prejudicial.
   * **Dentro da mesma faixa salarial**, estudantes da rede privada obtêm de **`+32,18 pts`** (faixa `2–4 SM`) até **`+53,64 pts`** (`<= 0,25 SM`) acima da rede pública, demonstrando efeito escolar autônomo.
2. **Auditoria 2 — Segurança Preditiva para Egressos `(-9, 1)` e Regra Cruzada `1A` (`N = 500.000`):**
   * Na matriz linear global com *dummies*, `ENSINO_-9` e `ESCOLA_PUB_2`/`PRIV_3` produzem `VIF = inf` por redundância exata na definição de egresso — mas **árvores `XGBoost` (`enable_categorical=True`) não quebram com redundância entre categorias**.
   * Nos **`275.373` egressos válidos (`-9, 1`)**, `C5` mantém calibração idêntica à do `C4` (`Média Prevista = 521,20` vs. `521,19`, `Viés = -0,29 pts`, `RMSE = 64,154`).
   * Nos **`46.803` concluintes da rede privada**, `C4` subestimava o grupo em **`-12,80 pts`** e superestimava a rede pública (`177.824`) em `+3,37 pts`; **`C5` reduz ambos os vieses para `+0,59 pts` (Privada) e `-0,10 pts` (Pública)**.
   * Para evitar combinações semanticamente impossíveis em produção (`(-9, 3)` ou `(1, 1)`), a API aplica a trava cruzada **`1A`** (`HTTP 422`).
3. **Auditoria 3 — Independência Estrutural entre `TP_COR_RACA` e `RENDA_PER_CAPITA` (`N = 8.149.570`):**
   * `TP_COR_RACA` explica apenas **$\eta^2 = 0,06464$ (`6,46%`)** da variância de `RENDA_PER_CAPITA` ($R^2$ isolado das *dummies* raciais $= 0,06575$; ponto-bisserial `Branca [1]` vs. `Preta/Parda [2,3]` $r = 0,2580$).
   * Os `VIF` raciais são baixos no `C4` (`VIF <= 1,306`) e entre concluintes do `C5` (`RACA_3 VIF = 1,271`, `RACA_2 VIF = 1,164`, `RACA_5 VIF = 1,012`).
   * **Mesmo dentro da mesma faixa salarial**, persistem disparidades de **`+20,92` a `+36,28 pts`** (`Branca − Preta`) e **`+17,97` a `+20,82 pts`** (`Branca − Parda`), fundamentando a inclusão conjunta de renda e raça no `C5`.

---

## 8. Arquitetura MLOps, API FastAPI, Observabilidade, Terraform FinOps e Interfaces

### 8.1 Arquitetura Desacoplada por Planos (*Local-to-Cloud MLOps*)
1. **Plano Offline / Governança (Workstation Containerizada + S3):** Jupyter (`NB01–NB06`), `DVC 3.67.1` (`s3://.../dvc-store`), `PostgreSQL 16` (`:5433`) + `MLflow Server 3.17.2` (`:5001` $\rightarrow$ `s3://.../mlflow-artifacts`), tudo isolado em `docker-compose.yml` (`profile: mlops`).
2. **Plano Online / *Serving* (`AWS Cloud` via Terraform + GitHub Actions OIDC):** `Amazon ECR` (`predicao-enem-regressao-api`) e **`AWS ECS Express Mode`** (`aws_ecs_express_gateway_service`), que orquestra automaticamente **ALB (Multi-AZ HTTPS)** e **AWS Fargate** (`1024` CPU / `2048` MiB RAM, *Auto Scaling* `1..2` tasks por `AVERAGE_CPU = 70%`).
3. **Observabilidade Local & Cliente Web Isolado:** `Prometheus` (`:9090`) + `Grafana` (`:3000`, `13` painéis) coletando `GET /metrics` (local ou via HTTPS do ECS) e cliente **Streamlit** em `frontend/` (ambiente próprio `frontend/.venv/`).
4. **Assistente RAG/LLM Desacoplado (`hf_rag_space/`):** Interface **Gradio** no **Hugging Face Spaces** (`Prof-Saulo-Santos/agente-tcc-enem-equidade-c5`), usando embeddings `SBERT` + índice `FAISS` + busca híbrida `RRF` + `gemini-2.5-flash` sobre este dossiê, acessada por link externo no `frontend/`.

### 8.2 Serviço REST FastAPI (`src/api/`), Qualidade e Containerização
* **Endpoints (`MODEL_VERSION_TAG = "enem_equidade_tp_ensino_producao:v1"`):** `GET /health`, `GET /info`, `POST /predict`, `POST /predict/batch` (até `10.000` candidatos) e `GET /metrics`.
* **Hardening Pydantic v2 (`src/api/schemas.py`):** `ConfigDict(extra="forbid")` bloqueando atributos de *leakage* (`NU_ANO`, `NU_INSCRICAO`, notas) com **`HTTP 422`** (`extra_forbidden`) e trava cruzada **`1A`** (`TP_ENSINO_COD == -9` $\iff$ `TP_ESCOLA == 1`; `TP_ENSINO_COD ∈ {0, 1, 2}` $\iff$ `TP_ESCOLA ∈ {2, 3}` e `TP_ANO_CONCLUIU == 0`, gerando `cross_field_inconsistency`).
* **Quality Gate (`tests/` + `.github/workflows/deploy.yml`):** verificação `SHA-256` de `models/enem.pkl` e `enem_model_card.json`, `ruff check src tests`, `mypy src/api tests` e **`35/35` testes `pytest`** (incluindo paridade bit-a-bit `ModelManager` vs. `joblib.load`, direcionalidade sociológica Bourdieu/C5, SLA `< 500 ms` para `1.000` candidatos e consistência dos `13` painéis Grafana).
* **Containerização FinOps (`Dockerfile`):** build *multi-stage* `python:3.13-slim` + `uv` + `libgomp1`, usuário não-root `appuser` (`UID/GID 1000`), imagem final de **`416 MB`** (*Content Size*), excluindo `data/`, `notebooks/`, `infra/`, `frontend/` e `hf_rag_space/` via `.dockerignore`.

### 8.3 Infraestrutura Terraform FinOps (`infra/`) e Pipeline CI/CD
* **Recursos isolados em `us-east-1`:** Bucket S3 privado `tcc-enem-equidade-mlops-703671922740` (`AES256`, versionamento ativo, bloqueio público total), ECR com `scan_on_push = true` e retenção das `5` últimas imagens, **IAM OIDC** restrito a `repo:Prof-Saulo-Santos/predicao-enem-regressao:ref:refs/heads/main` (sem chaves estáticas).
* **Controle FinOps (`create_ecs = false` / `true`):** Mantém `create_ecs = false` fora de demonstrações (custo zero de compute/ALB). Ao ativar `create_ecs = true`, utiliza `wait_for_steady_state = false` para contornar erro conhecido do *waiter* AWS `ListServiceDeployments` (`> 3 meses`).
* **Pipeline GitHub Actions (`.github/workflows/deploy.yml`):** 3 *jobs* sequenciais: `quality-gate-ci` $\rightarrow$ `docker-smoke-test` (container não-root + teste E2E `/health`, `/info`, `/predict` e bloqueios `422`) $\rightarrow$ `deploy-aws` (build/push ECR via OIDC e atualização condicionada do ECS Express Mode quando os *secrets* estão configurados).
