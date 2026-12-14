# Memorial de Correção de Falhas — Arquitetura AWS & MLOps (`ENEM Equidade C5`)

Este memorial registra cronologicamente todas as correções planejadas em [analise_falhas_aws_e_plano_correcao.pdf](analise_falhas_aws_e_plano_correcao.pdf), organizadas por **data de execução**, **fase do plano de desenvolvimento** e **nome da correção**, preservando comparativo de código (antes/depois) e justificativa técnica para rastreabilidade na banca do TCC.

---

## Painel de Acompanhamento das 12 Correções

| ID | Fase | Correção | Status | Data de Execução |
| :---: | :--- | :--- | :---: | :---: |
| **F01** | Fase 1 | Endpoint `/health` retorna HTTP `503` quando modelo está indisponível | ✅ Concluída | `14/12/2026` |
| **F02** | Fase 1 | Validação criptográfica `SHA-256` em *runtime* e carregamento seguro | ⏳ Pendente | — |
| **F03** | Fases 1 e 4 | Isolamento de `prometheus.yml` local e observabilidade multi-task | ⏳ Pendente | — |
| **F12** | Fase 1 | Atualização do diagrama `final.jpg` e proteção contra cold start RAG | ⏳ Pendente | — |
| **F05** | Fase 2 | Verificação pós-deploy HTTPS/SHA-256 no CI/CD (`deploy.yml`) | ⏳ Pendente | — |
| **F06** | Fase 2 | Backend remoto S3 para `tfstate` e separação de stacks (`prevent_destroy`) | ⏳ Pendente | — |
| **F09** | Fase 2 | ECR `IMMUTABLE`, retenção de 15 imagens e remoção de drift `:latest` | ⏳ Pendente | — |
| **F11** | Fase 2 | Menor privilégio IAM (ARNs específicos) na role OIDC do GitHub Actions | ⏳ Pendente | — |
| **F04** | Fase 3 | Hardening de borda (WAF, auth, `/metrics` privado, Service Connect, CORS/XSRF) | ⏳ Pendente | — |
| **F07** | Fase 3 | Parametrização `min_task_count` para redundância real Multi-AZ | ⏳ Pendente | — |
| **F08** | Fase 3 | Calibração de RAM e *Auto Scaling* complementar para lotes de 10.000 linhas | ⏳ Pendente | — |
| **F10** | Fase 4 | Backup automatizado `pg_dump` do MLflow para S3 / módulo RDS | ⏳ Pendente | — |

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
