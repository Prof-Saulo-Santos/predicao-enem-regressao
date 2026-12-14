# Memorial de Correção de Falhas — Arquitetura AWS & MLOps (`ENEM Equidade C5`)

Este memorial registra cronologicamente todas as correções planejadas em [analise_falhas_aws_e_plano_correcao.pdf](analise_falhas_aws_e_plano_correcao.pdf), organizadas por **data de execução**, **fase do plano de desenvolvimento** e **nome da correção**, preservando comparativo de código (antes/depois) e justificativa técnica para rastreabilidade na banca do TCC.

---

## Painel de Acompanhamento das 12 Correções

| ID | Fase | Correção | Status | Data de Execução |
| :---: | :--- | :--- | :---: | :---: |
| **F01** | Fase 1 | Endpoint `/health` retorna HTTP `503` quando modelo está indisponível | ✅ Concluída | `14/12/2026` |
| **F02** | Fase 1 | Validação criptográfica `SHA-256` em *runtime* e carregamento seguro | ✅ Concluída | `14/12/2026` |
| **F03** | Fases 1 e 4 | Isolamento de `prometheus.yml` local e observabilidade multi-task | ✅ Concluída | `14/12/2026` |
| **F12** | Fase 1 | Atualização do diagrama `final.jpg` e proteção contra cold start RAG | ✅ Concluída | `14/12/2026` |
| **F05** | Fase 2 | Verificação pós-deploy HTTPS/SHA-256 no CI/CD (`deploy.yml`) | ✅ Concluída | `14/12/2026` |
| **F06** | Fase 2 | Backend remoto S3 para `tfstate` e separação de stacks (`prevent_destroy`) | ✅ Concluída | `14/12/2026` |
| **F09** | Fase 2 | ECR `IMMUTABLE`, retenção de 15 imagens e remoção de drift `:latest` | ✅ Concluída | `14/12/2026` |
| **F11** | Fase 2 | Menor privilégio IAM (ARNs específicos) na role OIDC do GitHub Actions | ✅ Concluída | `14/12/2026` |
| **F04** | Fase 3 | Hardening de borda (WAF, auth, `/metrics` privado, Service Connect, CORS/XSRF) | ✅ Concluída | `14/12/2026` |
| **F07** | Fase 3 | Parametrização `min_task_count` para redundância real Multi-AZ | ✅ Concluída | `14/12/2026` |
| **F08** | Fase 3 | Calibração de RAM e *Auto Scaling* complementar para lotes de 10.000 linhas | ✅ Concluída | `14/12/2026` |
| **F10** | Fase 4 | Backup automatizado `pg_dump` do MLflow para S3 / módulo RDS | ✅ Concluída | `14/12/2026` |

---

## Data de Execução: 14/12/2026

### Fase 1 — Correções Imediatas de Código, Testes e Alinhamento Documental

#### Correção F01 — Endpoint `/health` retorna HTTP `503` quando o modelo falha ao carregar

* **Arquivos alterados:** [`src/api/main.py`](../src/api/main.py), [`tests/test_api_contract.py`](../tests/test_api_contract.py)

##### O que tínhamos antes da alteração
No ciclo de inicialização (`lifespan`) da API FastAPI, falhas no carregamento de `models/enem.pkl` eram capturadas para manter o processo de pé com `manager.is_loaded() == False`. Embora `/predict`, `/predict/batch` e `/info` já respondessem corretamente com `HTTP 503 Service Unavailable`, a função `health_check()` retornava o objeto `HealthResponse` com `status="degraded"` e `model_loaded=False` mantendo o código HTTP padrão **`200 OK`**.

Como o Application Load Balancer (ALB) do AWS ECS Express Mode avalia `health_check_path = "/health"` exclusivamente pelo código de status HTTP (`200–399` = saudável), uma task Fargate sem o modelo carregado continuaria sendo considerada saudável pelo balanceador e receberia tráfego de usuários finais que falharia com erro `503`. O teste contratual `test_indisponibilidade_modelo_retorna_degraded_e_503` também validava `status_code == 200` para `/health`.

##### Trecho de código do arquivo original

`src/api/main.py` (linhas 125–140 antes da alteração):
```python
@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["Monitoramento"],
    summary="Verificação de integridade e prontidão do serviço",
)
def health_check() -> HealthResponse:
    """Verifica se o serviço está ativo e se o modelo serializado está carregado."""
    manager = ModelManager.get_instance()
    is_ready = manager.is_loaded()
    return HealthResponse(
        status="healthy" if is_ready else "degraded",
        model_loaded=is_ready,
        model_version=MODEL_VERSION_TAG,
        artifact_sha256=manager.sha256,
    )
```

`tests/test_api_contract.py` (linhas 243–246 antes da alteração):
```python
    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "degraded"
    assert health_resp.json()["model_loaded"] is False
```

##### Trecho de código alterado

`src/api/main.py` (linhas 125–148 após a alteração):
```python
@app.get(
    "/health",
    response_model=HealthResponse,
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": HealthResponse,
            "description": "Serviço degradado: modelo preditivo não está carregado em memória.",
        }
    },
    tags=["Monitoramento"],
    summary="Verificação de integridade e prontidão do serviço",
)
def health_check(response: Response) -> HealthResponse:
    """Verifica se o serviço está ativo e se o modelo serializado está carregado."""
    manager = ModelManager.get_instance()
    is_ready = manager.is_loaded()
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="healthy" if is_ready else "degraded",
        model_loaded=is_ready,
        model_version=MODEL_VERSION_TAG,
        artifact_sha256=manager.sha256,
    )
```

`tests/test_api_contract.py` (linhas 243–246 após a alteração):
```python
    health_resp = client.get("/health")
    assert health_resp.status_code == 503
    assert health_resp.json()["status"] == "degraded"
    assert health_resp.json()["model_loaded"] is False
```

##### Como ficou após a alteração
Quando o modelo está carregado (`is_ready = True`), `/health` continua respondendo **`HTTP 200 OK`** com `status="healthy"`, mantendo 100% de compatibilidade com os smoke tests do CI, Docker `HEALTHCHECK` e cliente Streamlit. Quando o modelo não está carregado (`is_ready = False`), a rota passa a definir `response.status_code = 503` (**`HTTP 503 Service Unavailable`**) preservando o corpo estruturado `HealthResponse` (`status="degraded"`, `model_loaded=false`, `model_version` e `artifact_sha256`) e documentando a resposta `503` no esquema OpenAPI (`/docs`).

Com isso, o ALB do ECS Express Mode e o `HEALTHCHECK` do Docker identificam imediatamente a task como não pronta, retiram o container do balanceamento de carga, registram `status_code="503"` no middleware Prometheus e permitem que o ECS substitua automaticamente a instância com falha, sem impedir a inspeção diagnóstica do payload JSON via `curl` ou frontend.

##### Validação Executada
* `.venv/bin/ruff check src tests` — aprovado (`All checks passed!`).
* `.venv/bin/mypy src/api tests` — aprovado (`Success: no issues found in 8 source files`).
* `.venv/bin/pytest tests/test_api_contract.py -v` — `29 passed` (incluindo `test_indisponibilidade_modelo_retorna_degraded_e_503`).

---

#### Correção F02 — Validação criptográfica `SHA-256` em *runtime* e suporte seguro ao formato `.ubj`

* **Arquivos alterados:** [`src/api/model_loader.py`](../src/api/model_loader.py), [`tests/test_model_inference.py`](../tests/test_model_inference.py)

##### O que tínhamos antes da alteração
O pipeline CI/CD validava o hash `SHA-256` de `models/enem.pkl` antes de construir a imagem Docker, mas em tempo de execução o método `ModelManager.load()` em `src/api/model_loader.py` apenas calculava `self.sha256` para exibição informativa em `/health` e `/info` e chamava `joblib.load(self.model_path)` **sem comparar** o hash calculado com `enem_model_card.json` ou com uma variável de ambiente esperada. Além disso, o carregamento acontecia antes mesmo de ler o Model Card e não suportava o formato nativo sem `pickle` (`enem_xgboost.ubj`).

Em cenários de build/push manual fora do CI ou adulteração do artefato, a API carregaria e executaria `joblib.load()` (desserialização `pickle`) em um arquivo não homologado sem bloqueio.

##### Trecho de código do arquivo original

`src/api/model_loader.py` (linhas 43–104 antes da alteração):
```python
    def __init__(
        self,
        model_path: Optional[str] = None,
        model_card_path: Optional[str] = None,
    ) -> None:
        project_root = Path(__file__).resolve().parent.parent.parent

        self.model_path = Path(
            model_path or os.getenv("MODEL_PATH") or (project_root / "models" / "enem.pkl")
        )
        self.model_card_path = Path(
            model_card_path
            or os.getenv("MODEL_CARD_PATH")
            or (project_root / "models" / "enem_model_card.json")
        )

        self.model: Any = None
        self.model_card: Dict[str, Any] = {}
        self.sha256: str = ""
...
    def load(self) -> None:
        """Carrega o modelo serializado, valida o SHA-256 e lê o contrato do Model Card."""
        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Artefato do modelo não encontrado no caminho: {self.model_path}"
            )

        sha256_hash = hashlib.sha256()
        with open(self.model_path, "rb") as f:
            for byte_block in iter(lambda: f.read(65536), b""):
                sha256_hash.update(byte_block)
        self.sha256 = sha256_hash.hexdigest()

        self.model = joblib.load(self.model_path)

        if self.model_card_path.exists():
            with open(self.model_card_path, "r", encoding="utf-8") as f:
                self.model_card = json.load(f)
```

##### Trecho de código alterado

