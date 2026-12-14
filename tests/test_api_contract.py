"""Suíte de testes de contrato REST, invariantes cruzadas 1A e métricas Prometheus."""

import json
import re
from collections.abc import Generator
from pathlib import Path
from typing import Any, Dict

import pytest
from fastapi.testclient import TestClient

from src.api.main import MODEL_VERSION_TAG, app, reset_rate_limit_state
from src.api.model_loader import ModelManager

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODEL_CARD_PATH = PROJECT_ROOT / "models" / "enem_model_card.json"

FEATURES_C5_ORDENADAS = [
    "RENDA_PER_CAPITA",
    "Q024",
    "TP_ANO_CONCLUIU",
    "TP_LINGUA",
    "TP_COR_RACA",
    "Q002",
    "TP_ENSINO_COD",
    "TP_ESCOLA",
]
FEATURES_NOMINAIS_C5 = ["TP_LINGUA", "TP_COR_RACA", "TP_ENSINO_COD", "TP_ESCOLA"]


def _payload_concluinte(**overrides: Any) -> Dict[str, Any]:
    """Constrói um payload válido padrão de candidato concluinte (C5)."""
    base: Dict[str, Any] = {
        "RENDA_PER_CAPITA": 1.5,
        "Q024": 1,
        "TP_ANO_CONCLUIU": 0,
        "TP_LINGUA": 0,
        "TP_COR_RACA": 3,
        "Q002": 4,
        "TP_ENSINO_COD": 1,
        "TP_ESCOLA": 2,
    }
    base.update(overrides)
    return base


def _payload_egresso(**overrides: Any) -> Dict[str, Any]:
    """Constrói um payload válido padrão de candidato egresso (C5)."""
    base: Dict[str, Any] = {
        "RENDA_PER_CAPITA": 1.5,
        "Q024": 1,
        "TP_ANO_CONCLUIU": 5,
        "TP_LINGUA": 0,
        "TP_COR_RACA": 3,
        "Q002": 4,
        "TP_ENSINO_COD": -9,
        "TP_ESCOLA": 1,
    }
    base.update(overrides)
    return base


def _extrair_contador_prometheus(metrics_text: str, linha_prefixo: str) -> float:
    """Extrai o valor numérico de uma série temporal exposta em /metrics."""
    padrao = re.compile(rf"^{re.escape(linha_prefixo)}\s+([0-9eE.+\-]+)$", re.MULTILINE)
    match = padrao.search(metrics_text)
    if match is None:
        return 0.0
    return float(match.group(1))


@pytest.fixture(scope="module")
def client() -> Generator[TestClient, None, None]:
    """Instancia TestClient acionando o lifespan completo da aplicação FastAPI."""
    with TestClient(app) as test_client:
        yield test_client


def test_root_redireciona_para_docs(client: TestClient) -> None:
    """Garante redirecionamento da raiz para a documentação interativa Swagger UI."""
    response = client.get("/", follow_redirects=False)
    assert response.status_code in (302, 307)
    assert response.headers["location"] == "/docs"


def test_health_check_retorna_healthy_e_sha256_oficial(client: TestClient) -> None:
    """Valida liveness/readiness e integridade criptográfica do artefato em memória."""
    model_card = json.loads(MODEL_CARD_PATH.read_text(encoding="utf-8"))
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["model_loaded"] is True
    assert body["model_version"] == MODEL_VERSION_TAG
    assert body["artifact_sha256"] == model_card["sha256_enem_pkl"]


def test_info_expoe_contrato_nominal_c5_e_metricas_oficiais(client: TestClient) -> None:
    """Verifica metadados do Model Card, ordem das 8 features C5 e holdout oficial."""
    model_card = json.loads(MODEL_CARD_PATH.read_text(encoding="utf-8"))
    response = client.get("/info")
    assert response.status_code == 200
    body = response.json()
    assert body["nome_artefato"] == "enem.pkl"
    assert body["cenario_aprovado"] == "cenario_5_sensibilidade_tp_escola_8"
    assert body["modelo_registrado_mlflow"] == "enem_equidade_tp_ensino_producao"
    assert body["sha256_enem_pkl"] == model_card["sha256_enem_pkl"]
    assert body["features_ordenadas"] == FEATURES_C5_ORDENADAS
    assert body["features_nominais"] == FEATURES_NOMINAIS_C5
    assert body["n_total_censo"] == 8_149_570
    assert body["n_holdout_cego"] == 1_629_914
    assert body["metricas_oficiais"]["holdout_estratificado_campeao"]["r2"] == pytest.approx(
        model_card["metricas_oficiais"]["holdout_estratificado_campeao"]["r2"],
        abs=1e-6,
    )


