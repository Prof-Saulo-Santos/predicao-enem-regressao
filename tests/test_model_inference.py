"""Suíte de testes de paridade XGBoost C5 (2A), equidade sociológica, SLA e stack 2A."""

import hashlib
import json
import re
import time
import tracemalloc
from pathlib import Path
from typing import Any, Dict, List

import joblib
import numpy as np
import pandas as pd
import pytest
import yaml

from src.api.model_loader import ModelManager
from src.api.schemas import CandidatoInput

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODEL_PATH = PROJECT_ROOT / "models" / "enem.pkl"
MODEL_CARD_PATH = PROJECT_ROOT / "models" / "enem_model_card.json"
PROMETHEUS_YML_PATH = PROJECT_ROOT / "monitoring" / "prometheus" / "prometheus.yml"
GRAFANA_DATASOURCE_PATH = (
    PROJECT_ROOT / "monitoring" / "grafana" / "provisioning" / "datasources" / "datasource.yml"
)
GRAFANA_DASHBOARD_YML_PATH = (
    PROJECT_ROOT / "monitoring" / "grafana" / "provisioning" / "dashboards" / "dashboard.yml"
)
GRAFANA_DASHBOARD_JSON_PATH = (
    PROJECT_ROOT
    / "monitoring"
    / "grafana"
    / "provisioning"
    / "dashboards"
    / "enem_api_observability.json"
)
METRICS_PY_PATH = PROJECT_ROOT / "src" / "api" / "metrics.py"


def _sha256_arquivo(caminho: Path) -> str:
    """Calcula SHA-256 em fluxo para validar integridade do modelo serializado."""
    digest = hashlib.sha256()
    with caminho.open("rb") as fh:
        for bloco in iter(lambda: fh.read(1 << 20), b""):
            digest.update(bloco)
    return digest.hexdigest()


def _construir_candidato(**overrides: Any) -> CandidatoInput:
    """Retorna instância tipada válida de CandidatoInput para testes de inferência."""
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
    return CandidatoInput(**base)


def test_artefato_enem_pkl_existe_e_sha256_confere_com_model_card() -> None:
    """Assegura que models/enem.pkl e o Model Card compartilham o mesmo hash SHA-256."""
    assert MODEL_PATH.is_file()
    assert MODEL_CARD_PATH.is_file()
    model_card = json.loads(MODEL_CARD_PATH.read_text(encoding="utf-8"))
    assert _sha256_arquivo(MODEL_PATH) == model_card["sha256_enem_pkl"]