`src/api/model_loader.py` (linhas 43–160 após a alteração):
```python
    def __init__(
        self,
        model_path: Optional[str] = None,
        model_card_path: Optional[str] = None,
        expected_sha256: Optional[str] = None,
    ) -> None:
        ...
        raw_expected = (
            expected_sha256
            if expected_sha256 is not None
            else os.getenv("EXPECTED_MODEL_SHA256", "")
        )
        self.expected_sha256: str = raw_expected.strip().lower()
...
    def load(self) -> None:
        """Valida o SHA-256 antes de desserializar e carrega o modelo e o Model Card."""
        self.model = None
        self.sha256 = ""

        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Artefato do modelo não encontrado no caminho: {self.model_path}"
            )

        card_data: Dict[str, Any] = {}
        if self.model_card_path.exists():
            with open(self.model_card_path, "r", encoding="utf-8") as f:
                card_data = json.load(f)

        actual_sha256 = self._calcular_sha256(self.model_path)
        is_ubj = self.model_path.suffix.lower() == ".ubj"
        card_sha_key = "sha256_enem_ubj" if is_ubj else "sha256_enem_pkl"
        card_sha = str(card_data.get(card_sha_key, "")).strip().lower()

        if not card_sha and not self.expected_sha256:
            raise ValueError(
                f"Nenhum hash SHA-256 de referência encontrado ({card_sha_key} no Model Card "
                "ou EXPECTED_MODEL_SHA256); carregamento bloqueado por segurança."
            )

        if card_sha and actual_sha256 != card_sha:
            raise ValueError(
                f"Falha de integridade SHA-256 em {self.model_path.name}: "
                f"calculado ({actual_sha256}) != Model Card ({card_sha})."
            )

        if self.expected_sha256 and actual_sha256 != self.expected_sha256:
            raise ValueError(
                f"Falha de integridade SHA-256 em {self.model_path.name}: "
                f"calculado ({actual_sha256}) != EXPECTED_MODEL_SHA256 ({self.expected_sha256})."
            )

        if is_ubj:
            from xgboost import XGBRegressor

            booster_model = XGBRegressor()
            booster_model.load_model(self.model_path)
            loaded_model: Any = booster_model
        else:
            loaded_model = joblib.load(self.model_path)

        self.model_card = card_data
        self._aplicar_contrato_card(card_data)
        self.sha256 = actual_sha256
        self.model = loaded_model
```

`tests/test_model_inference.py` (novos testes adicionados nas linhas 72–147):
```python
def test_model_manager_bloqueia_artefato_adulterado_antes_de_joblib_load(...): ...
def test_model_manager_falha_fechado_sem_hash_de_referencia(...): ...
def test_model_manager_suporta_ubj_nativo_com_paridade_estrita(...): ...
```

##### Como ficou após a alteração
O `ModelManager.load()` agora atua em modo **fail-closed** e **pré-desserialização**:
1. Lê o `enem_model_card.json` e calcula o `SHA-256` do artefato **antes** de chamar `joblib.load()` ou `load_model()`.
2. Bloqueia com `ValueError` caso não exista referência criptográfica válida (`sha256_enem_pkl`/`sha256_enem_ubj` ou `EXPECTED_MODEL_SHA256`) ou caso haja qualquer divergência de hash, garantindo que `joblib.load()` nunca seja executado em arquivo adulterado.
3. Em conjunto com a correção **F01**, qualquer falha de integridade no startup da FastAPI mantém `is_loaded() == False` e faz `/health` responder `HTTP 503` para que o ALB rejeite o container imediatamente.
4. Suporta carregamento nativo de `models/enem_xgboost.ubj` via `XGBRegressor.load_model()` sem desserialização `pickle`, com paridade numérica exata verificada em teste.

##### Validação Executada
* `.venv/bin/ruff check src tests` — aprovado (`All checks passed!`).
* `.venv/bin/mypy src/api tests` — aprovado (`Success: no issues found in 8 source files`).
* `.venv/bin/pytest -v -k "not test_monitoring_stack_prometheus_e_grafana_13_paineis_consistentes"` — `37 passed, 1 deselected` (incluindo os 3 novos testes de integridade e paridade `.ubj`).

---

### Fases 1 e 4 — Observabilidade Local Desacoplada e Métricas Cloud Multi-Task

#### Correção F03 — Isolamento de `prometheus.yml` local e observabilidade multi-task (CloudWatch EMF + SNS + Alarmes + AMP opcional)

* **Arquivos alterados/criados:** [`monitoring/prometheus/prometheus.yml`](../monitoring/prometheus/prometheus.yml), [`monitoring/prometheus/prometheus.aws.yml`](../monitoring/prometheus/prometheus.aws.yml), [`docker-compose.yml`](../docker-compose.yml), [`.gitignore`](../.gitignore), [`docs/guia_testes_e_operacao.md`](guia_testes_e_operacao.md), [`src/api/metrics.py`](../src/api/metrics.py), [`tests/test_api_contract.py`](../tests/test_api_contract.py), [`infra/variables.tf`](../infra/variables.tf), [`infra/main.tf`](../infra/main.tf), [`infra/outputs.tf`](../infra/outputs.tf), [`infra/terraform.tfvars.example`](../infra/terraform.tfvars.example)

##### O que tínhamos antes da alteração
1. **Acoplamento local com AWS e falha recorrente no `pytest`:** Para observar a API publicada na AWS, o operador precisava editar diretamente `monitoring/prometheus/prometheus.yml` descomentando `enem-api-aws-ecs`. Quando o bloco ficava ativo, o teste `test_monitoring_stack_prometheus_e_grafana_13_paineis_consistentes` falhava (`AssertionError: assert 2 == 1`).
2. **Distorção multi-task atrás do ALB e ausência de alarmes em nuvem:** As métricas eram armazenadas exclusivamente em memória pelo `prometheus_client` e coletadas via `GET /metrics` através do ALB em *round-robin*. Com `max_task_count = 2`, cada scrape atingia apenas uma task por vez, distorcendo contadores/`rate()` e zerando em reinícios ou na ausência do PC local; além disso, o Terraform não provisionava *Container Insights*, SNS, alarmes CloudWatch nem opção de Amazon Managed Prometheus (AMP).

##### Trecho de código do arquivo original

`monitoring/prometheus/prometheus.yml` (linhas 23–31 antes da alteração):
```yaml
  # - job_name: "enem-api-aws-ecs"
  #   scheme: https
  #   metrics_path: "/metrics"
  #   static_configs:
  #     - targets: ["tc-substitua-isso.ecs.us-east-1.on.aws"]
...
```

`docker-compose.yml` (linha 37 antes da alteração):
```yaml
    volumes:
      - ./monitoring/prometheus/prometheus.yml:/etc/prometheus/prometheus.yml:ro
```

`src/api/metrics.py` (linhas 91–98 antes da alteração — sem emissão CloudWatch EMF):
```python
def record_http_request(method: str, path: str, status_code: int, duration_seconds: float) -> None:
    """Registra contagem e latência de uma requisição HTTP concluída."""
    HTTP_REQUESTS_TOTAL.labels(
        method=method,
        path=path,
        status_code=str(status_code),
    ).inc()
    HTTP_REQUEST_DURATION_SECONDS.labels(method=method, path=path).observe(duration_seconds)
```

`infra/main.tf` (linhas 277–281 antes da alteração):
```hcl
resource "aws_ecs_cluster" "api" {
  count = var.create_ecs ? 1 : 0

  name = "${var.project_name}-cluster"
}
```

##### Trecho de código alterado

`docker-compose.yml` (linha 37) + novo template `monitoring/prometheus/prometheus.aws.yml`:
```yaml
    volumes:
      - ${PROMETHEUS_CONFIG_FILE:-./monitoring/prometheus/prometheus.yml}:/etc/prometheus/prometheus.yml:ro
```

`src/api/metrics.py` (emissão opt-in no padrão AWS CloudWatch EMF):
```python
def _emit_cloudwatch_emf(
    metrics: List[Dict[str, str]],
    values: Dict[str, Any],
    extra_fields: Dict[str, Any] | None = None,
) -> None:
    """Emite linha JSON no padrão AWS CloudWatch EMF para agregação multi-task."""
    if not _emf_enabled():
        return
    ...
    print(json.dumps(payload, separators=(",", ":")), flush=True)
```

`infra/main.tf` (linhas 277–466 — Container Insights, env EMF, SNS, alarmes CloudWatch e AMP opcional):
```hcl
resource "aws_ecs_cluster" "api" {
  count = var.create_ecs ? 1 : 0
  name  = "${var.project_name}-cluster"
  setting {
    name  = "containerInsights"
    value = var.enable_cloud_observability ? "enabled" : "disabled"
  }
}

resource "aws_cloudwatch_metric_alarm" "api_5xx_errors" {
  count               = (var.enable_cloud_observability && var.create_ecs) ? 1 : 0
  alarm_name          = "${var.project_name}-api-5xx-errors"
  namespace           = var.cloudwatch_emf_namespace
  metric_name         = "Http5xxErrors"
  statistic           = "Sum"
  period              = 60
  threshold           = 3
  comparison_operator = "GreaterThanOrEqualToThreshold"
  alarm_actions       = [aws_sns_topic.observability_alerts[0].arn]
  ...
}

resource "aws_prometheus_workspace" "observability" {
  count = var.enable_managed_prometheus ? 1 : 0
  alias = "${var.project_name}-amp"
}
```