def test_predict_single_concluinte_e_egresso_validos(client: TestClient) -> None:
    """Valida predição pontual para concluinte (pública/privada) e egresso."""
    casos = [
        _payload_concluinte(TP_ENSINO_COD=1, TP_ESCOLA=2),
        _payload_concluinte(TP_ENSINO_COD=1, TP_ESCOLA=3),
        _payload_concluinte(TP_ENSINO_COD=0, TP_ESCOLA=2),
        _payload_concluinte(TP_ENSINO_COD=2, TP_ESCOLA=3),
        _payload_egresso(TP_ENSINO_COD=-9, TP_ESCOLA=1, TP_ANO_CONCLUIU=5),
    ]
    for payload in casos:
        response = client.post("/predict", json=payload)
        assert response.status_code == 200
        body = response.json()
        assert 250.0 <= body["target_m4"] <= 950.0
        assert body["unidade"] == "pontos_escala_tri_0_a_1000"
        assert body["modelo"] == MODEL_VERSION_TAG


def test_predict_batch_preserva_ordem_e_equivalencia_com_single(client: TestClient) -> None:
    """Assegura que /predict/batch produz os mesmos valores na mesma ordem de /predict."""
    candidatos = [
        _payload_concluinte(TP_ENSINO_COD=1, TP_ESCOLA=2),
        _payload_concluinte(TP_ENSINO_COD=1, TP_ESCOLA=3, RENDA_PER_CAPITA=6.0),
        _payload_concluinte(TP_ENSINO_COD=0, TP_ESCOLA=2, TP_COR_RACA=2),
        _payload_egresso(TP_ENSINO_COD=-9, TP_ESCOLA=1, TP_ANO_CONCLUIU=8),
    ]
    individuais = [client.post("/predict", json=item).json()["target_m4"] for item in candidatos]

    batch_resp = client.post("/predict/batch", json={"candidatos": candidatos})
    assert batch_resp.status_code == 200
    body = batch_resp.json()
    assert body["total_candidatos"] == len(candidatos)
    assert body["predicoes"] == individuais
    assert body["tempo_inferencia_ms"] >= 0.0
    assert body["unidade"] == "pontos_escala_tri_0_a_1000"
    assert body["modelo"] == MODEL_VERSION_TAG


@pytest.mark.parametrize(
    ("overrides", "trecho_mensagem"),
    [
        ({"TP_ENSINO_COD": -9, "TP_ESCOLA": 2, "TP_ANO_CONCLUIU": 3}, "egresso"),
        ({"TP_ENSINO_COD": -9, "TP_ESCOLA": 3, "TP_ANO_CONCLUIU": 3}, "egresso"),
        ({"TP_ENSINO_COD": 1, "TP_ESCOLA": 1, "TP_ANO_CONCLUIU": 0}, "TP_ESCOLA deve ser 2"),
        ({"TP_ENSINO_COD": 0, "TP_ESCOLA": 1, "TP_ANO_CONCLUIU": 0}, "TP_ESCOLA deve ser 2"),
        ({"TP_ENSINO_COD": 2, "TP_ESCOLA": 1, "TP_ANO_CONCLUIU": 0}, "TP_ESCOLA deve ser 2"),
        ({"TP_ENSINO_COD": 1, "TP_ESCOLA": 2, "TP_ANO_CONCLUIU": 1}, "TP_ANO_CONCLUIU"),
        ({"TP_ENSINO_COD": 2, "TP_ESCOLA": 3, "TP_ANO_CONCLUIU": 5}, "TP_ANO_CONCLUIU"),
    ],
)
def test_regras_cruzadas_1a_rejeitam_combinacoes_impossiveis_com_422(
    client: TestClient,
    overrides: Dict[str, Any],
    trecho_mensagem: str,
) -> None:
    """Opção 1A: bloqueia pares impossíveis TP_ENSINO_COD x TP_ESCOLA x TP_ANO_CONCLUIU."""
    payload = _payload_concluinte(**overrides)
    response = client.post("/predict", json=payload)
    assert response.status_code == 422
    detalhe = response.json()["detail"]
    assert any(trecho_mensagem in str(err.get("msg", "")) for err in detalhe)


