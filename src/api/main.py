"""Serviço REST FastAPI para inferência do modelo preditivo de equidade do ENEM.

Encapsula o estimador campeão XGBoost C5 (models/enem.pkl) e expõe endpoints
para inferência pontual, inferência em lote, auditoria de saúde, metadados de
governança (Model Card) e métricas Prometheus (/metrics).
"""

import os
import secrets
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager, contextmanager
from threading import Lock
from typing import AsyncGenerator, Awaitable, Callable, Deque, Dict, Iterator

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse

from src.api.metrics import (
    record_http_request,
    record_inference,
    record_validation_error,
    render_metrics,
    set_model_status,
)
from src.api.model_loader import ModelManager
from src.api.schemas import (
    BatchCandidatosInput,
    BatchPredictionOutput,
    CandidatoInput,
    HealthResponse,
    ModelInfoResponse,
    PredictionOutput,
)

MODEL_VERSION_TAG = "enem_equidade_tp_ensino_producao:v1"

_DOCS_PATHS = {"/", "/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"}
_AUTH_PROTECTED_PATHS = {"/predict", "/predict/batch", "/info", "/metrics"}
_RATE_LIMITED_PATHS = {"/predict", "/predict/batch"}

_RATE_LOCK = Lock()
_RATE_WINDOWS: Dict[str, Deque[float]] = defaultdict(deque)
_BATCH_INFLIGHT_LOCK = Lock()
_batch_inflight = 0


def reset_rate_limit_state() -> None:
    """Limpa janelas de rate limit em memória (útil para isolamento de testes)."""
    with _RATE_LOCK:
        _RATE_WINDOWS.clear()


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


def _is_truthy(env_name: str, default: str) -> bool:
    """Interpreta flags booleanas de ambiente com valor padrão explícito."""
    return os.getenv(env_name, default).strip().lower() in {"1", "true", "yes", "on"}


def _extract_client_ip(request: Request) -> str:
    """Extrai IP do cliente considerando X-Forwarded-For do ALB."""
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _check_rate_limit(client_ip: str, limit_rpm: int) -> bool:
    """Aplica janela deslizante de 60s por IP retornando True se permitido."""
    now = time.monotonic()
    cutoff = now - 60.0
    with _RATE_LOCK:
        bucket = _RATE_WINDOWS[client_ip]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit_rpm:
            return False
        bucket.append(now)
        return True


def _extract_provided_token(request: Request) -> str:
    """Extrai credencial do header X-API-Key ou Authorization Bearer."""
    api_key = request.headers.get("x-api-key", "").strip()
    if api_key:
        return api_key
    auth_header = request.headers.get("authorization", "").strip()
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return ""


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Gerencia o ciclo de vida da aplicação carregando o modelo no startup."""
    manager = ModelManager.get_instance()
    try:
        manager.load()
        set_model_status(
            model_version=MODEL_VERSION_TAG,
            artifact_sha256=manager.sha256,
            loaded=manager.is_loaded(),
        )
    except Exception as exc:
        set_model_status(
            model_version=MODEL_VERSION_TAG,
            artifact_sha256="",
            loaded=False,
        )
        print(f"[ERRO LIFESPAN] Falha ao carregar o modelo: {exc}")
    yield


app = FastAPI(
    title="ENEM Equidade TARGET_M4 Inference API",
    description=(
        "API de produção para previsão de desempenho cognitivo socioeconômico e de "
        "equidade no ENEM (TARGET_M4 — Média TRI das 4 Provas Objetivas), baseada em "
        "XGBoost C5 (8 features: renda, computador, ano de conclusão, idioma, raça, "
        "escolaridade materna, modalidade de ensino TP_ENSINO_COD e rede TP_ESCOLA) "
        "treinado com o censo homologado de 2020 a 2023 (8,15 milhões de candidatos)."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)


@app.middleware("http")
async def security_edge_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Aplica controles de borda: proteção /metrics e /docs, auth token e rate limit."""
    path = request.url.path

    if path == "/metrics" and _is_truthy("DISABLE_PUBLIC_METRICS", "false"):
        scrape_token = os.getenv("METRICS_SCRAPE_TOKEN", "").strip()
        provided_scrape = _extract_provided_token(request)
        if not scrape_token or not provided_scrape or not secrets.compare_digest(
            provided_scrape, scrape_token
        ):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "Endpoint /metrics desabilitado na borda pública."},
            )

    if path in _DOCS_PATHS and not _is_truthy("EXPOSE_PUBLIC_DOCS", "true"):
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": "Documentação interativa desabilitada neste ambiente."},
        )

    expected_token = os.getenv("API_AUTH_TOKEN", "").strip()
    if expected_token and path in _AUTH_PROTECTED_PATHS:
        provided = _extract_provided_token(request)
        if not provided or not secrets.compare_digest(provided, expected_token):
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": "Token de autenticação ausente ou inválido."},
                headers={"WWW-Authenticate": "Bearer"},
            )

    raw_rpm = os.getenv("RATE_LIMIT_RPM", "0").strip()
    try:
        limit_rpm = int(raw_rpm)
    except ValueError:
        limit_rpm = 0

    if limit_rpm > 0 and path in _RATE_LIMITED_PATHS:
        client_ip = _extract_client_ip(request)
        if not _check_rate_limit(client_ip, limit_rpm):
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Limite de requisições por minuto excedido."},
                headers={"Retry-After": "60"},
            )

    return await call_next(request)