##### Como ficou após a alteração
1. **Desacoplamento local (`prometheus.yml` imutável):** `monitoring/prometheus/prometheus.yml` permanece exclusivamente com o job local (`enem-api-local`), mantendo `pytest` verde por construção. Demonstrações manuais na AWS agora usam `monitoring/prometheus/prometheus.aws.yml` copiado para `prometheus.aws.local.yml` (ignorado no `.gitignore`) via `PROMETHEUS_CONFIG_FILE` no `docker-compose.yml`.
2. **Observabilidade cloud multi-task via CloudWatch EMF (`FinOps opt-in`):** Quando `ENABLE_CLOUDWATCH_EMF=true`, cada task Fargate emite eventos JSON no padrão AWS CloudWatch EMF em `stdout` (`HttpRequestsTotal`, `HttpRequestDurationMs`, `Http5xxErrors`, `ValidationErrors422`, `PredictionsCount`, `InferenceDurationMs`, `PredictedTargetM4Mean`, `InputRendaPerCapitaMean`). O CloudWatch agrega automaticamente as métricas de todas as tasks sem precisar de *sidecar* nem depender do PC local.
3. **Alertas e AMP opcionais no Terraform:** As flags `enable_cloud_observability` e `enable_managed_prometheus` (padrão `false` para manter custo `$0,00` fora de uso produtivo) ativam *Container Insights*, tópico SNS, alarmes de CPU (`> 80%`), Memória (`> 80%`) e Erros `5xx` (`>= 3`), além de workspace AMP dedicado para cenários corporativos.

##### Validação Executada
* `terraform -chdir=infra fmt -check` e `terraform -chdir=infra validate` — `Success! The configuration is valid.`
* `.venv/bin/ruff check src tests` — aprovado (`All checks passed!`).
* `.venv/bin/mypy src/api tests` — aprovado (`Success: no issues found in 8 source files`).
* `.venv/bin/pytest -v` — **`39 passed`** (`100%`, incluindo `test_monitoring_stack_prometheus_e_grafana_13_paineis_consistentes` e `test_cloudwatch_emf_desabilitado_por_padrao_e_emite_json_quando_ativo`).

---

#### Correção F12 — Atualização documental da arquitetura (diagrama Mermaid) e proteção contra *cold start* do RAG

* **Arquivos alterados:** [`frontend/app.py`](../frontend/app.py), [`docs/memorial-correcao-falhas.md`](memorial-correcao-falhas.md) *(documentação substitutiva de referência para atualização do slide `final.jpg`)*

##### O que tínhamos antes da alteração
1. **Desalinhamento do diagrama `final.jpg` frente ao código real:** o diagrama mostrava o Streamlit apenas no computador pessoal (omitindo `aws_ecr_repository.frontend` e `aws_ecs_express_gateway_service.frontend`), rotulava o Model Card como `enem.json` em vez de `enem_model_card.json`, omitia setas do Terraform para a AWS e do PostgreSQL para o MLflow, não representava as IAM Roles do ECS (`ecs_execution` / `ecs_infrastructure`) nem o CloudWatch Logs/EMF e sugeria ligação de API entre o Hugging Face Space e o Streamlit em vez de vínculo externo via navegador.
2. **Ausência de verificação de *cold start* do Hugging Face Space:** na aba *Dossiê do TCC & Acesso ao RAG* de `frontend/app.py`, existia apenas o botão de link externo (`st.link_button`), sem recurso para despertar/verificar o Space antes da consulta nem aviso explícito de degradação graciosa em caso de hibernação no plano gratuito.

##### Trecho de código do arquivo original

`frontend/app.py` (linhas 443–471 antes da alteração):
```python
    with tab_rag:
        ...
        c_link, c_dl = st.columns(2)
        with c_link:
            st.link_button(
                "🚀 Acessar Assistente RAG/LLM no Hugging Face",
                url=HF_RAG_SPACE_URL,
                type="primary",
                help=f"Abre em nova aba o Space oficial do projeto C5: {HF_RAG_SPACE_URL}",
                width="stretch",
            )
            st.caption(f"URL configurada: `{HF_RAG_SPACE_URL}`")
        with c_dl:
            if kb_bytes is not None:
                st.download_button(...)
```

##### Trecho de código alterado

`frontend/app.py` (linhas 105–133 e 482–520 após a alteração):
```python
def _verificar_space_rag(
    space_url: str,
    timeout: float = 5.0,
) -> tuple[bool, int | None, str]:
    """Verifica disponibilidade do Hugging Face Space sem bloquear a predição."""
    url_limpa = _limpar_url(space_url)
    if not url_limpa:
        return False, None, "URL do Hugging Face Space não configurada."
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.get(url_limpa)
        if resp.status_code < 400:
            return (
                True,
                resp.status_code,
                "Space acessível. No plano gratuito pode haver alguns segundos de "
                "cold start caso estivesse hibernando.",
            )
        return (
            False,
            resp.status_code,
            f"Space retornou HTTP {resp.status_code}. A API e o simulador seguem operacionais.",
        )
    except Exception as exc:
        return (
            False,
            None,
            f"Space indisponível ou em timeout ({exc}). Baixe o Dossiê C5 (.md) ao lado.",
        )
```

```python
        c_link, c_warm, c_dl = st.columns(3)
        ...
        with c_warm:
            if st.button("⚡ Verificar / Aquecer Space RAG", key="btn_check_hf_rag", ...):
                ok_space, code_space, msg_space = _verificar_space_rag(HF_RAG_SPACE_URL)
                if ok_space:
                    st.success(f"HTTP {code_space}: {msg_space}")
                else:
                    st.warning(msg_space)
        ...
        st.info(
            "Degradação graciosa: o Hugging Face Spaces gratuito pode hibernar após inatividade "
            "(cold start). Mesmo que o agente RAG esteja indisponível, o simulador e a API C5 "
            "na AWS continuam 100% operacionais."
        )
```

##### Diagrama Arquitetural Atualizado (Mermaid)

```mermaid
flowchart LR
  subgraph HF["Hugging Face Spaces - Externo"]
    hf_rag["Agente RAG / LLM - Gradio + FAISS + Gemini 2.5 Flash"]
  end

  subgraph PC["Computador Pessoal - Local / Docker Compose"]
    pc_git["Git / Jupyter Notebooks"]
    pc_tf["Terraform CLI - infra/"]
    pc_dvc["DVC - .dvc/config"]
    pc_pg["PostgreSQL 16 (:5433)"]
    pc_mlflow["MLflow Server (:5001)"]
    pc_api["FastAPI Local (:8000)"]
    pc_prom["Prometheus (:9090) - prometheus.yml / prometheus.aws.local.yml"]
    pc_graf["Grafana (:3000) - 13 paineis"]
    pc_st["Streamlit Local (:8501 opcional)"]

    pc_pg --> pc_mlflow
    pc_prom --> pc_graf
  end

  subgraph GH["GitHub Actions - .github/workflows/deploy.yml"]
    ci_gate["1. Quality Gate: SHA-256 + Ruff + Mypy + Pytest"]
    ci_smoke["2. Smoke Test Docker: API :8000 e Frontend :8501 (UID 1000)"]
    ci_cd["3. Deploy AWS via IAM OIDC (branch main)"]

    ci_gate --> ci_smoke --> ci_cd
  end

  subgraph AWS["AWS Cloud - Regiao us-east-1"]
    subgraph S3["Amazon S3 Privado - AES256 + Versionamento"]
      s3_dvc["/dvc-store/ - Parquets versionados"]
      s3_mlf["/mlflow-artifacts/ - artefatos e modelos"]
    end

    iam_roles["IAM Roles: github-actions OIDC, ecs_execution, ecs_infrastructure"]
    ecr_api["Amazon ECR: predicao-enem-regressao-api"]
    ecr_fe["Amazon ECR: predicao-enem-regressao-frontend"]
    ecs_exp["AWS ECS Express Mode - provisiona ALB e orquestra Fargate"]

    subgraph VPC["VPC Multi-AZ - Sub-rede Publica"]
      alb["Application Load Balancer HTTPS"]
      fargate_api["Fargate API (:8000) - FastAPI + Pydantic + enem.pkl + SHA-256 runtime + enem_model_card.json + /health 503"]
      fargate_fe["Fargate Frontend (:8501) - Streamlit + API_URL + warm-up RAG"]

      alb -->|"GET /metrics, /health, POST /predict"| fargate_api
      alb -->|"HTTPS :8501"| fargate_fe
      fargate_fe -->|"API_URL HTTPS"| alb
    end

    subgraph OBS["Observabilidade Cloud - FinOps opt-in"]
      cw_logs["CloudWatch Logs e EMF (enable_cloud_observability)"]
      cw_alarms["Alarmes CPU, Memoria e Http5xxErrors"]
      sns_alerts["Amazon SNS Alerts"]
      amp_ws["Amazon Managed Prometheus AMP (enable_managed_prometheus)"]

      cw_logs --> cw_alarms --> sns_alerts
    end

    ecs_exp -->|"Provisiona ALB"| alb
    ecs_exp -->|"Orquestra tasks e Auto Scaling"| fargate_api
    ecs_exp -->|"Orquestra tasks"| fargate_fe
    ecr_api -->|"pull imagem"| fargate_api
    ecr_fe -->|"pull imagem"| fargate_fe
    fargate_api -->|"stdout EMF e logs"| cw_logs
  end

  pc_git -->|"git push main"| ci_gate
  pc_tf -->|"Provisiona S3, ECR, IAM, ECS, SNS/CW, AMP"| AWS
  pc_dvc -->|"dvc push/pull"| s3_dvc
  pc_mlflow -->|"artefatos"| s3_mlf
  pc_prom -.->|"GET /metrics via prometheus.aws.local.yml"| alb
  pc_st -.->|"POST /predict"| alb
  pc_st -.->|"st.link_button e warm-up"| hf_rag
  fargate_fe -.->|"st.link_button e warm-up"| hf_rag
  ci_cd -->|"OIDC AssumeRole"| iam_roles
  ci_cd -->|"push imagem"| ecr_api
  ci_cd -->|"push imagem"| ecr_fe
  ci_cd -->|"gatilho deploy"| ecs_exp
```

##### Como ficou após a alteração
1. **Arquitetura documentada com fidelidade 1:1:** o diagrama Mermaid neste memorial passa a retratar ambos os serviços ECS Express (`API` e `Frontend`), seus repositórios ECR isolados, `enem_model_card.json`, Terraform CLI, conexão `PostgreSQL -> MLflow`, IAM Roles, `CloudWatch Logs/EMF + SNS + AMP`, e as correções já aplicadas (`F01`, `F02`, `F03`).
2. **Resiliência a *cold start* do Hugging Face Space:** o Streamlit ganhou o botão *on-demand* `Verificar / Aquecer Space RAG` sem introduzir latência no simulador de notas nem acoplamento com a API XGBoost, reforçando a degradação graciosa e mantendo o download local do dossiê `tcc_enem_equidade_c5_completo.md`.