@pytest.mark.parametrize(
    ("campo_proibido", "valor"),
    [
        ("NU_ANO", 2023),
        ("CO_UF_PROVA", 35),
        ("IN_TREINEIRO", 0),
        ("NU_NOTA_MT", 780.5),
        ("TARGET_M4", 650.0),
    ],
)
def test_protecao_anti_leakage_extra_forbid_rejeita_com_422(
    client: TestClient,
    campo_proibido: str,
    valor: Any,
) -> None:
    """Blinda o endpoint contra Data Leakage e atributos exógenos proibidos."""
    payload = _payload_concluinte(**{campo_proibido: valor})
    response = client.post("/predict", json=payload)
    assert response.status_code == 422
    assert any(err["type"] == "extra_forbidden" for err in response.json()["detail"])


@pytest.mark.parametrize(
    "mutacao",
    [
        {"RENDA_PER_CAPITA": -0.1},
        {"RENDA_PER_CAPITA": 25.1},
        {"Q024": 5},
        {"TP_ANO_CONCLUIU": 15},
        {"TP_LINGUA": 2},
        {"TP_COR_RACA": 7},
        {"Q002": 8},
        {"TP_ENSINO_COD": 99},
        {"TP_ESCOLA": 4},
    ],
)
def test_dominio_fora_dos_limites_c5_retorna_422(
    client: TestClient,
    mutacao: Dict[str, Any],
) -> None:
    """Rejeita valores numéricos ou nominais fora do domínio homologado 2020-2023."""
    payload = _payload_concluinte(**mutacao)
    response = client.post("/predict", json=payload)
    assert response.status_code == 422


def test_campo_ausente_e_batch_vazio_retornam_422(client: TestClient) -> None:
    """Garante falha explícita quando falta feature obrigatória ou o lote está vazio."""
    incompleto = _payload_concluinte()
    incompleto.pop("TP_ESCOLA")
    assert client.post("/predict", json=incompleto).status_code == 422
    assert client.post("/predict/batch", json={"candidatos": []}).status_code == 422


