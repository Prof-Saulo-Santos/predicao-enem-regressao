# Nota Técnica Científica — Equidade Educacional, `TP_ENSINO_COD` e Defesa Empírica do Modelo `C5`

**Projeto:** `predicao-enem-regressao` — Evolução Pós-Banca de [`mba-tcc-enem`](https://github.com/Prof-Saulo-Santos/mba-tcc-enem)  
**Autor:** Saulo Santos  
**Modelo Oficial em Produção:** `cenario_5_sensibilidade_tp_escola_8` (**`C5`**, `8` features, `XGBRegressor hist`)  
**Artefato & Rastreabilidade:** [`models/enem.pkl`](../models/enem.pkl) (`1,86 MB`, `SHA-256 = 45cbece25905770af717583e9118e13ca04f1c5468c6bb50395f27a7405864f1`) | MLflow Run ID `a8454810dd6145e8837dc5c2f00bae62`  
**Base Censitária Auditada:** `8.149.570` candidatos homologados (`2020–2023`, Parquet Gold `SHA-256 = 5664754ffbcb7de45ae9dd52e80aaedc57a0253ac51098693bb3dbf2b6c18fe3`)

---

## 1. Síntese Executiva das Respostas à Banca Examinadora

Este documento consolida as evidências empíricas obtidas nos Notebooks `01` a `06` para responder formalmente às questões levantadas pela banca examinadora do TCC e às três auditorias estatísticas realizadas antes da promoção do modelo **`C5`** à produção.

| Questão Científica / Auditoria | Veredito Empírico Homologado | Evidência Central (`2020–2023`) |
| :--- | :--- | :--- |
| **1. `TP_ENSINO_COD` revela desigualdades estruturais relevantes?** | **Sim (com desambiguação nominal `{-9, 0, 1, 2}`)** | Sem resolver egressos com `TP_ANO_CONCLUIU=0`, misturam-se grupos com gap de **`+84,90 pts`** em Matemática (`NB03`). No `TreeSHAP` (`N=4.000`), concluintes `NaN` (`0`) e Educação Especial (`2`) registram efeitos marginais de **`-24,24 pts`** e **`-17,11 pts`** (`C4`), vs. `+0,89 pts` no Ensino Regular (`1`). |
| **2. Substituir `Q002` por `TP_ENSINO_COD` ou manter ambas?** | **Manter ambas em conjunto** | Substituir `Q002` (`C3`) derruba o Holdout de `R² = 0,36557` (`C1`) para **`0,35657`** (`OOT = 0,33809`). Mantê-las juntas eleva para **`0,36994`** (`C4`) e **`0,37535`** (`C5`), com `VIF(Q002) = 1,245` e impacto `SHAP médio = 7,535 pts` (`10,07%`) no campeão `C5`. |
| **3. Qual o ganho de `TP_COR_RACA` e `TP_ESCOLA`?** | **Ratificação do Campeão `C5` (`8` features)** | `C5` alcança **`R² = 0,37535`** (`RMSE = 63,0428`, `MAE = 49,9853`) no Holdout (`1.629.914`) e **`OOT 2023 = 0,35917`**, eliminando subestimação de `-12,80 pts` que o `C4` sofria na rede privada enquanto preserva parcimônia superior ao `C6` (`+TP_SEXO`). |
| **4. `TP_ESCOLA` e `TP_COR_RACA` duplicam `RENDA_PER_CAPITA`?** | **Não em árvores / Baixa redundância linear** | Entre concluintes (`3.661.029`), `VIF(ESCOLA_PRIV_3) = 1,47` com gap de `+32,18` a `+53,64 pts` **dentro da mesma faixa de renda**. Já `TP_COR_RACA` explica apenas **$\eta^2 = 6,46\%$** da renda (`VIF <= 1,71`), persistindo gap de `+17,97` a `+36,28 pts` na mesma faixa salarial. |

---

## 2. Rigor Metodológico, Janela `2020–2023` e Saneamento da População-Alvo

1. **Auditoria de `2009–2025` e Barreira LGPD:** Os Notebooks `01` e `04` auditaram todo o acervo de safras (`2009–2025`), refutando `2009–2013` (ausência estrutural de quesitos), `2014–2019` (ruptura de protocolo na coleta de `TP_ENSINO` e presença de `3-EJA`) e **`2024–2025` (barreira LGPD com separação sem chave de junção entre participantes e notas)** — ver [`schema_mapping_historico.json`](../data/processed/schema_mapping_historico.json).
2. **Janela Homologada (`2020–2023`):** Conforme [`contrato_consolidacao_2020_2023.json`](../data/processed/contrato_consolidacao_2020_2023.json), foram consolidados **`8.149.570` candidatos elegíveis** com zero duplicatas, zero códigos `3-EJA` e zero registros fora do filtro `TP_ST_CONCLUSAO ∈ {1, 2}`:
   * `2020`: `2.207.726` registros (de `5.783.109` inscritos brutos)
   * `2021`: `1.864.206` registros (de `3.389.832` inscritos brutos)
   * `2022`: `1.920.824` registros (de `3.476.105` inscritos brutos)
   * `2023`: `2.156.814` registros (de `3.933.955` inscritos brutos)
3. **Construto Psicométrico `TARGET_M4`:** Média simples das quatro notas objetivas calibradas pela TRI (`CN`, `CH`, `LC`, `MT`), apresentando correlação $r = 0,9967$ com o Fator Geral $g$ e Alfa de Cronbach $= 0,865$ (`NB03`), com média global $517,21$ pts e desvio padrão $79,76$ pts na janela `2020–2023`.
4. **Resolução da Colisão em `TP_ENSINO` (`TP_ENSINO_COD`):** No ENEM, tanto egressos (`TP_ST_CONCLUSAO = 1`) quanto concluintes que omitiram a modalidade (`TP_ST_CONCLUSAO = 2`) vêm com `TP_ENSINO = NaN`. Em 2023 (`NB03`), `9.453` egressos marcaram `TP_ANO_CONCLUIU = 0`, colidindo diretamente com `2.035` concluintes sem modalidade informada e ocultando um diferencial de `+84,90 pts` em Matemática. A derivação nominal **`TP_ENSINO_COD ∈ {-9, 0, 1, 2}`** (`category` não ordenada) resolve integralmente a colisão.

---

## 3. Benchmark dos 6 Cenários Experimentais (Contrato v2.0)

Todos os cenários foram treinados e avaliados sob exatamente a mesma partição estratificada por `NU_ANO` e decis de `TARGET_M4` (`72%` Fit = `5.867.691`, `8%` Early Stopping = `651.965`, `20%` Holdout Cego = **`1.629.914`**), além de **5-Fold CV (`N = 1.000.000`)** comparando `XGBRegressor` vs. `Ridge` e **Validação Out-of-Time (`2020–2022` $\rightarrow$ `2023` integral)**.

| Cenário | Features | CV R² (XGB \| Ridge) | Holdout R² (`1,63M`) | Holdout RMSE (pts) | Holdout MAE (pts) | OOT 2023 R² | OOT 2023 RMSE (pts) | Latência / 10k (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`C1`: Baseline v1** *(renda, Q024, ano, língua, sexo, Q002)* | 6 | `0,36430` \| `0,30529` | `0,36557` | `63,5347` | `50,3657` | `—` | `—` | `138,594` |
| **`C2`: Base + Raça** *(troca sexo $\rightarrow$ raça)* | 6 | `0,36684` \| `0,31326` | `0,36817` | `63,4045` | `50,2894` | `—` | `—` | `144,658` |
| **`C3`: Troca `Q002 -> TP_ENSINO_COD`** *(banca)* | 6 | `0,35561` \| `0,30605` | `0,35657` | `63,9835` | `50,7852` | `0,33809` | `67,5869` | `163,178` |
| **`C4`: Núcleo Titular `2A`** *(`C2` + `TP_ENSINO_COD`)* | 7 | `0,36866` \| `0,32024` | `0,36994` | `63,3156` | `50,2083` | `0,35194` | `66,8757` | `156,167` |
| **`C5`: Campeão `+ TP_ESCOLA` (`enem.pkl`)** | **8** | **`0,37423` \| `0,32318`** | **`0,37535`** | **`63,0428`** | **`49,9853`** | **`0,35917`** | **`66,5016`** | **`190,103`** |
| **`C6`: Completo `+ TP_SEXO`** | 9 | `0,38018` \| `0,32788` | `0,38130` | `62,7422` | `49,6950` | `0,36265` | `66,3209` | `223,749` |

*Fonte oficial: [`models/comparativo_cenarios_nb06.csv`](../models/comparativo_cenarios_nb06.csv) e [`models/enem_model_card.json`](../models/enem_model_card.json).*

### Curva de Aprendizado e Estabilidade Temporal (`2020–2023`)
* **Escalabilidade (`C4`, `50k` $\rightarrow$ `5,87M`):** `R²` de validação evolui monotonicamente de `0,36240` (`50k`) até `0,37029` (`5.867.691`), com convergência RMSE entre treino (`63,311`) e validação (`63,336`) demonstrando ausência de *overfitting* (`media/nb06_figuras/02_curva_aprendizado_escalavel.png`).
* **Estabilidade do Campeão `C5` por Edição no Holdout ([`auditoria_holdout_por_ano_2020_2023.csv`](../models/auditoria_holdout_por_ano_2020_2023.csv)):**
  * `2020` (`441.545`): `R² = 0,38540` | `RMSE = 62,8748` | Viés = `+0,59 pts`
  * `2021` (`372.841`): `R² = 0,37593` | `RMSE = 63,5298` | Viés = `+7,20 pts` *(pandemia)*
  * `2022` (`384.165`): `R² = 0,37410` | `RMSE = 58,6073` | Viés = `-4,31 pts`
  * `2023` (`431.363`): `R² = 0,36111` | `RMSE = 66,5080` | Viés = `-3,47 pts`

![Comparativo dos 6 Cenários no Holdout](../media/nb06_figuras/03a_comparativo_6_cenarios_holdout.png)

---

## 4. Explicabilidade e Equidade via `TreeSHAP` (`N = 4.000`, `E[f(X)] = 517,17 pts`)

O cálculo exato `TreeExplainer` validou erro máximo de aditividade de `1,60e-03 pts` no campeão **`C5`**, decompondo cada previsão na escala real da TRI:

| Posição | Feature (`C5`) | `|SHAP|` Médio (pts TRI) | Participação (%) | Mínimo (pts) | Máximo (pts) |
| :---: | :--- | :---: | :---: | :---: | :---: |
| 1 | `RENDA_PER_CAPITA` | `19,018` | `25,43%` | `-42,39` | `+91,22` |
| 2 | `Q024` *(Computador)* | `13,014` | `17,40%` | `-21,95` | `+42,62` |
| 3 | `TP_LINGUA` *(Inglês/Espanhol)* | `12,258` | `16,39%` | `-30,85` | `+16,00` |
| 4 | `TP_ANO_CONCLUIU` | `9,336` | `12,48%` | `-17,68` | `+31,04` |
| 5 | `Q002` *(Escolaridade Materna)* | `7,535` | `10,07%` | `-35,35` | `+21,51` |
| 6 | `TP_COR_RACA` | `6,577` | `8,79%` | `-25,76` | `+15,51` |
| 7 | `TP_ESCOLA` | `5,079` | `6,79%` | `-13,09` | `+27,98` |
| 8 | `TP_ENSINO_COD` | `1,982` | `2,65%` | `-30,13` | `+3,85` |

### Efeitos Marginais por Subgrupo (`C4` Titular e `C6` com `TP_ESCOLA`)
* **Por `TP_ENSINO_COD` (em `C4`):** `1: Ensino Regular` (`+0,89 pts`), `-9: Já Concluiu / Egresso` (`-0,32 pts`), **`2: Educação Especial` (`-17,11 pts`)** e **`0: Concluinte NaN` (`-24,24 pts`)**. Mesmo na presença de `TP_ESCOLA` (`C6`), `TP_ENSINO_COD` preserva separação nítida entre `Regular` (`+1,53`), `Educação Especial` (`-14,08`) e `Concluinte NaN` (`-23,47`).
* **Por `TP_COR_RACA` (em `C4`):** `1: Branca` (`+8,02 pts`), `0: Não Declarado` (`+5,25`), `4: Amarela` (`-1,46`), `3: Parda` (`-4,68`), `2: Preta` (`-9,25`) e `5: Indígena` (`-20,64 pts`).
* **Por `TP_ESCOLA` (em `C6`):** `3: Privada` (`+14,46 pts`), `1: Não Respondeu / Egresso` (`+1,41`) e `2: Pública` (`-6,33 pts`).

![Equidade SHAP por Subgrupo](../media/nb06_figuras/05a_shap_equidade_grupos_tri.png)

---

## 5. Auditorias Estatísticas da Seção 9 em Defesa do Campeão `C5`

### 5.1 Auditoria 1 — `TP_ESCOLA × RENDA_PER_CAPITA` (`N = 8.149.570`)
* Na população global, $\eta^2 = 0,12980$ (`log1p`: `0,15776`); entre concluintes (`Pública [2]` vs. `Privada [3]`, `N = 3.661.029`), a correlação ponto-bisserial é moderada-forte ($r = 0,5103$, $r^2 = 0,2604$; $\rho_{\text{Spearman}} = 0,4916$).
* Entretanto, **dentro do mesmo estrato salarial**, estudantes da rede privada obtêm médias sistematicamente superiores às da rede pública (de **`+32,18 pts`** na faixa `2–4 SM` até **`+53,64 pts`** em `<= 0,25 SM`), e o `VIF(ESCOLA_PRIV_3) = 1,47` entre concluintes descarta colinearidade linear prejudicial ao estimador de árvores (`07_auditoria_tp_escola_por_faixa_renda.png`).

![Auditoria TP_ESCOLA por Faixa de Renda](../media/nb06_figuras/07_auditoria_tp_escola_por_faixa_renda.png)

### 5.2 Auditoria 2 — Segurança Preditiva para Egressos `(-9, 1)` e Validação Cruzada `1A`
* Na matriz global linear com *dummies*, `ENSINO_-9` e `ESCOLA_PUB_2`/`PRIV_3` produzem `VIF = inf` por redundância exata na definição de egresso. No **XGBoost (`enable_categorical=True`)**, árvores não quebram com redundância entre *dummies*.
* Em amostra real (`N = 500.000`, `Seção 9.2`), nos **`275.373` egressos válidos (`TP_ENSINO_COD = -9, TP_ESCOLA = 1`)**, `C5 (models/enem.pkl)` mantém calibração idêntica à do `C4` (`Média Prevista = 521,20` vs. `521,19`, `Viés = -0,29 pts`, `RMSE = 64,154`).
* Em contrapartida, nos **`46.803` concluintes da rede privada**, `C4` subestimava o grupo em **`-12,80 pts`** (`R²_sub = 0,13754`) e superestimava a rede pública (`177.824`) em `+3,37 pts`. O campeão **`C5`** reduz o viés para **`+0,59 pts` (Privada)** e **`-0,10 pts` (Pública)**.
* Para impedir inferências sem sentido semântico em produção (`(-9, 3)` ou `(1, 1)`), a API FastAPI implementa a trava cruzada **`1A`** em [`CandidatoInput`](../src/api/schemas.py) (`HTTP 422`, contabilizado separadamente como `cross_field_inconsistency` no Prometheus).

### 5.3 Auditoria 3 — Independência Estrutural entre `TP_COR_RACA` e `RENDA_PER_CAPITA`
* Sobre os **`8.149.570`** registros (`2020–2023`), `TP_COR_RACA` explica apenas **$\eta^2 = 0,06464$ (`6,46%`)** da variância de `RENDA_PER_CAPITA` ($R^2$ isolado das *dummies* raciais sobre renda $= 0,06575$; ponto-bisserial `Branca [1] vs. Preta/Parda [2,3]` $r = 0,2580$).
* Os `VIF` raciais permanecem baixos tanto no núcleo `C4` (`VIF <= 1,306`) quanto entre concluintes do `C5` (`RACA_3 VIF = 1,271`, `RACA_2 VIF = 1,164`, `RACA_5 VIF = 1,012`).
* **Mesmo dentro da mesma faixa de renda**, persiste diferencial médio de **`+20,92` a `+36,28 pts`** (`Branca − Preta`) e **`+17,97` a `+20,82 pts`** (`Branca − Parda`), fundamentando a inclusão conjunta de renda e raça para análise de políticas públicas (`08_auditoria_cor_raca_por_faixa_renda.png`).

![Auditoria Cor/Raça por Faixa de Renda](../media/nb06_figuras/08_auditoria_cor_raca_por_faixa_renda.png)