##### Validação Executada
* `.venv/bin/ruff check frontend/app.py src tests` — aprovado (`All checks passed!`).
* `frontend/.venv/bin/python` (importação de `frontend/app.py` e teste unitário de `_verificar_space_rag` com mock `httpx.Client`) — aprovado (`frontend _verificar_space_rag OK`).
* `.venv/bin/mypy src/api tests` — aprovado (`Success: no issues found in 8 source files`).
* `.venv/bin/pytest -v` — **`39 passed`** (`100%`).

---

### Fase 2 — Blindagem da Infraestrutura Terraform, Estado e CI/CD

#### Correção F05 — Verificação pós-deploy HTTPS/`SHA-256` e detecção de rollback no CI/CD (`deploy.yml`)

* **Arquivos alterados/criados:** [`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml), [`scripts/__init__.py`](../scripts/__init__.py), [`scripts/verify_ecs_express_deploy.py`](../scripts/verify_ecs_express_deploy.py), [`tests/test_deploy_verification.py`](../tests/test_deploy_verification.py)

##### O que tínhamos antes da alteração
Os jobs `deploy-aws` e `deploy-frontend-aws` em `.github/workflows/deploy.yml` disparavam `aws ecs update-express-gateway-service` e encerravam o workflow imediatamente com sucesso, sem aguardar a ativação da nova revisão no ECS Express Mode, sem detectar eventuais rollbacks (`ROLLBACK_IN_PROGRESS` / `ROLLBACK_FAILED`) e sem validar o endpoint HTTPS público após a virada. Adicionalmente, `deploy-aws` sobrescrevia `environment` apenas com `MODEL_PATH` e `MODEL_CARD_PATH`, apagando variáveis gerenciadas pelo Terraform (como `ENABLE_CLOUDWATCH_EMF`) a cada deploy via CI.

##### Trecho de código do arquivo original

`.github/workflows/deploy.yml` (linhas 274–282 antes da alteração):
```yaml
          if aws ecs describe-express-gateway-service --service-arn "$ECS_SERVICE_ARN" >/dev/null 2>&1; then
            PAYLOAD=$(python3 -c 'import json, os; print(json.dumps({"image": os.environ["IMAGE_URI"], "containerPort": 8000, "environment": [{"name": "MODEL_PATH", "value": "/app/models/enem.pkl"}, {"name": "MODEL_CARD_PATH", "value": "/app/models/enem_model_card.json"}]}))')
            aws ecs update-express-gateway-service \
              --service-arn "$ECS_SERVICE_ARN" \
              --primary-container "$PAYLOAD"
            echo "Serviço ECS Express Mode atualizado para $IMAGE_URI" >> "$GITHUB_STEP_SUMMARY"
          else
            echo "ECS Express Mode desligado (create_ecs=false); apenas ECR atualizado para $IMAGE_URI." >> "$GITHUB_STEP_SUMMARY"
          fi
```

##### Trecho de código alterado

`.github/workflows/deploy.yml` (chamada unificada em `deploy-aws` e `deploy-frontend-aws`):
```yaml
          python3 scripts/verify_ecs_express_deploy.py \
            --service-arn "$ECS_SERVICE_ARN" \
            --image-uri "$IMAGE_URI" \
            --mode api \
            --expected-sha256 "$EXPECTED_SHA256" \
            --summary-file "$GITHUB_STEP_SUMMARY"
```

`scripts/verify_ecs_express_deploy.py` (preservação de env, detecção de rollback e smoke check HTTPS):
```python
        deploy_status, deploy_reason = _check_latest_deployment_status(service_arn, cluster_arn)
        if deploy_status in ROLLBACK_FAILURE_STATUSES:
            raise RuntimeError(
                f"Deploy falhou ou entrou em rollback no ECS (status={deploy_status}"
                f"{f', motivo={deploy_reason}' if deploy_reason else ''})."
            )

        status_code, active_images, endpoint = extract_service_state(svc_data)
        if (
            status_code == "ACTIVE"
            and image_uri in active_images
            and endpoint
            and deploy_status in {None, "SUCCESSFUL"}
        ):
            ok_http, http_msg = verify_http_endpoint(
                base_url=endpoint,
                mode=mode,
                expected_sha256=expected_sha256,
            )
```

##### Como ficou após a alteração
1. **Preservação de ambiente:** tanto a API quanto o Frontend agora preservam as variáveis de ambiente ativas do `activeConfigurations[0].primaryContainer` antes de enviar o update ao ECS Express Mode.
2. **Polling de rollout e falha rápida em rollback:** o script `verify_ecs_express_deploy.py` acompanha o serviço após o disparo, respeitando `create_ecs=false` (retorna `0` pela trava FinOps quando o serviço está desligado) e falhando imediatamente com `RuntimeError` se o ECS entrar em estado de rollback ou parada (`ROLLBACK_*` / `STOPPED`).
3. **Validação HTTPS real pós-deploy:** após a nova imagem ficar ativa no Express Gateway, o CI consulta `https://<endpoint>/health` (exigindo `HTTP 200`, `status == "healthy"`, `model_loaded is True` e `artifact_sha256 == OFFICIAL_MODEL_SHA256`) + `/info` na API, e `https://<endpoint>/_stcore/health` (`HTTP 200`, `"ok"`) no Frontend. Em `infra/main.tf`, `wait_for_steady_state = false` foi mantido apenas para contornar o bug de waiter do provider v6.74.0.

##### Validação Executada
* `yaml.safe_load` em `.github/workflows/deploy.yml` — aprovado (`deploy.yml YAML OK`).
* `.venv/bin/ruff check src tests scripts/verify_ecs_express_deploy.py` — aprovado (`All checks passed!`).
* `.venv/bin/mypy src/api tests scripts/verify_ecs_express_deploy.py` — aprovado (`Success: no issues found in 10 source files`).
* `.venv/bin/pytest -v` — **`44 passed`** (`100%`, incluindo os `5` novos testes unitários em `tests/test_deploy_verification.py`).

---

#### Correção F06 — Proteção contra destruição acidental (`prevent_destroy`) e preparação de Backend Remoto S3 (`tfstate`)

* **Arquivos alterados/criados:** [`infra/main.tf`](../infra/main.tf), [`infra/backend.tf.example`](../infra/backend.tf.example), [`infra/backend.hcl.example`](../infra/backend.hcl.example), [`infra/bootstrap-state/`](../infra/bootstrap-state/), [`.gitignore`](../.gitignore), [`docs/guia_testes_e_operacao.md`](guia_testes_e_operacao.md)

##### O que tínhamos antes da alteração
Em `infra/main.tf`, o bucket S3 `aws_s3_bucket.mlops_storage` possuía `force_destroy = true` e os repositórios `aws_ecr_repository.api` e `aws_ecr_repository.frontend` possuíam `force_delete = true`, sem bloco `lifecycle { prevent_destroy = true }`. Um `terraform destroy` acidental apagaria permanentemente os dados DVC, artefatos MLflow e todas as imagens Docker. Além disso, não havia bootstrap dedicado nem configuração de backend remoto S3 (`use_lockfile = true`), mantendo `infra/terraform.tfstate` apenas no disco local.

##### Trecho de código do arquivo original

`infra/main.tf` (linhas 25–100 antes da alteração):
```hcl
resource "aws_s3_bucket" "mlops_storage" {
  bucket        = local.bucket_name
  force_destroy = true # Permite teardown completo via terraform destroy pós-banca
}
...
resource "aws_ecr_repository" "api" {
  name                 = var.ecr_repository_name
  image_tag_mutability = "MUTABLE"
  force_delete         = true
...
}

resource "aws_ecr_repository" "frontend" {
  name                 = var.frontend_ecr_repository_name
  image_tag_mutability = "MUTABLE"
  force_delete         = true
...
}
```

##### Trecho de código alterado

`infra/main.tf` (linhas 25–111 após a alteração):
```hcl
resource "aws_s3_bucket" "mlops_storage" {
  bucket        = local.bucket_name
  force_destroy = false # Protege dados DVC e artefatos MLflow contra exclusão acidental

  lifecycle {
    prevent_destroy = true
  }
}
...
resource "aws_ecr_repository" "api" {
  name                 = var.ecr_repository_name
  image_tag_mutability = "MUTABLE"
  force_delete         = false # Protege imagens Docker no ECR contra exclusão acidental
  ...
  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_ecr_repository" "frontend" {
  name                 = var.frontend_ecr_repository_name
  image_tag_mutability = "MUTABLE"
  force_delete         = false # Protege imagens Docker do Frontend contra exclusão acidental
  ...
  lifecycle {
    prevent_destroy = true
  }
}
```

`infra/backend.tf.example` + `infra/backend.hcl.example` + `infra/bootstrap-state/`:
```hcl
# infra/backend.tf.example
terraform {
  backend "s3" {}
}

# infra/backend.hcl.example
bucket       = "tcc-enem-equidade-tfstate-703671922740"
key          = "predicao-enem-regressao/infra/terraform.tfstate"
region       = "us-east-1"
encrypt      = true
use_lockfile = true
```

##### Como ficou após a alteração
1. **Blindagem de recursos persistentes:** `force_destroy = false`, `force_delete = false` e `lifecycle { prevent_destroy = true }` impedem que um `terraform destroy` apague acidentalmente o bucket DVC/MLflow ou os registros ECR, preservando integralmente o liga/desliga FinOps via `terraform apply -var="create_ecs=false"`.
2. **Migração segura para Backend Remoto S3 sem quebrar o state atual:** criado o módulo `infra/bootstrap-state/` (bucket S3 dedicado com versionamento, AES256, PublicAccessBlock e `prevent_destroy = true`) e os templates `backend.tf.example` / `backend.hcl.example` (com `use_lockfile = true` nativo do Terraform >= 1.10). A migração do state local para S3 fica pronta para execução segura via `terraform -chdir=infra init -migrate-state -backend-config=backend.hcl` sem invalidar o state local existente antes da ativação.

##### Validação Executada
* `terraform -chdir=infra fmt -check -recursive` e `terraform -chdir=infra validate` — `Success! The configuration is valid.`
* `terraform -chdir=infra/bootstrap-state init -plugin-dir=../.terraform/providers` e `terraform -chdir=infra/bootstrap-state validate` — `Success! The configuration is valid.`
* `.venv/bin/pytest -v` — **`44 passed`** (`100%`).

---

#### Correção F09 — ECR `IMMUTABLE`, retenção de `15` imagens e remoção de *drift* `:latest`

* **Arquivos alterados:** [`infra/main.tf`](../infra/main.tf), [`infra/variables.tf`](../infra/variables.tf), [`infra/terraform.tfvars.example`](../infra/terraform.tfvars.example), [`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml), [`docs/guia_testes_e_operacao.md`](guia_testes_e_operacao.md)

##### O que tínhamos antes da alteração
1. Ambos os repositórios no Amazon ECR (`predicao-enem-regressao-api` e `predicao-enem-regressao-frontend`) estavam com `image_tag_mutability = "MUTABLE"` e política de ciclo de vida mantendo apenas `5` imagens (`countNumber = 5`).
2. O pipeline `.github/workflows/deploy.yml` publicava tanto `:$GITHUB_SHA` quanto a tag mutável `:latest`, e o Terraform definia `image = "${aws_ecr_repository.*.repository_url}:${var.image_tag}"` sem `ignore_changes` — fazendo com que qualquer `terraform apply` posterior ao deploy do CI revertesse a imagem do ECS para `:latest`.

##### Trecho de código do arquivo original

`infra/main.tf` (linhas 64–98 e 347–353 antes da alteração):
```hcl
resource "aws_ecr_repository" "api" {
  name                 = var.ecr_repository_name
  image_tag_mutability = "MUTABLE"
...
}

resource "aws_ecr_lifecycle_policy" "api_finops" {
...
          countNumber = 5
...
}
```

`.github/workflows/deploy.yml` (linhas 256–261 antes da alteração):
```bash
          IMAGE_SHA="$ECR_REGISTRY/$ECR_REPOSITORY:$IMAGE_TAG"
          IMAGE_LATEST="$ECR_REGISTRY/$ECR_REPOSITORY:latest"
          docker build -t "$IMAGE_SHA" -t "$IMAGE_LATEST" .
          docker push "$IMAGE_SHA"
          docker push "$IMAGE_LATEST"
          echo "image_uri=$IMAGE_SHA" >> "$GITHUB_OUTPUT"
```

##### Trecho de código alterado

`infra/main.tf` (linhas 64–138, 353–360 e 392–399 após a alteração):
```hcl
resource "aws_ecr_repository" "api" {
  name                 = var.ecr_repository_name
  image_tag_mutability = "IMMUTABLE"
  ...
}

resource "aws_ecr_lifecycle_policy" "api_finops" {
  ...
          countNumber = 15
  ...
}

resource "aws_ecs_express_gateway_service" "api" {
  ...
  # Evita drift quando o CI/CD atualiza a tag SHA imutável no serviço ativo
  lifecycle {
    ignore_changes = [primary_container[0].image]
  }
}
```

`.github/workflows/deploy.yml` (push exclusivamente por tag SHA imutável em API e Frontend):
```bash
          IMAGE_SHA="$ECR_REGISTRY/$ECR_REPOSITORY:$IMAGE_TAG"
          docker build -t "$IMAGE_SHA" .
          docker push "$IMAGE_SHA"
          echo "image_uri=$IMAGE_SHA" >> "$GITHUB_OUTPUT"
```

##### Como ficou após a alteração
1. **Imutabilidade estrita de artefatos:** os dois repositórios ECR passam a impedir sobrescrita de tags (`IMMUTABLE`), garantindo rastreabilidade unívoca entre o commit Git (`$GITHUB_SHA`) e o container em execução.
2. **Histórico expandido de rollback:** a janela FinOps no ECR sobe de `5` para `15` imagens recentes.
3. **Eliminação de *drift* Terraform × CI/CD:** o CI publica exclusivamente `:$GITHUB_SHA` (sem `:latest`) e os serviços ECS Express possuem `lifecycle { ignore_changes = [primary_container[0].image] }` para que ajustes de infraestrutura via Terraform não revertam a versão implantada pelo pipeline.

##### Validação Executada
* `terraform -chdir=infra fmt -check -recursive` e `terraform -chdir=infra validate` — `Success! The configuration is valid.`
* `yaml.safe_load` em `.github/workflows/deploy.yml` — aprovado (`deploy.yml YAML OK`).
* `.venv/bin/ruff check src tests scripts/verify_ecs_express_deploy.py` e `.venv/bin/mypy src/api tests scripts/verify_ecs_express_deploy.py` — limpos.
* `.venv/bin/pytest -v` — **`44 passed`** (`100%`).

---

#### Correção F11 — Menor privilégio IAM (ARNs específicos) na Role OIDC do GitHub Actions

* **Arquivos alterados:** [`infra/main.tf`](../infra/main.tf)

##### O que tínhamos antes da alteração
Na política `github_actions_permissions` em `infra/main.tf`, o bloco `ECRPushPullRepository` concedia `ecr:CreateRepository` (permissão administrativa desnecessária ao fluxo de deploy, já que o Terraform cria os repositórios), e o bloco `ECSExpressDeployTrigger` concedia todas as ações de leitura e escrita do ECS — inclusive `ecs:UpdateExpressGatewayService` — sobre `resources = ["*"]`.

##### Trecho de código do arquivo original

`infra/main.tf` (linhas 182–214 antes da alteração):
```hcl
  statement {
    sid    = "ECRPushPullRepository"
    effect = "Allow"
    actions = [
      ...
      "ecr:CreateRepository",
      ...
    ]
    resources = [
      aws_ecr_repository.api.arn,
      aws_ecr_repository.frontend.arn
    ]
  }

  statement {
    sid    = "ECSExpressDeployTrigger"
    effect = "Allow"
    actions = [
      "ecs:DescribeClusters",
      "ecs:DescribeExpressGatewayService",
      "ecs:DescribeServiceDeployments",
      "ecs:DescribeServices",
      "ecs:ListServiceDeployments",
      "ecs:UpdateExpressGatewayService"
    ]
    resources = ["*"]
  }
```

##### Trecho de código alterado

`infra/main.tf` (linhas 8–16 e 187–244 após a alteração):
```hcl
locals {
  account_id                  = data.aws_caller_identity.current.account_id
  bucket_name                 = "${var.project_name}-${local.account_id}"
  ecs_cluster_arn             = "arn:aws:ecs:${var.aws_region}:${local.account_id}:cluster/${var.project_name}-cluster"
  ecs_api_service_arn         = "arn:aws:ecs:${var.aws_region}:${local.account_id}:service/${var.project_name}-cluster/${var.project_name}-api"
  ecs_frontend_service_arn    = "arn:aws:ecs:${var.aws_region}:${local.account_id}:service/${var.project_name}-cluster/${var.project_name}-frontend"
  ecs_api_deployment_arn      = "arn:aws:ecs:${var.aws_region}:${local.account_id}:service-deployment/${var.project_name}-cluster/${var.project_name}-api/*"
  ecs_frontend_deployment_arn = "arn:aws:ecs:${var.aws_region}:${local.account_id}:service-deployment/${var.project_name}-cluster/${var.project_name}-frontend/*"
  ...
}

  statement {
    sid       = "ECSClusterRead"
    effect    = "Allow"
    actions   = ["ecs:DescribeClusters"]
    resources = [local.ecs_cluster_arn]
  }

  statement {
    sid    = "ECSServiceDeployControl"
    effect = "Allow"
    actions = [
      "ecs:DescribeExpressGatewayService",
      "ecs:DescribeServices",
      "ecs:UpdateExpressGatewayService"
    ]
    resources = [
      local.ecs_api_service_arn,
      local.ecs_frontend_service_arn
    ]
  }

  statement {
    sid     = "ECSDeploymentRead"
    effect  = "Allow"
    actions = ["ecs:DescribeServiceDeployments"]
    resources = [
      local.ecs_api_deployment_arn,
      local.ecs_frontend_deployment_arn,
      local.ecs_api_service_arn,
      local.ecs_frontend_service_arn
    ]
  }

  statement {
    sid       = "ECSDeploymentList"
    effect    = "Allow"
    actions   = ["ecs:ListServiceDeployments"]
    resources = ["*"] # Ação List sem tipo de recurso específico na referência IAM ECS
  }
```

##### Como ficou após a alteração
1. **Remoção de criação de repositórios no CI:** `ecr:CreateRepository` foi removida da role de deploy.
2. **Escopo estrito por ARN:** todas as ações mutáveis e de leitura detalhada (`DescribeClusters`, `DescribeExpressGatewayService`, `DescribeServices`, `UpdateExpressGatewayService`, `DescribeServiceDeployments`) passaram a aceitar exclusivamente os ARNs determinísticos do cluster, serviços e deployments do projeto `predicao-enem-regressao` (preservando `create_ecs = false`). Apenas ações que a referência IAM da AWS não suporta escopar por recurso (`ecr:GetAuthorizationToken` e `ecs:ListServiceDeployments`) permanecem com `*`.

##### Validação Executada
* `terraform -chdir=infra fmt -check -recursive` e `terraform -chdir=infra validate` — `Success! The configuration is valid.`
* `.venv/bin/pytest -v` — **`44 passed`** (`100%`).

---

### Fase 3 — Segurança de Borda, Hardening de Aplicação e Rede Privada

#### Correção F04 — Hardening de borda (`API_AUTH_TOKEN`, `/metrics` e `/docs` protegidos, *rate limit*, XSRF/CORS e WAFv2 + sub-rede privada opcional)

* **Arquivos alterados:** [`src/api/main.py`](../src/api/main.py), [`tests/test_api_contract.py`](../tests/test_api_contract.py), [`frontend/Dockerfile`](../frontend/Dockerfile), [`frontend/app.py`](../frontend/app.py), [`frontend/.env.example`](../frontend/.env.example), [`infra/main.tf`](../infra/main.tf), [`infra/variables.tf`](../infra/variables.tf), [`infra/outputs.tf`](../infra/outputs.tf), [`infra/terraform.tfvars.example`](../infra/terraform.tfvars.example)

##### O que tínhamos antes da alteração
1. **Endpoints totalmente abertos na borda:** `/predict`, `/predict/batch`, `/info`, `/docs` e `/metrics` não possuíam autenticação por token, bloqueio configurável de métricas/docs nem limitação de taxa (*rate limiting*) contra abuso de lotes de 10.000 linhas.
2. **Streamlit permissivo:** `frontend/Dockerfile` executava com `--server.enableCORS=false --server.enableXsrfProtection=false`, e `frontend/app.py` não suportava envio de token de autenticação.
3. **Infraestrutura Terraform:** `aws_ecs_express_gateway_service` não aceitava sub-redes privadas/SGs parametrizados (`network_configuration`) nem havia definição de AWS WAFv2 com *rate-based rule*.

##### Trecho de código do arquivo original

`frontend/Dockerfile` (linha 49 antes da alteração):
```dockerfile
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true", "--server.enableCORS=false", "--server.enableXsrfProtection=false"]
```

`src/api/main.py` (antes da alteração): apenas o middleware `prometheus_http_middleware`, sem camada de autenticação, bloqueio `/metrics`/`/docs` nem *rate limiting*.

##### Trecho de código alterado

`src/api/main.py` (novo middleware `security_edge_middleware`, linhas 131–179):
```python
@app.middleware("http")
async def security_edge_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Aplica controles de borda: proteção /metrics e /docs, auth token e rate limit."""
    path = request.url.path

    if path == "/metrics" and _is_truthy("DISABLE_PUBLIC_METRICS", "false"):
        return JSONResponse(status_code=403, content={"detail": "..."})

    if path in _DOCS_PATHS and not _is_truthy("EXPOSE_PUBLIC_DOCS", "true"):
        return JSONResponse(status_code=404, content={"detail": "..."})

    expected_token = os.getenv("API_AUTH_TOKEN", "").strip()
    if expected_token and path in _AUTH_PROTECTED_PATHS:
        provided = _extract_provided_token(request)
        if not provided or not secrets.compare_digest(provided, expected_token):
            return JSONResponse(status_code=401, content={"detail": "..."}, headers={"WWW-Authenticate": "Bearer"})

    if limit_rpm > 0 and path in _RATE_LIMITED_PATHS:
        if not _check_rate_limit(_extract_client_ip(request), limit_rpm):
            return JSONResponse(status_code=429, content={"detail": "..."}, headers={"Retry-After": "60"})

    return await call_next(request)
```

`frontend/Dockerfile` (linha 49 após a alteração):
```dockerfile
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true", "--server.enableCORS=true", "--server.enableXsrfProtection=true"]
```

`infra/main.tf` (linhas 342–347, 562–607 — `network_configuration` opcional e AWS WAFv2 opt-in):
```hcl
  network_configuration = length(var.ecs_subnet_ids) > 0 ? [
    {
      subnets         = toset(var.ecs_subnet_ids)
      security_groups = toset(var.ecs_security_group_ids)
    }
  ] : null

resource "aws_wafv2_web_acl" "api_edge" {
  count = var.enable_waf ? 1 : 0
  name  = "${var.project_name}-edge-waf"
  scope = "REGIONAL"
  ...
  rule {
    name     = "RateLimitPerIP"
    priority = 1
    action { block {} }
    statement {
      rate_based_statement {
        limit              = var.waf_rate_limit_per_5min
        aggregate_key_type = "IP"
      }
    }
    ...
  }
}
```

##### Como ficou após a alteração
1. **Proteção de borda em camadas (compatível com ECS Express Mode e FinOps):** a API FastAPI agora suporta autenticação em tempo constante (`secrets.compare_digest` via `X-API-Key` ou `Authorization: Bearer`) preservando `/health` aberto ao ALB, bloqueio configurável de `/metrics` (`HTTP 403`) e `/docs` (`HTTP 404`), e *rate limiting* por IP (`HTTP 429`).
2. **Hardening do Frontend:** reativados `enableCORS=true` e `enableXsrfProtection=true` no container Streamlit, com suporte integrado a `API_AUTH_TOKEN` via variável de ambiente (injetada pelo Terraform quando configurada) ou campo mascarado na barra lateral.
3. **Rede Privada e WAFv2 opt-in no Terraform:** adicionadas variáveis para `ecs_subnet_ids`/`ecs_security_group_ids`, `api_auth_token` (`sensitive = true`), `api_rate_limit_rpm` (`120` no ECS) e recurso `aws_wafv2_web_acl` (`enable_waf = false` por padrão FinOps).

##### Validação Executada
* `terraform -chdir=infra fmt -check -recursive` e `terraform -chdir=infra validate` — `Success! The configuration is valid.`
* `.venv/bin/ruff check src tests scripts/verify_ecs_express_deploy.py frontend/app.py` e `.venv/bin/mypy src/api tests scripts/verify_ecs_express_deploy.py` — limpos (`10 source files`).
* `frontend/.venv/bin/python` — envio de header `X-API-Key` validado em `_requisitar` (`frontend _requisitar X-API-Key OK`).
* `.venv/bin/pytest -v` — **`45 passed`** (`100%`, incluindo `test_hardening_borda_auth_metrics_docs_e_rate_limit`).

---

#### Correção F07 — Parametrização de `min_task_count` e `max_task_count` para redundância Multi-AZ

* **Arquivos alterados:** [`infra/main.tf`](../infra/main.tf), [`infra/variables.tf`](../infra/variables.tf), [`infra/outputs.tf`](../infra/outputs.tf), [`infra/terraform.tfvars.example`](../infra/terraform.tfvars.example)

##### O que tínhamos antes da alteração
Em `infra/main.tf`, ambos os serviços ECS Express Mode possuíam contagens de tasks fixas em código (`min_task_count = 1`, `max_task_count = 2` na API e `min_task_count = 1`, `max_task_count = 1` no Frontend), impedindo ativar redundância ativa-ativa Multi-AZ (`min_task_count >= 2`) por variáveis de ambiente/perfil Terraform.

##### Trecho de código do arquivo original

`infra/main.tf` (blocos `scaling_target` de `api` e `frontend` antes da alteração):
```hcl
  # api
  scaling_target {
    auto_scaling_metric       = "AVERAGE_CPU"
    auto_scaling_target_value = 70
    min_task_count            = 1
    max_task_count            = 2
  }

  # frontend
  scaling_target {
    auto_scaling_metric       = "AVERAGE_CPU"
    auto_scaling_target_value = 70
    min_task_count            = 1
    max_task_count            = 1
  }
```

##### Trecho de código alterado

`infra/main.tf` (`locals` e `scaling_target` parametrizados):
```hcl
locals {
  ...
  api_min_tasks      = var.high_availability_multi_az ? max(2, var.api_min_task_count) : var.api_min_task_count
  api_max_tasks      = var.high_availability_multi_az ? max(4, var.api_max_task_count, local.api_min_tasks) : max(var.api_min_task_count, var.api_max_task_count)
  frontend_min_tasks = var.high_availability_multi_az ? max(2, var.frontend_min_task_count) : var.frontend_min_task_count
  frontend_max_tasks = var.high_availability_multi_az ? max(2, var.frontend_max_task_count, local.frontend_min_tasks) : max(var.frontend_min_task_count, var.frontend_max_task_count)
}

  # api
  scaling_target {
    auto_scaling_metric       = "AVERAGE_CPU"
    auto_scaling_target_value = 70
    min_task_count            = local.api_min_tasks
    max_task_count            = local.api_max_tasks
  }

  # frontend
  scaling_target {
    auto_scaling_metric       = "AVERAGE_CPU"
    auto_scaling_target_value = 70
    min_task_count            = local.frontend_min_tasks
    max_task_count            = local.frontend_max_tasks
  }
```

##### Como ficou após a alteração
1. **Perfil FinOps preservado por padrão:** com `high_availability_multi_az = false`, o sistema mantém `1` task mínima (API `1–2`, Frontend `1–1`) para custo mínimo na banca.
2. **Ativação Multi-AZ em 1 flag:** ao definir `-var="high_availability_multi_az=true"` (ou ajustar `api_min_task_count` / `frontend_min_task_count`), ambos os serviços passam automaticamente para no mínimo `2` tasks em paralelo (`API 2–4`, `Frontend 2–2`), garantindo redundância real entre Zonas de Disponibilidade.
3. **Observabilidade no output:** o output `ecs_scaling_profile` expõe os valores efetivos aplicados.

##### Validação Executada
* `terraform -chdir=infra fmt -check -recursive` e `terraform -chdir=infra validate` — `Success! The configuration is valid.`
* `.venv/bin/pytest -v` — **`45 passed`** (`100%`).

---

#### Correção F08 — Calibração de RAM e *Auto Scaling* complementar para lotes de 10.000 linhas

* **Arquivos alterados:** [`src/api/model_loader.py`](../src/api/model_loader.py), [`src/api/main.py`](../src/api/main.py), [`infra/main.tf`](../infra/main.tf), [`infra/variables.tf`](../infra/variables.tf), [`infra/terraform.tfvars.example`](../infra/terraform.tfvars.example), [`tests/test_model_inference.py`](../tests/test_model_inference.py), [`tests/test_api_contract.py`](../tests/test_api_contract.py)

##### O que tínhamos antes da alteração
O endpoint `/predict/batch` aceita lotes de até 10.000 candidatos (`BatchCandidatosInput`), mas `ModelManager.predict_batch` materializava toda a lista em um único `pandas.DataFrame` de uma só vez sem fatiamento e não existia limite de requisições em lote simultâneas por container (`BATCH_MAX_CONCURRENT_REQUESTS`). Além disso, `aws_ecs_express_gateway_service.api` em `infra/main.tf` fixava `auto_scaling_metric = "AVERAGE_CPU"`, fazendo o escalonamento ignorar pressão de memória antes de um eventual `OOMKilled`.

##### Trecho de código do arquivo original

`src/api/model_loader.py` (processamento monolítico sem *chunking*):
```python
    def predict_batch(self, candidatos: List[CandidatoInput]) -> List[float]:
        """Executa a predição vetorial para um lote de candidatos."""
        if not self.is_loaded():
            raise RuntimeError("O modelo ainda não foi carregado na memória.")

        df = self._preparar_dataframe(candidatos)
        preds = self.model.predict(df)
        return [round(float(p), 2) for p in preds]
```

`src/api/main.py` (`/predict/batch` sem trava de concorrência):
```python
    t_inicio = time.perf_counter()
    try:
        predicoes = manager.predict_batch(payload.candidatos)
        duracao = time.perf_counter() - t_inicio
```

`infra/main.tf` (*scaling* acoplado exclusivamente a CPU):
```hcl
  scaling_target {
    auto_scaling_metric       = "AVERAGE_CPU"
    auto_scaling_target_value = 70
    min_task_count            = local.api_min_tasks
    max_task_count            = local.api_max_tasks
  }
```

##### Trecho de código alterado

`src/api/model_loader.py` (inferência vetorial em *sub-chunks* configuráveis):
```python
    def predict_batch(
        self,
        candidatos: List[CandidatoInput],
        chunk_size: Optional[int] = None,
    ) -> List[float]:
        """Executa a predição vetorial em sub-chunks para conter picos de RAM em lotes."""
        if not self.is_loaded():
            raise RuntimeError("O modelo ainda não foi carregado na memória.")

        if not candidatos:
            return []

        raw_chunk = (
            chunk_size
            if chunk_size is not None
            else int(os.getenv("BATCH_CHUNK_SIZE", "2000") or "2000")
        )
        effective_chunk = max(1, raw_chunk)

        if len(candidatos) <= effective_chunk:
            df = self._preparar_dataframe(candidatos)
            preds = self.model.predict(df)
            return [round(float(p), 2) for p in preds]

        resultados: List[float] = []
        for inicio in range(0, len(candidatos), effective_chunk):
            bloco = candidatos[inicio : inicio + effective_chunk]
            df_bloco = self._preparar_dataframe(bloco)
            preds_bloco = self.model.predict(df_bloco)
            resultados.extend(round(float(p), 2) for p in preds_bloco)
        return resultados
```

`src/api/main.py` (semáforo de admissão em lote com *backpressure* `503`):
```python
@contextmanager
def _batch_admission_slot() -> Iterator[bool]:
    """Controla concorrência máxima de lotes em memória para prevenir OOMKilled."""
    global _batch_inflight
    raw_max = os.getenv("BATCH_MAX_CONCURRENT_REQUESTS", "0").strip()
    try:
        max_concurrent = int(raw_max)
    except ValueError:
        max_concurrent = 0

    acquired = False
    with _BATCH_INFLIGHT_LOCK:
        if max_concurrent <= 0 or _batch_inflight < max_concurrent:
            _batch_inflight += 1
            acquired = True

    try:
        yield acquired
    finally:
        if acquired:
            with _BATCH_INFLIGHT_LOCK:
                _batch_inflight = max(0, _batch_inflight - 1)
...
    with _batch_admission_slot() as slot_ok:
        if not slot_ok:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Capacidade máxima de lotes concorrentes atingida; tente novamente.",
                headers={"Retry-After": "2"},
            )
```

`infra/main.tf` (*Auto Scaling* orientado a `AVERAGE_MEMORY` e variáveis de contenção no container):
```hcl
    environment {
      name  = "BATCH_MAX_CONCURRENT_REQUESTS"
      value = tostring(var.batch_max_concurrent_requests)
    }

    environment {
      name  = "BATCH_CHUNK_SIZE"
      value = "2000"
    }
  }

  scaling_target {
    auto_scaling_metric       = var.api_auto_scaling_metric
    auto_scaling_target_value = var.api_auto_scaling_target_value
    min_task_count            = local.api_min_tasks
    max_task_count            = local.api_max_tasks
  }
```

##### Como ficou após a alteração
1. **Fatiamento determinístico de lotes (`BATCH_CHUNK_SIZE = 2000`):** `ModelManager.predict_batch` passou a processar lotes acima de `effective_chunk` em blocos sequenciais, evitando alocação única de DataFrames gigantes na RAM e preservando exatamente as mesmas notas arredondadas do processamento em bloco único.
2. **Controle de admissão anti-`OOMKilled` (`BATCH_MAX_CONCURRENT_REQUESTS`):** o endpoint `/predict/batch` usa `_batch_admission_slot()` com `_BATCH_INFLIGHT_LOCK`; excedido o limite do container (`4` no ECS), devolve `HTTP 503` com `Retry-After: 2` para que o *load balancer*/cliente repita a chamada sem derrubar o worker por falta de memória, liberando o slot no bloco `finally`.
3. **Auto Scaling por memória no ECS Express Mode:** `infra/variables.tf` e `infra/main.tf` passaram a parametrizar `api_auto_scaling_metric` (padrão `AVERAGE_MEMORY`, aceitando também `AVERAGE_CPU` e `REQUEST_COUNT_PER_TARGET`) com alvo padrão de `70%` (`api_auto_scaling_target_value = 70`), reagindo diretamente à pressão de RAM.
4. **Cobertura de regressão:** os testes [`test_batch_10000_chunking_mantem_paridade_e_teto_de_memoria`](../tests/test_model_inference.py#L354-L387) (usando `tracemalloc` com teto `< 64 MiB` para 10.000 candidatos) e [`test_batch_limite_concorrencia_retorna_503_sem_vazar_slot`](../tests/test_api_contract.py#L472-L500) validam o comportamento em CI.

##### Validação Executada
* `terraform -chdir=infra fmt -check -recursive` e `terraform -chdir=infra validate` — `Success! The configuration is valid.`
* `.venv/bin/ruff check src tests scripts/verify_ecs_express_deploy.py frontend/app.py` — `All checks passed!`
* `.venv/bin/mypy src/api tests scripts/verify_ecs_express_deploy.py` — `Success: no issues found in 10 source files`
* `.venv/bin/pytest -v` — **`47 passed`** (`1 warning`, incluindo paridade/`tracemalloc` em 10.000 linhas e *backpressure* `503`).

---

### Fase 4 — Governança de Dados, Backup Contínuo do MLflow e Observabilidade em Escala

#### Correção F10 — Backup automatizado `pg_dump` do MLflow para S3 e módulo RDS PostgreSQL opt-in

* **Arquivos alterados:** [`scripts/mlflow_pg_backup.py`](../scripts/mlflow_pg_backup.py), [`scripts/backup_mlflow_pg.sh`](../scripts/backup_mlflow_pg.sh), [`infra/mlflow_rds.tf`](../infra/mlflow_rds.tf), [`infra/variables.tf`](../infra/variables.tf), [`infra/outputs.tf`](../infra/outputs.tf), [`infra/terraform.tfvars.example`](../infra/terraform.tfvars.example), [`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml), [`.gitignore`](../.gitignore), [`docs/guia_testes_e_operacao.md`](../docs/guia_testes_e_operacao.md), [`tests/test_mlflow_backup.py`](../tests/test_mlflow_backup.py)

##### O que tínhamos antes da alteração
Em [`docker-compose.yml`](../docker-compose.yml#L62-L97), apenas os artefatos de experimentos do MLflow seguiam para o Amazon S3 (`s3://tcc-enem-equidade-mlops-703671922740/mlflow-artifacts`), enquanto todo o banco relacional de metadados (métricas, parâmetros, runs e Model Registry no PostgreSQL `predicao-enem-mlflow-postgres`, banco `mlflow_equidade`, porta `5433`) residia exclusivamente no volume Docker local `predicao_enem_postgres_mlflow_data`, sem rotina automatizada de `pg_dump`/restore para o S3, sem regra de ciclo de vida S3 em [`infra/main.tf`](../infra/main.tf#L34-L68) e sem opção de RDS PostgreSQL gerenciado no Terraform.

##### Trecho de código do arquivo original

`docker-compose.yml` (persistência restrita a volume local sem rotina de backup S3):
```yaml
  postgres:
    image: postgres:16-alpine
    container_name: predicao-enem-mlflow-postgres
    profiles: ["mlops"]
    ports:
      - "${MLFLOW_PG_PORT:-5433}:5432"
    environment:
      - POSTGRES_USER=${MLFLOW_PG_USER:-mlflow}
      - POSTGRES_PASSWORD=${MLFLOW_PG_PASSWORD:-mlflow}
      - POSTGRES_DB=${MLFLOW_PG_DB:-mlflow_equidade}
    volumes:
      - predicao_enem_postgres_mlflow_data:/var/lib/postgresql/data
```

`infra/main.tf` (bucket S3 sem `aws_s3_bucket_lifecycle_configuration` para `mlflow-backups/` e sem recurso RDS opt-in):
```hcl
resource "aws_s3_bucket" "mlops_storage" {
  bucket        = local.bucket_name
  force_destroy = false # Protege dados DVC e artefatos MLflow contra exclusão acidental

  lifecycle {
    prevent_destroy = true
  }
}
```

##### Trecho de código alterado

`scripts/mlflow_pg_backup.py` (dump portável comprimido com `SHA-256` e suporte seguro `docker`/`direct` sem expor senha na CLI):
```python
def _build_pg_dump_command(cfg: BackupConfig) -> Tuple[List[str], Dict[str, str]]:
    """Constrói comando `pg_dump` e variáveis seguras de ambiente conforme o modo."""
    pg_args = [
        "pg_dump",
        "--format=plain",
        "--no-owner",
        "--no-acl",
        "--clean",
        "--if-exists",
        "-U",
        cfg.pg_user,
        cfg.pg_db,
    ]
    env = dict(os.environ)
    if cfg.connection_mode == "docker":
        cmd = [
            "docker",
            "exec",
            "-i",
            "-e",
            f"PGPASSWORD={cfg.pg_password}",
            cfg.container_name,
            *pg_args,
        ]
        return cmd, env

    if cfg.connection_mode == "direct":
        env["PGPASSWORD"] = cfg.pg_password
        if cfg.pg_sslmode:
            env["PGSSLMODE"] = cfg.pg_sslmode
        cmd = [
            pg_args[0],
            "-h",
            cfg.pg_host,
            "-p",
            str(cfg.pg_port),
            *pg_args[1:],
        ]
        return cmd, env
...
        raw_bytes = _dump_postgres_to_gzip(cfg, dump_path)
        sha256_hex = compute_sha256(dump_path)
        sha_path.write_text(f"{sha256_hex}  {filename}\n", encoding="utf-8")

        if not local_only:
            _run_aws_cli(
                ["s3", "cp", str(dump_path), s3_dump_uri, "--sse", "AES256", "--only-show-errors"],
                region=cfg.aws_region,
            )
            _run_aws_cli(
                ["s3", "cp", str(sha_path), s3_sha_uri, "--sse", "AES256", "--only-show-errors"],
                region=cfg.aws_region,
            )
```

`scripts/backup_mlflow_pg.sh` (wrapper cron-friendly com carregamento automático de `.env`):
```bash
if [[ -f "${REPO_ROOT}/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "${REPO_ROOT}/.env"
  set +a
fi

PYTHON_BIN="${REPO_ROOT}/.venv/bin/python"
if [[ ! -x "${PYTHON_BIN}" ]]; then
  PYTHON_BIN="$(command -v python3)"
fi

cd "${REPO_ROOT}"
exec "${PYTHON_BIN}" -m scripts.mlflow_pg_backup backup "$@"
```

`infra/mlflow_rds.tf` (lifecycle S3 de `90` dias para backups + RDS PostgreSQL `16` opt-in com Secrets Manager):
```hcl
resource "aws_s3_bucket_lifecycle_configuration" "mlflow_backups_retention" {
  bucket     = aws_s3_bucket.mlops_storage.id
  depends_on = [aws_s3_bucket_versioning.mlops_storage]

  rule {
    id     = "mlflow-pg-backups-retention"
    status = "Enabled"

    filter {
      prefix = "mlflow-backups/"
    }

    expiration {
      days = var.mlflow_backup_retention_days
    }

    noncurrent_version_expiration {
      noncurrent_days = var.mlflow_backup_noncurrent_retention_days
    }
  }
}
...
resource "aws_db_instance" "mlflow" {
  count = var.enable_mlflow_cloud_rds ? 1 : 0

  identifier                      = "${var.project_name}-mlflow-pg"
  engine                          = "postgres"
  engine_version                  = var.mlflow_rds_engine_version
  instance_class                  = var.mlflow_rds_instance_class
  allocated_storage               = var.mlflow_rds_allocated_storage
  max_allocated_storage           = var.mlflow_rds_max_allocated_storage
  storage_type                    = "gp3"
  storage_encrypted               = true
  db_name                         = var.mlflow_rds_db_name
  username                        = var.mlflow_rds_username
  manage_master_user_password     = true
  db_subnet_group_name            = aws_db_subnet_group.mlflow[0].name
  vpc_security_group_ids          = [aws_security_group.mlflow_rds[0].id]
  publicly_accessible             = false
  multi_az                        = var.mlflow_rds_multi_az
  backup_retention_period         = var.mlflow_rds_backup_retention_days
  backup_window                   = "03:00-04:00"
  maintenance_window              = "sun:04:30-sun:05:30"
  copy_tags_to_snapshot           = true
  deletion_protection             = var.mlflow_rds_deletion_protection
  skip_final_snapshot             = var.mlflow_rds_skip_final_snapshot
  final_snapshot_identifier       = var.mlflow_rds_skip_final_snapshot ? null : "${var.project_name}-mlflow-final"
  enabled_cloudwatch_logs_exports = ["postgresql", "upgrade"]
}
```

##### Como ficou após a alteração
1. **Pipeline `pg_dump` -> `.sql.gz` + `.sha256` -> S3 (`SSE-AES256`):** [`scripts/mlflow_pg_backup.py`](../scripts/mlflow_pg_backup.py) e [`scripts/backup_mlflow_pg.sh`](../scripts/backup_mlflow_pg.sh) automatizam backups diários (compatíveis com `cron`) e restores (`--latest` ou `--s3-key` + `--yes`), abortando em falha/vazio do `pg_dump` e validando `SHA-256` antes de tocar no banco (*fail-closed*).
2. **Retenção automática S3 sem custo adicional (`$0,00`):** [`infra/mlflow_rds.tf`](../infra/mlflow_rds.tf) aplica expiração em `90` dias (e `30` dias para versões não atuais) exclusivamente sobre o prefixo `mlflow-backups/`, preservando intactos `dvc-store/` e `mlflow-artifacts/`.
3. **Amazon RDS PostgreSQL 16 opt-in FinOps (`enable_mlflow_cloud_rds = false`):** quando ativado na nuvem, provisiona instância `db.t4g.micro` privada em VPC (`publicly_accessible = false`), criptografada em repouso, com senha gerenciada no AWS Secrets Manager (`manage_master_user_password = true`), backups automatizados de `7` dias e logs exportados ao CloudWatch.
4. **Governança e CI/CD:** adicionado passo a passo operacional em [`docs/guia_testes_e_operacao.md`](../docs/guia_testes_e_operacao.md), `backups/` ao `.gitignore`, inclusão de `scripts/mlflow_pg_backup.py` no `deploy.yml` (`ruff` e `mypy`) e 7 testes unitários/contrato em [`tests/test_mlflow_backup.py`](../tests/test_mlflow_backup.py).

##### Validação Executada
* `bash -n scripts/backup_mlflow_pg.sh` — sintaxe shell válida.
* `terraform -chdir=infra fmt -check -recursive` e `terraform -chdir=infra validate` — `Success! The configuration is valid.`
* `.venv/bin/python -c "import yaml; yaml.safe_load(open('.github/workflows/deploy.yml')); print('YAML OK')"` — `YAML OK`
* `.venv/bin/ruff check src tests scripts/verify_ecs_express_deploy.py scripts/mlflow_pg_backup.py frontend/app.py` — `All checks passed!`
* `.venv/bin/mypy src/api tests scripts/verify_ecs_express_deploy.py scripts/mlflow_pg_backup.py` — `Success: no issues found in 12 source files`
* `.venv/bin/pytest -v` — **`54 passed, 1 warning in 7.13s`** (todos os 7 testes novos da F10 + 47 anteriores aprovados).

---

## Status Final do Plano: 12 / 12 Correções Concluídas ✅
Todas as fases previstas em [analise_falhas_aws_e_plano_correcao.pdf](analise_falhas_aws_e_plano_correcao.pdf) (`F01` a `F12`) encontram-se implementadas, validadas e commitadas individualmente no repositório.

---

### Adendo Pós-Plano — Observabilidade Cloud On-Demand (Prometheus ECS SD + Grafana HTTPS)

* **Decisão Arquitetural:** mantidos **MLflow + PostgreSQL** exclusivamente no plano offline/treino local com artefatos e backups `pg_dump` no S3 (pois não participam da inferência sobre `models/enem.pkl`), enquanto **Prometheus + Grafana** foram promovidos à nuvem AWS como serviços ligáveis/desligáveis junto com `create_ecs = true/false` via `enable_cloud_prometheus_grafana = true`.
* **Arquivos principais:** [`monitoring/prometheus/ecs_file_sd.py`](../monitoring/prometheus/ecs_file_sd.py), [`monitoring/prometheus/Dockerfile`](../monitoring/prometheus/Dockerfile), [`monitoring/prometheus/Dockerfile.sd`](../monitoring/prometheus/Dockerfile.sd), [`monitoring/grafana/Dockerfile`](../monitoring/grafana/Dockerfile), [`monitoring/grafana/provisioning/datasources/datasource.aws.yml`](../monitoring/grafana/provisioning/datasources/datasource.aws.yml), [`infra/observability_stack.tf`](../infra/observability_stack.tf), [`infra/main.tf`](../infra/main.tf), [`src/api/main.py`](../src/api/main.py), [`scripts/verify_ecs_express_deploy.py`](../scripts/verify_ecs_express_deploy.py), [`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml), [`tests/test_ecs_observability.py`](../tests/test_ecs_observability.py).
* **Isolamento e Multi-Task:** Prometheus roda em VPC privada sem exposição pública (`9090` restrita ao SG dos workloads ECS via Cloud Map `prometheus.<project_name>.local:9090`), descobrindo todas as tasks `RUNNING` da API por `file_sd_configs` (sem distorção *round-robin* do ALB) e suportando `METRICS_SCRAPE_TOKEN` quando `disable_public_metrics = true` além de `remote_write` SigV4 opcional para AMP. Grafana sobe em ECS Express Mode HTTPS (`grafana_service_url`) com os `13` painéis pré-provisionados e senha obrigatória (`>= 10` caracteres, != `admin`).