def test_indisponibilidade_modelo_retorna_degraded_e_503(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifica comportamento resiliente (503) quando o artefato não está carregado."""
    manager = ModelManager.get_instance()
    monkeypatch.setattr(manager, "is_loaded", lambda: False)

    health_resp = client.get("/health")
    assert health_resp.status_code == 503
    assert health_resp.json()["status"] == "degraded"
    assert health_resp.json()["model_loaded"] is False

    assert client.post("/predict", json=_payload_concluinte()).status_code == 503
    assert client.post("/predict/batch", json={"candidatos": [_payload_concluinte()]}).status_code == 503
    assert client.get("/info").status_code == 503


def test_metrics_prometheus_contabiliza_equidade_e_tres_tipos_de_erro_422(
    client: TestClient,
) -> None:
    """Valida incremento exato dos contadores de predição, equidade C5 e rejeições 422."""
    antes = client.get("/metrics").text
    leak_antes = _extrair_contador_prometheus(
        antes,
        'enem_api_validation_errors_total{error_type="extra_forbidden"}',
    )
    cruzada_antes = _extrair_contador_prometheus(
        antes,
        'enem_api_validation_errors_total{error_type="cross_field_inconsistency"}',
    )
    dominio_antes = _extrair_contador_prometheus(
        antes,
        'enem_api_validation_errors_total{error_type="domain_or_schema"}',
    )
    ensino_antes = _extrair_contador_prometheus(
        antes,
        'enem_api_input_categorical_total{feature="TP_ENSINO_COD",value="1"}',
    )
    raca_antes = _extrair_contador_prometheus(
        antes,
        'enem_api_input_categorical_total{feature="TP_COR_RACA",value="3"}',
    )
    escola_antes = _extrair_contador_prometheus(
        antes,
        'enem_api_input_categorical_total{feature="TP_ESCOLA",value="2"}',
    )

    assert client.post("/predict", json=_payload_concluinte()).status_code == 200
    assert client.post("/predict", json=_payload_concluinte(NU_ANO=2023)).status_code == 422
    assert (
        client.post(
            "/predict",
            json=_payload_concluinte(TP_ENSINO_COD=-9, TP_ESCOLA=3),
        ).status_code
        == 422
    )
    assert client.post("/predict", json=_payload_concluinte(TP_ESCOLA=4)).status_code == 422

    metrics_resp = client.get("/metrics")
    assert metrics_resp.status_code == 200
    assert "text/plain" in metrics_resp.headers["content-type"]
    depois = metrics_resp.text

    for nome_metrica in (
        "enem_api_http_requests_total",
        "enem_api_http_request_duration_seconds_bucket",
        "enem_api_validation_errors_total",
        "enem_api_model_info",
        "enem_api_model_inference_duration_seconds_bucket",
        "enem_api_predictions_total",
        "enem_api_predicted_target_m4_bucket",
        "enem_api_input_renda_per_capita_bucket",
        "enem_api_input_categorical_total",
    ):
        assert nome_metrica in depois

    assert (
        _extrair_contador_prometheus(
            depois,
            'enem_api_validation_errors_total{error_type="extra_forbidden"}',
        )
        == leak_antes + 1.0
    )
    assert (
        _extrair_contador_prometheus(
            depois,
            'enem_api_validation_errors_total{error_type="cross_field_inconsistency"}',
        )
        == cruzada_antes + 1.0
    )
    assert (
        _extrair_contador_prometheus(
            depois,
            'enem_api_validation_errors_total{error_type="domain_or_schema"}',
        )
        == dominio_antes + 1.0
    )
    assert (
        _extrair_contador_prometheus(
            depois,
            'enem_api_input_categorical_total{feature="TP_ENSINO_COD",value="1"}',
        )
        == ensino_antes + 1.0
    )
    assert (
        _extrair_contador_prometheus(
            depois,
            'enem_api_input_categorical_total{feature="TP_COR_RACA",value="3"}',
        )
        == raca_antes + 1.0
    )
    assert (
        _extrair_contador_prometheus(
            depois,
            'enem_api_input_categorical_total{feature="TP_ESCOLA",value="2"}',
        )
        == escola_antes + 1.0
    )


def test_cloudwatch_emf_desabilitado_por_padrao_e_emite_json_quando_ativo(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Valida emissão CloudWatch EMF multi-task opt-in sem impactar modo local."""
    monkeypatch.delenv("ENABLE_CLOUDWATCH_EMF", raising=False)
    _ = capsys.readouterr()
    assert client.post("/predict", json=_payload_concluinte()).status_code == 200
    out_desligado = capsys.readouterr().out
    assert '"_aws"' not in out_desligado

    monkeypatch.setenv("ENABLE_CLOUDWATCH_EMF", "true")
    assert client.post("/predict", json=_payload_concluinte()).status_code == 200
    assert client.post("/predict", json=_payload_concluinte(NU_ANO=2023)).status_code == 422

    linhas = [ln for ln in capsys.readouterr().out.splitlines() if '"_aws"' in ln]
    eventos = [json.loads(ln) for ln in linhas]
    assert len(eventos) >= 4

    inferencia = next(ev for ev in eventos if "PredictionsCount" in ev)
    assert inferencia["_aws"]["CloudWatchMetrics"][0]["Namespace"] == "ENEM/EquidadeAPI"
    assert inferencia["_aws"]["CloudWatchMetrics"][0]["Dimensions"] == [["Service", "Environment"]]
    assert inferencia["PredictionsCount"] == 1
    assert inferencia["Service"] == "enem-equidade-api"

    validacao_422 = next(ev for ev in eventos if "ValidationErrors422" in ev)
    assert validacao_422["ValidationErrors422"] == 1
    assert validacao_422["ErrorType"] == "extra_forbidden"


def test_hardening_borda_auth_metrics_docs_e_rate_limit(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valida controles opcionais de borda: 401 auth, 403 /metrics, 404 /docs e 429 rate limit."""
    reset_rate_limit_state()
    try:
        # 1. Bloqueio de /metrics e /docs quando configurados (preservando scrape interno com token)
        monkeypatch.setenv("DISABLE_PUBLIC_METRICS", "true")
        assert client.get("/metrics").status_code == 403
        monkeypatch.setenv("METRICS_SCRAPE_TOKEN", "prom-scrape-interno")
        assert client.get("/metrics").status_code == 403
        assert (
            client.get(
                "/metrics",
                headers={"Authorization": "Bearer prom-scrape-interno"},
            ).status_code
            == 200
        )
        monkeypatch.delenv("METRICS_SCRAPE_TOKEN", raising=False)
        monkeypatch.delenv("DISABLE_PUBLIC_METRICS", raising=False)

        monkeypatch.setenv("EXPOSE_PUBLIC_DOCS", "false")
        assert client.get("/docs").status_code == 404
        assert client.get("/", follow_redirects=False).status_code == 404
        monkeypatch.delenv("EXPOSE_PUBLIC_DOCS", raising=False)

        # 2. Autenticação por API_AUTH_TOKEN mantendo /health aberto ao ALB
        monkeypatch.setenv("API_AUTH_TOKEN", "segredo-banca-tcc")
        assert client.get("/health").status_code == 200
        assert client.post("/predict", json=_payload_concluinte()).status_code == 401
        assert (
            client.post(
                "/predict",
                json=_payload_concluinte(),
                headers={"X-API-Key": "token-invalido"},
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/predict",
                json=_payload_concluinte(),
                headers={"X-API-Key": "segredo-banca-tcc"},
            ).status_code
            == 200
        )
        assert (
            client.get(
                "/info",
                headers={"Authorization": "Bearer segredo-banca-tcc"},
            ).status_code
            == 200
        )
        monkeypatch.delenv("API_AUTH_TOKEN", raising=False)

        # 3. Rate limit por IP com janela deslizante
        monkeypatch.setenv("RATE_LIMIT_RPM", "2")
        assert (
            client.post(
                "/predict",
                json=_payload_concluinte(),
                headers={"X-Forwarded-For": "198.51.100.10"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/predict",
                json=_payload_concluinte(),
                headers={"X-Forwarded-For": "198.51.100.10"},
            ).status_code
            == 200
        )
        resp_429 = client.post(
            "/predict",
            json=_payload_concluinte(),
            headers={"X-Forwarded-For": "198.51.100.10"},
        )
        assert resp_429.status_code == 429
        assert resp_429.headers.get("retry-after") == "60"

        # Outro IP não é bloqueado
        assert (
            client.post(
                "/predict",
                json=_payload_concluinte(),
                headers={"X-Forwarded-For": "198.51.100.11"},
            ).status_code
            == 200
        )
    finally:
        reset_rate_limit_state()


def test_batch_limite_concorrencia_retorna_503_sem_vazar_slot(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Garante backpressure 503 quando lotes concorrentes excedem BATCH_MAX_CONCURRENT_REQUESTS."""
    monkeypatch.setenv("BATCH_MAX_CONCURRENT_REQUESTS", "1")
    manager = ModelManager.get_instance()
    original_predict_batch = manager.predict_batch
    respostas_concorrentes: list[int] = []
    retry_headers: list[str] = []

    def _predict_batch_com_concorrencia(candidatos: list[Any]) -> list[float]:
        # Dispara segunda requisição enquanto a primeira ainda ocupa o único slot
        if not respostas_concorrentes:
            resp_dup = client.post("/predict/batch", json={"candidatos": [_payload_concluinte()]})
            respostas_concorrentes.append(resp_dup.status_code)
            retry_headers.append(resp_dup.headers.get("retry-after", ""))
        return original_predict_batch(candidatos)

    monkeypatch.setattr(manager, "predict_batch", _predict_batch_com_concorrencia)

    resp_ok = client.post("/predict/batch", json={"candidatos": [_payload_concluinte()]})
    assert resp_ok.status_code == 200
    assert respostas_concorrentes == [503]
    assert retry_headers == ["2"]

    # Após concluir, o slot deve ter sido liberado normalmente
    resp_pos = client.post("/predict/batch", json={"candidatos": [_payload_concluinte()]})
    assert resp_pos.status_code == 200