@app.middleware("http")
async def prometheus_http_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Mede latência e contabiliza requisições HTTP sem explosão de cardinalidade."""
    t_inicio = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    finally:
        duracao = time.perf_counter() - t_inicio
        route = request.scope.get("route")
        route_path = route.path if route is not None else "unmatched"
        if route_path != "/metrics":
            record_http_request(
                method=request.method,
                path=route_path,
                status_code=status_code,
                duration_seconds=duracao,
            )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> Response:
    """Contabiliza bloqueios HTTP 422 (Anti-Leakage, consistência 1A ou domínio)."""
    record_validation_error(exc.errors())
    return await request_validation_exception_handler(request, exc)


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    """Redireciona para a documentação interativa Swagger."""
    return RedirectResponse(url="/docs")


@app.get(
    "/metrics",
    tags=["Monitoramento"],
    summary="Exposição de métricas no formato Prometheus",
)
def metrics() -> Response:
    """Retorna métricas HTTP e de Machine Learning para coleta pelo Prometheus."""
    payload, content_type = render_metrics()
    return Response(content=payload, media_type=content_type)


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


@app.get(
    "/info",
    response_model=ModelInfoResponse,
    tags=["Governança"],
    summary="Metadados do modelo e métricas oficiais de validação",
)
def get_model_info() -> ModelInfoResponse:
    """Retorna os metadados oficiais do modelo extraídos do Model Card."""
    manager = ModelManager.get_instance()
    if not manager.is_loaded():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="O modelo ainda não está disponível na memória.",
        )
    info = manager.get_info()
    return ModelInfoResponse(**info)


@app.post(
    "/predict",
    response_model=PredictionOutput,
    tags=["Inferência"],
    summary="Predição pontual para um único candidato",
)
def predict(candidato: CandidatoInput) -> PredictionOutput:
    """Recebe as 8 features homologadas (Cenário C5) e prevê o TARGET_M4."""
    manager = ModelManager.get_instance()
    if not manager.is_loaded():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="O modelo preditivo não está carregado.",
        )

    t_inicio = time.perf_counter()
    try:
        nota = manager.predict_single(candidato)
        duracao = time.perf_counter() - t_inicio
        record_inference(
            mode="single",
            candidatos=[candidato],
            predictions=[nota],
            duration_seconds=duracao,
        )
        return PredictionOutput(target_m4=nota)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erro interno durante a inferência: {str(exc)}",
        ) from exc


@app.post(
    "/predict/batch",
    response_model=BatchPredictionOutput,
    tags=["Inferência"],
    summary="Predição vetorial em lote para múltiplos candidatos",
)
def predict_batch(payload: BatchCandidatosInput) -> BatchPredictionOutput:
    """Recebe até 10.000 candidatos e processa a inferência de forma vetorizada."""
    manager = ModelManager.get_instance()
    if not manager.is_loaded():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="O modelo preditivo não está carregado.",
        )

    with _batch_admission_slot() as slot_ok:
        if not slot_ok:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Capacidade máxima de lotes concorrentes atingida; tente novamente.",
                headers={"Retry-After": "2"},
            )

        t_inicio = time.perf_counter()
        try:
            predicoes = manager.predict_batch(payload.candidatos)
            duracao = time.perf_counter() - t_inicio
            tempo_ms = round(duracao * 1000.0, 2)
            record_inference(
                mode="batch",
                candidatos=payload.candidatos,
                predictions=predicoes,
                duration_seconds=duracao,
            )

            return BatchPredictionOutput(
                total_candidatos=len(predicoes),
                predicoes=predicoes,
                tempo_inferencia_ms=tempo_ms,
            )
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Erro interno durante a inferência em lote: {str(exc)}",
            ) from exc