def test_model_manager_bloqueia_artefato_adulterado_antes_de_joblib_load(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Garante que artefato adulterado falha no SHA-256 antes de executar pickle/joblib."""
    artefato_adulterado = tmp_path / "enem_adulterado.pkl"
    artefato_adulterado.write_bytes(b"conteudo-malicioso-ou-corrompido")

    chamou_joblib = False

    def _forbid_joblib_load(_path: Any) -> Any:
        nonlocal chamou_joblib
        chamou_joblib = True
        raise AssertionError("joblib.load não deve ser executado antes da validação SHA-256.")

    monkeypatch.setattr(joblib, "load", _forbid_joblib_load)

    isolated_manager = ModelManager(
        model_path=str(artefato_adulterado),
        model_card_path=str(MODEL_CARD_PATH),
    )
    with pytest.raises(ValueError, match="Falha de integridade SHA-256"):
        isolated_manager.load()

    assert not chamou_joblib
    assert not isolated_manager.is_loaded()
    assert isolated_manager.sha256 == ""


def test_model_manager_falha_fechado_sem_hash_de_referencia(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Recusa carregamento se não houver Model Card nem EXPECTED_MODEL_SHA256."""
    monkeypatch.delenv("EXPECTED_MODEL_SHA256", raising=False)
    monkeypatch.setattr(
        joblib,
        "load",
        lambda _p: (_ for _ in ()).throw(AssertionError("Não deveria desserializar sem hash.")),
    )

    isolated_manager = ModelManager(
        model_path=str(MODEL_PATH),
        model_card_path=str(tmp_path / "card_inexistente.json"),
    )
    with pytest.raises(ValueError, match="Nenhum hash SHA-256 de referência"):
        isolated_manager.load()

    assert not isolated_manager.is_loaded()


def test_model_manager_suporta_ubj_nativo_com_paridade_estrita() -> None:
    """Valida carregamento seguro do formato nativo .ubj com paridade exata contra .pkl."""
    ubj_path = PROJECT_ROOT / "models" / "enem_xgboost.ubj"
    assert ubj_path.is_file()
    ubj_sha = _sha256_arquivo(ubj_path)

    pkl_manager = ModelManager(
        model_path=str(MODEL_PATH),
        model_card_path=str(MODEL_CARD_PATH),
    )
    pkl_manager.load()

    ubj_manager = ModelManager(
        model_path=str(ubj_path),
        model_card_path=str(MODEL_CARD_PATH),
        expected_sha256=ubj_sha,
    )
    ubj_manager.load()

    candidato = _construir_candidato(TP_ENSINO_COD=1, TP_ESCOLA=2)
    assert ubj_manager.is_loaded()
    assert ubj_manager.sha256 == ubj_sha
    assert ubj_manager.predict_single(candidato) == pkl_manager.predict_single(candidato)


def test_xgboost_usa_categorical_nativo_2a_e_oito_features_c5() -> None:
    """Verifica a assinatura nativa Categorical não-ordenada (2A) no booster XGBoost C5."""
    manager = ModelManager.get_instance()
    if not manager.is_loaded():
        manager.load()

    esperadas = [
        "RENDA_PER_CAPITA",
        "Q024",
        "TP_ANO_CONCLUIU",
        "TP_LINGUA",
        "TP_COR_RACA",
        "Q002",
        "TP_ENSINO_COD",
        "TP_ESCOLA",
    ]
    assert list(manager.model.feature_names_in_) == esperadas
    assert manager.model.get_booster().feature_types == [
        "float",
        "int",
        "int",
        "c",
        "c",
        "int",
        "c",
        "c",
    ]

    df_prep = manager._preparar_dataframe(
        [
            _construir_candidato(TP_ENSINO_COD=1, TP_ESCOLA=2),
            _construir_candidato(TP_ENSINO_COD=-9, TP_ESCOLA=1, TP_ANO_CONCLUIU=4),
        ]
    )
    assert list(df_prep.columns) == esperadas
    for col, cats_esperadas in manager.categorias_nominais.items():
        dtype = df_prep[col].dtype
        assert isinstance(dtype, pd.CategoricalDtype)
        assert dtype.ordered is False
        assert list(dtype.categories) == cats_esperadas


def test_paridade_matematica_estrita_model_manager_vs_raw_joblib() -> None:
    """Comprova zero discrepância numérica entre ModelManager e joblib.load direto."""
    model_card = json.loads(MODEL_CARD_PATH.read_text(encoding="utf-8"))
    raw_model = joblib.load(MODEL_PATH)
    manager = ModelManager.get_instance()
    if not manager.is_loaded():
        manager.load()

    candidatos: List[CandidatoInput] = [
        _construir_candidato(
            RENDA_PER_CAPITA=0.25,
            Q024=0,
            Q002=1,
            TP_COR_RACA=0,
            TP_LINGUA=1,
            TP_ENSINO_COD=0,
            TP_ESCOLA=2,
        ),
        _construir_candidato(
            RENDA_PER_CAPITA=1.0,
            Q024=1,
            Q002=3,
            TP_COR_RACA=1,
            TP_LINGUA=0,
            TP_ENSINO_COD=1,
            TP_ESCOLA=2,
        ),
        _construir_candidato(
            RENDA_PER_CAPITA=3.5,
            Q024=2,
            Q002=5,
            TP_COR_RACA=2,
            TP_LINGUA=0,
            TP_ENSINO_COD=2,
            TP_ESCOLA=3,
        ),
        _construir_candidato(
            RENDA_PER_CAPITA=10.0,
            Q024=4,
            Q002=7,
            TP_COR_RACA=4,
            TP_LINGUA=0,
            TP_ENSINO_COD=1,
            TP_ESCOLA=3,
        ),
        _construir_candidato(
            RENDA_PER_CAPITA=2.0,
            Q024=1,
            Q002=4,
            TP_ANO_CONCLUIU=6,
            TP_COR_RACA=5,
            TP_LINGUA=1,
            TP_ENSINO_COD=-9,
            TP_ESCOLA=1,
        ),
        _construir_candidato(
            RENDA_PER_CAPITA=5.0,
            Q024=3,
            Q002=6,
            TP_ANO_CONCLUIU=12,
            TP_COR_RACA=6,
            TP_LINGUA=0,
            TP_ENSINO_COD=-9,
            TP_ESCOLA=1,
        ),
    ]

    contrato_api = model_card["contrato_inferencia_api"]
    features_ordenadas: List[str] = contrato_api["features_ordenadas"]
    categorias_nominais: Dict[str, List[int]] = contrato_api["categorias_nominais"]

    df_manual = pd.DataFrame([c.model_dump() for c in candidatos])[features_ordenadas]
    df_manual["RENDA_PER_CAPITA"] = df_manual["RENDA_PER_CAPITA"].astype("float32")
    for col_ord in ("Q024", "TP_ANO_CONCLUIU", "Q002"):
        df_manual[col_ord] = df_manual[col_ord].astype("int8")
    for col_cat, cats in categorias_nominais.items():
        df_manual[col_cat] = pd.Categorical(
            df_manual[col_cat],
            categories=cats,
            ordered=False,
        )

    preds_raw = [round(float(v), 2) for v in raw_model.predict(df_manual)]
    preds_api = manager.predict_batch(candidatos)

    assert preds_api == preds_raw
    assert np.allclose(preds_api, preds_raw, atol=0.0, rtol=0.0)


def test_direcionalidade_sociologica_bourdieu_e_equidade_c5() -> None:
    """Verifica monotonicidade substantiva em renda, rede escolar, modalidade e idioma."""
    manager = ModelManager.get_instance()
    if not manager.is_loaded():
        manager.load()

    publica_regular = _construir_candidato(TP_ENSINO_COD=1, TP_ESCOLA=2)
    privada_regular = _construir_candidato(TP_ENSINO_COD=1, TP_ESCOLA=3)
    publica_especial = _construir_candidato(TP_ENSINO_COD=0, TP_ESCOLA=2)
    alta_renda_bourdieu = _construir_candidato(RENDA_PER_CAPITA=8.0, Q024=4, Q002=7)
    baixa_renda_bourdieu = _construir_candidato(RENDA_PER_CAPITA=0.5, Q024=0, Q002=1)
    lingua_ingles = _construir_candidato(TP_LINGUA=0)
    lingua_espanhol = _construir_candidato(TP_LINGUA=1)

    (
        nota_pub,
        nota_priv,
        nota_esp,
        nota_alta,
        nota_baixa,
        nota_ing,
        nota_esp_ling,
    ) = manager.predict_batch(
        [
            publica_regular,
            privada_regular,
            publica_especial,
            alta_renda_bourdieu,
            baixa_renda_bourdieu,
            lingua_ingles,
            lingua_espanhol,
        ]
    )

    assert nota_priv > nota_pub
    assert nota_pub > nota_esp
    assert nota_alta > nota_baixa
    assert nota_ing > nota_esp_ling


def test_sla_latencia_batch_1000_candidatos_abaixo_de_500ms() -> None:
    """Valida SLA de produção: lote de 1.000 candidatos escorado em menos de 500 ms."""
    manager = ModelManager.get_instance()
    if not manager.is_loaded():
        manager.load()

    prototipos = [
        _construir_candidato(
            RENDA_PER_CAPITA=0.5 + (i % 8) * 0.75,
            Q024=i % 5,
            TP_ANO_CONCLUIU=0,
            TP_LINGUA=i % 2,
            TP_COR_RACA=i % 7,
            Q002=i % 8,
            TP_ENSINO_COD=1,
            TP_ESCOLA=2 if i % 3 else 3,
        )
        for i in range(50)
    ]
    lote_1000 = prototipos * 20

    # Aquecimento para eliminar custo pontual de alocação JIT/OpenMP
    _ = manager.predict_batch(prototipos)

    t0 = time.perf_counter()
    preds = manager.predict_batch(lote_1000)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert len(preds) == 1000
    assert all(np.isfinite(p) and 200.0 <= p <= 950.0 for p in preds)
    assert elapsed_ms < 500.0


def test_batch_10000_chunking_mantem_paridade_e_teto_de_memoria() -> None:
    """Valida chunking interno (2.000) em lote máximo (10.000) com pico de RAM contido."""
    manager = ModelManager.get_instance()
    if not manager.is_loaded():
        manager.load()

    prototipos = [
        _construir_candidato(
            RENDA_PER_CAPITA=0.5 + (i % 8) * 0.75,
            Q024=i % 5,
            TP_ANO_CONCLUIU=0,
            TP_LINGUA=i % 2,
            TP_COR_RACA=i % 7,
            Q002=i % 8,
            TP_ENSINO_COD=1,
            TP_ESCOLA=2 if i % 3 else 3,
        )
        for i in range(50)
    ]
    lote_10000 = prototipos * 200

    _ = manager.predict_batch(prototipos)

    tracemalloc.start()
    try:
        preds_chunked = manager.predict_batch(lote_10000, chunk_size=2000)
        _, peak_bytes = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    preds_unico = manager.predict_batch(lote_10000, chunk_size=10000)
    assert len(preds_chunked) == 10000
    assert preds_chunked == preds_unico
    assert peak_bytes < 64 * 1024 * 1024


def test_monitoring_stack_prometheus_e_grafana_13_paineis_consistentes() -> None:
    """Verifica Prometheus YAML e os 13 painéis Grafana 2A contra src/api/metrics.py."""
    prom_cfg = yaml.safe_load(PROMETHEUS_YML_PATH.read_text(encoding="utf-8"))
    scrape_jobs = prom_cfg["scrape_configs"]
    assert len(scrape_jobs) == 1
    assert scrape_jobs[0]["metrics_path"] == "/metrics"
    assert scrape_jobs[0]["static_configs"][0]["targets"] == ["enem-api:8000"]

    ds_cfg = yaml.safe_load(GRAFANA_DATASOURCE_PATH.read_text(encoding="utf-8"))
    assert ds_cfg["datasources"][0]["uid"] == "prometheus"
    assert ds_cfg["datasources"][0]["url"] == "http://prometheus:9090"

    dash_prov = yaml.safe_load(GRAFANA_DASHBOARD_YML_PATH.read_text(encoding="utf-8"))
    assert dash_prov["providers"][0]["options"]["path"] == "/etc/grafana/provisioning/dashboards"

    dashboard = json.loads(GRAFANA_DASHBOARD_JSON_PATH.read_text(encoding="utf-8"))
    paineis = dashboard["panels"]
    assert len(paineis) == 13
    assert [p["id"] for p in paineis] == list(range(1, 14))

    metrics_src = METRICS_PY_PATH.read_text(encoding="utf-8")
    metricas_declaradas = set(re.findall(r'"(enem_api_[a-z0-9_]+)"', metrics_src))

    promql_concatenado = "\n".join(
        target["expr"] for panel in paineis for target in panel.get("targets", [])
    )
    metricas_usadas_grafana = set(re.findall(r"enem_api_[a-z0-9_]+", promql_concatenado))

    # Sufixos _bucket, _sum e _count derivam dos Histogram declarados em metrics.py
    for usada in metricas_usadas_grafana:
        base = re.sub(r"_(bucket|sum|count)$", "", usada)
        assert base in metricas_declaradas, f"Métrica ausente em metrics.py: {usada}"

    # Confirma presença explícita dos 3 painéis de Data Drift de Equidade (Opção 2A)
    for feature_equidade in ("TP_ENSINO_COD", "TP_COR_RACA", "TP_ESCOLA"):
        assert f'feature="{feature_equidade}"' in promql_concatenado
