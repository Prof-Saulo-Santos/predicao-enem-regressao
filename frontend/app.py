"""Cliente web Streamlit isolado para consultas à API ENEM Equidade C5 (local ou AWS)."""

import os
import random
from pathlib import Path
from typing import Any, Dict, List

import httpx
import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv

FRONTEND_DIR = Path(__file__).resolve().parent
load_dotenv(FRONTEND_DIR / ".env")

DEFAULT_HF_RAG_SPACE_URL = "https://huggingface.co/spaces/Prof-Saulo-Santos/agente-tcc-enem-equidade-c5"
HF_RAG_SPACE_URL = os.getenv("HF_RAG_SPACE_URL", "").strip() or DEFAULT_HF_RAG_SPACE_URL
KB_PATH = FRONTEND_DIR / "knowledge_base" / "tcc_enem_equidade_c5_completo.md"

st.set_page_config(
    page_title="ENEM Equidade C5 — Cliente Previsão TARGET_M4",
    page_icon="🎓",
    layout="wide",
)

ROTULOS_Q024 = {
    0: "0 — Não possui computador",
    1: "1 — 1 computador no domicílio",
    2: "2 — 2 computadores",
    3: "3 — 3 computadores",
    4: "4 — 4 ou mais computadores",
}

ROTULOS_Q002 = {
    0: "0 — Nunca estudou",
    1: "1 — Não completou a 4ª série/5º ano",
    2: "2 — Completou a 4ª série/5º ano, mas não o Fundamental",
    3: "3 — Completou o Fundamental, mas não o Ensino Médio",
    4: "4 — Completou o Ensino Médio, mas não a Faculdade",
    5: "5 — Completou a Faculdade, mas não a Pós-graduação",
    6: "6 — Completou a Pós-graduação",
    7: "7 — Não sei informar",
}

ROTULOS_COR_RACA = {
    0: "0 — Não declarado",
    1: "1 — Branca",
    2: "2 — Preta",
    3: "3 — Parda",
    4: "4 — Amarela",
    5: "5 — Indígena",
    6: "6 — Não dispõe da informação",
}

# No Notebook 02/03/06, TP_ENSINO_COD segue o contrato nominal oficial:
# 1 = Regular, 2 = Educação Especial, 0 = Modalidade Não Informada, -9 = Egresso.
ROTULOS_TP_ENSINO_OFICIAL = {
    1: "1 — Concluinte: Ensino Regular",
    2: "2 — Concluinte: Educação Especial",
    0: "0 — Concluinte: Modalidade Não Informada (NaN)",
    -9: "-9 — Já Concluiu (Egresso)",
}

ROTULOS_TP_ESCOLA = {
    1: "1 — Não Respondeu / Egresso",
    2: "2 — Escola Pública",
    3: "3 — Escola Privada",
}

ROTULOS_TP_LINGUA = {
    0: "0 — Inglês",
    1: "1 — Espanhol",
}


def _limpar_url(url: str) -> str:
    """Normaliza a URL base da API garantindo esquema HTTP/HTTPS válido."""
    limpa = url.strip().rstrip("/")
    if not limpa:
        return ""
    if not limpa.startswith(("http://", "https://")):
        esquema = "http://" if limpa.startswith(("localhost", "127.0.0.1")) else "https://"
        return f"{esquema}{limpa}"
    return limpa


def _requisitar(
    method: str,
    api_url: str,
    path: str,
    timeout: float,
    payload: Dict[str, Any] | None = None,
    api_token: str = "",
) -> tuple[int, Any]:
    url = f"{_limpar_url(api_url)}{path}"
    headers = {"X-API-Key": api_token.strip()} if api_token.strip() else None
    with httpx.Client(timeout=timeout) as client:
        resp = client.request(method=method, url=url, json=payload, headers=headers)
    try:
        data = resp.json()
    except Exception:
        data = {"raw": resp.text}
    return resp.status_code, data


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


def _gerar_lote_sintetico_c5(n: int) -> List[Dict[str, Any]]:
    """Gera amostra sintética diversa respeitando rigorosamente as invariantes 1A do C5."""
    rng = random.Random(42 + n)
    amostra: List[Dict[str, Any]] = []
    for _ in range(n):
        tp_ensino = rng.choices([1, -9, 0, 2], weights=[0.42, 0.48, 0.08, 0.02], k=1)[0]
        if tp_ensino == -9:
            tp_escola = 1
            tp_ano_concluiu = rng.randint(0, 14)
        else:
            tp_escola = rng.choices([2, 3], weights=[0.78, 0.22], k=1)[0]
            tp_ano_concluiu = 0

        if tp_escola == 3:
            renda = round(rng.uniform(2.0, 18.0), 2)
            q024 = rng.choices([1, 2, 3, 4], weights=[0.45, 0.30, 0.15, 0.10], k=1)[0]
            q002 = rng.choices([4, 5, 6], weights=[0.30, 0.40, 0.30], k=1)[0]
            lingua = rng.choices([0, 1], weights=[0.80, 0.20], k=1)[0]
        else:
            renda = round(rng.uniform(0.1, 4.5), 2)
            q024 = rng.choices([0, 1, 2], weights=[0.45, 0.45, 0.10], k=1)[0]
            q002 = rng.choices([1, 2, 3, 4, 5], weights=[0.15, 0.20, 0.20, 0.35, 0.10], k=1)[0]
            lingua = rng.choices([0, 1], weights=[0.52, 0.48], k=1)[0]

        amostra.append(
            {
                "RENDA_PER_CAPITA": min(renda, 25.0),
                "Q024": q024,
                "TP_ANO_CONCLUIU": tp_ano_concluiu,
                "TP_LINGUA": lingua,
                "TP_COR_RACA": rng.choices([0, 1, 2, 3, 4, 5], weights=[0.02, 0.40, 0.14, 0.41, 0.02, 0.01], k=1)[0],
                "Q002": q002,
                "TP_ENSINO_COD": tp_ensino,
                "TP_ESCOLA": tp_escola,
            }
        )
    return amostra


def main() -> None:
    st.title("🎓 Predição de Desempenho & Equidade no ENEM (`TARGET_M4` — Modelo C5)")
    st.caption(
        "Cliente web independente do projeto de ML. Conecta via HTTP/HTTPS à API FastAPI "
        "(ambiente local Docker/Uvicorn ou nuvem AWS ECS Express Mode)."
    )

    with st.sidebar:
        st.header("🔌 Conexão com a API")
        default_url = _limpar_url(os.getenv("API_URL", "")) or "http://localhost:8000"
        api_url = st.text_input(
            "URL base da API FastAPI",
            value=default_url,
            help="Use http://localhost:8000 localmente ou https://<seu-servico>.ecs.us-east-1.on.aws na AWS.",
        )
        default_token = os.getenv("API_AUTH_TOKEN", "").strip()
        api_token = st.text_input(
            "Token / API Key (opcional)",
            value=default_token,
            type="password",
            help="Preencha apenas se a API estiver protegida com API_AUTH_TOKEN.",
        )
        default_timeout = int(os.getenv("API_TIMEOUT_SECONDS", "15"))
        timeout = float(st.slider("Timeout HTTP (s)", min_value=5, max_value=60, value=default_timeout))

        if st.button("🩺 Verificar Saúde da API (/health)", width="stretch"):
            try:
                status_code, data = _requisitar("GET", api_url, "/health", timeout, api_token=api_token)
                if status_code == 200 and data.get("status") == "healthy":
                    st.success(f"API Saudável (HTTP {status_code})")
                else:
                    st.warning(f"Status HTTP {status_code}: {data}")
                st.json(data)
            except Exception as exc:
                st.error(f"Falha ao conectar em `{_limpar_url(api_url)}`: {exc}")

        st.divider()
        st.header("🤖 Assistente RAG do TCC (Hugging Face)")
        st.link_button(
            "🔗 Abrir RAG/LLM no Hugging Face",
            url=HF_RAG_SPACE_URL,
            help=f"Abre em nova aba o Space oficial do projeto C5: {HF_RAG_SPACE_URL}",
            width="stretch",
        )
        st.caption("Space C5: `Prof-Saulo-Santos/agente-tcc-enem-equidade-c5`")

        kb_bytes = KB_PATH.read_bytes() if KB_PATH.exists() else None
        if kb_bytes is not None:
            st.download_button(
                "📥 Baixar Dossiê C5 (.md)",
                data=kb_bytes,
                file_name=KB_PATH.name,
                mime="text/markdown",
                key="btn_download_kb_sidebar",
                width="stretch",
                help="Arquivo consolidado (C5 / 2020–2023 / TreeSHAP / Seção 9) usado pelo agente RAG.",
            )

        st.divider()
        st.markdown(
            "**Contrato C5 (8 features):** `RENDA_PER_CAPITA`, `Q024`, `TP_ANO_CONCLUIU`, "
            "`TP_LINGUA`, `TP_COR_RACA`, `Q002`, `TP_ENSINO_COD`, `TP_ESCOLA`."
        )

    tab_simulador, tab_lote, tab_governanca, tab_rag = st.tabs(
        [
            "🎯 Simulador Individual & Equidade",
            "🎲 Lote & Drift de Equidade",
            "🛡️ Governança (/info) & Guardrails 422",
            "📚 Dossiê do TCC & Acesso ao RAG",
        ]
    )

    with tab_simulador:
        st.subheader("Perfil Socioeconômico e Educacional do Candidato (C5)")
        col1, col2, col3 = st.columns(3)

        with col1:
            renda_per_capita = st.number_input(
                "Renda per capita (`RENDA_PER_CAPITA` em SM/morador)",
                min_value=0.0,
                max_value=25.0,
                value=1.5,
                step=0.25,
            )
            q024 = st.selectbox(
                "Posse de computador (`Q024`)",
                options=list(ROTULOS_Q024.keys()),
                index=1,
                format_func=lambda k: ROTULOS_Q024[k],
            )
            q002 = st.selectbox(
                "Escolaridade materna (`Q002`)",
                options=list(ROTULOS_Q002.keys()),
                index=4,
                format_func=lambda k: ROTULOS_Q002[k],
            )

        with col2:
            tp_ensino_cod = st.selectbox(
                "Modalidade / Situação de Ensino (`TP_ENSINO_COD`)",
                options=[1, 2, 0, -9],
                index=0,
                format_func=lambda k: ROTULOS_TP_ENSINO_OFICIAL[k],
            )
            if tp_ensino_cod == -9:
                tp_escola = st.selectbox(
                    "Dependência Administrativa (`TP_ESCOLA`)",
                    options=[1],
                    index=0,
                    format_func=lambda k: ROTULOS_TP_ESCOLA[k],
                    help="Regra 1A: Egresso (TP_ENSINO_COD=-9) exige TP_ESCOLA=1.",
                )
                tp_ano_concluiu = st.slider(
                    "Anos desde a conclusão (`TP_ANO_CONCLUIU`)",
                    min_value=0,
                    max_value=14,
                    value=3,
                )
            else:
                tp_escola = st.selectbox(
                    "Dependência Administrativa (`TP_ESCOLA`)",
                    options=[2, 3],
                    index=0,
                    format_func=lambda k: ROTULOS_TP_ESCOLA[k],
                    help="Regra 1A: Concluintes pertencem exclusivamente à rede Pública (2) ou Privada (3).",
                )
                tp_ano_concluiu = st.selectbox(
                    "Anos desde a conclusão (`TP_ANO_CONCLUIU`)",
                    options=[0],
                    index=0,
                    help="Regra 1A: Concluintes possuem TP_ANO_CONCLUIU=0.",
                )

        with col3:
            tp_cor_raca = st.selectbox(
                "Cor / Raça declarada (`TP_COR_RACA`)",
                options=list(ROTULOS_COR_RACA.keys()),
                index=3,
                format_func=lambda k: ROTULOS_COR_RACA[k],
            )
            tp_lingua = st.selectbox(
                "Língua Estrangeira (`TP_LINGUA`)",
                options=list(ROTULOS_TP_LINGUA.keys()),
                index=0,
                format_func=lambda k: ROTULOS_TP_LINGUA[k],
            )

        payload_unico = {
            "RENDA_PER_CAPITA": float(renda_per_capita),
            "Q024": int(q024),
            "TP_ANO_CONCLUIU": int(tp_ano_concluiu),
            "TP_LINGUA": int(tp_lingua),
            "TP_COR_RACA": int(tp_cor_raca),
            "Q002": int(q002),
            "TP_ENSINO_COD": int(tp_ensino_cod),
            "TP_ESCOLA": int(tp_escola),
        }

        if st.button("🔍 Consultar 1 Aluno (/predict)", type="primary", width="stretch"):
            try:
                code, res = _requisitar(
                    "POST",
                    api_url,
                    "/predict",
                    timeout,
                    payload_unico,
                    api_token=api_token,
                )
                if code == 200:
                    nota = float(res["target_m4"])
                    c_a, c_b, c_c = st.columns(3)
                    c_a.metric("Nota Média TRI Prevista (`TARGET_M4`)", f"{nota:.2f} pts")
                    c_b.metric("Modelo Ativo", str(res.get("modelo", "")))
                    c_c.metric("Modalidade / Rede", f"Ensino={tp_ensino_cod} | Escola={tp_escola}")

                    if tp_ensino_cod in (0, 1, 2):
                        p_pub = {**payload_unico, "TP_ESCOLA": 2}
                        p_priv = {**payload_unico, "TP_ESCOLA": 3}
                        b_code, b_res = _requisitar(
                            "POST",
                            api_url,
                            "/predict/batch",
                            timeout,
                            {"candidatos": [p_pub, p_priv]},
                            api_token=api_token,
                        )
                        if b_code == 200:
                            n_pub, n_priv = b_res["predicoes"]
                            delta = n_priv - n_pub
                            st.info(
                                f"📊 **Contrafactual Ceteris Paribus de Rede Escolar (C5):** "
                                f"Pública = **{n_pub:.2f} pts** vs. Privada = **{n_priv:.2f} pts** "
                                f"(Diferencial = **{delta:+.2f} pts** mantendo todas as demais características fixas)."
                            )
                else:
                    st.error(f"Erro HTTP {code}: {res}")
            except Exception as exc:
                st.error(f"Falha na requisição: {exc}")

    with tab_lote:
        st.subheader("Simulação em Lote & Observabilidade em Tempo Real (`/predict/batch`)")
        n_lote = st.slider(
            "Quantidade de candidatos sintéticos no lote (respeitando regras 1A)",
            min_value=10,
            max_value=500,
            value=100,
            step=10,
        )
        if st.button("🎲 Gerar e Consultar N Alunos Aleatórios", type="primary", width="stretch"):
            candidatos = _gerar_lote_sintetico_c5(n_lote)
            try:
                code, res = _requisitar(
                    "POST",
                    api_url,
                    "/predict/batch",
                    timeout,
                    {"candidatos": candidatos},
                    api_token=api_token,
                )
                if code == 200:
                    df_lote = pd.DataFrame(candidatos)
                    df_lote["TARGET_M4_PREVISTO"] = res["predicoes"]
                    df_lote["MODALIDADE"] = df_lote["TP_ENSINO_COD"].map(ROTULOS_TP_ENSINO_OFICIAL)
                    df_lote["REDE"] = df_lote["TP_ESCOLA"].map(ROTULOS_TP_ESCOLA)
                    df_lote["COR_RACA"] = df_lote["TP_COR_RACA"].map(ROTULOS_COR_RACA)

                    m1, m2, m3 = st.columns(3)
                    m1.metric("Candidatos Escorados", res["total_candidatos"])
                    m2.metric("Latência Pura do Lote", f"{res['tempo_inferencia_ms']:.2f} ms")
                    m3.metric("Média TRI do Lote", f"{df_lote['TARGET_M4_PREVISTO'].mean():.2f} pts")

                    g1, g2 = st.columns(2)
                    with g1:
                        fig_rede = px.box(
                            df_lote,
                            x="REDE",
                            y="TARGET_M4_PREVISTO",
                            color="REDE",
                            title="Distribuição Prevista por Rede Escolar (TP_ESCOLA)",
                        )
                        st.plotly_chart(fig_rede, width="stretch")
                    with g2:
                        fig_ensino = px.box(
                            df_lote,
                            x="MODALIDADE",
                            y="TARGET_M4_PREVISTO",
                            color="MODALIDADE",
                            title="Distribuição Prevista por Modalidade (TP_ENSINO_COD)",
                        )
                        st.plotly_chart(fig_ensino, width="stretch")

                    st.dataframe(df_lote.head(25), width="stretch")
                else:
                    st.error(f"Erro HTTP {code}: {res}")
            except Exception as exc:
                st.error(f"Falha ao enviar lote: {exc}")

    with tab_governanca:
        st.subheader("Metadados de Governança & Model Card (`GET /info`)")
        if st.button("🔄 Atualizar Dados de Governança da API", width="stretch"):
            try:
                code, info = _requisitar("GET", api_url, "/info", timeout, api_token=api_token)
                if code == 200:
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Cenário Campeão", info["cenario_aprovado"])
                    c2.metric("População Censo 2020–2023", f"{info['n_total_censo']:,}")
                    c3.metric("Holdout Estratificado", f"{info['n_holdout_cego']:,}")

                    st.code(f"SHA-256 enem.pkl: {info['sha256_enem_pkl']}\nMLflow Run ID: {info['mlflow_run_id_campeao']}")
                    metricas = info.get("metricas_oficiais", {})
                    if "comparativo_todos_6_cenarios" in metricas:
                        st.markdown("**Benchmark Completo dos 6 Cenários Experimentais (NB06):**")
                        st.dataframe(pd.DataFrame(metricas["comparativo_todos_6_cenarios"]), width="stretch")
                else:
                    st.error(f"Erro HTTP {code}: {info}")
            except Exception as exc:
                st.error(f"Falha ao consultar /info: {exc}")

        st.divider()
        st.subheader("Testes de Blindagem em Produção (`HTTP 422` & Alerta Prometheus/Grafana)")
        b1, b2 = st.columns(2)
        base_ok = {
            "RENDA_PER_CAPITA": 1.5,
            "Q024": 1,
            "TP_ANO_CONCLUIU": 0,
            "TP_LINGUA": 0,
            "TP_COR_RACA": 3,
            "Q002": 4,
            "TP_ENSINO_COD": 1,
            "TP_ESCOLA": 2,
        }
        with b1:
            if st.button("🚫 Testar Bloqueio Anti-Leakage (NU_ANO=2023)", width="stretch"):
                try:
                    code, err = _requisitar(
                        "POST",
                        api_url,
                        "/predict",
                        timeout,
                        {**base_ok, "NU_ANO": 2023},
                        api_token=api_token,
                    )
                    st.warning(f"Status retornado: HTTP {code} (esperado 422)")
                    st.json(err)
                except Exception as exc:
                    st.error(f"Erro na chamada: {exc}")
        with b2:
            if st.button("⚖️ Testar Inconsistência Cruzada 1A (-9 com TP_ESCOLA=3)", width="stretch"):
                try:
                    code, err = _requisitar(
                        "POST",
                        api_url,
                        "/predict",
                        timeout,
                        {**base_ok, "TP_ENSINO_COD": -9, "TP_ESCOLA": 3},
                        api_token=api_token,
                    )
                    st.warning(f"Status retornado: HTTP {code} (esperado 422)")
                    st.json(err)
                except Exception as exc:
                    st.error(f"Erro na chamada: {exc}")

    with tab_rag:
        st.subheader("📚 Base de Conhecimento Unificada (C5) & Assistente RAG Externo")
        st.write(
            "Conforme a arquitetura desacoplada do projeto, o agente RAG/LLM permanece hospedado "
            "no **Hugging Face Spaces** (`hf_rag_space/`), mantendo este cliente Streamlit enxuto "
            "e independente da API de inferência do XGBoost."
        )

        c_link, c_warm, c_dl = st.columns(3)
        with c_link:
            st.link_button(
                "🚀 Acessar Assistente RAG/LLM no Hugging Face",
                url=HF_RAG_SPACE_URL,
                type="primary",
                help=f"Abre em nova aba o Space oficial do projeto C5: {HF_RAG_SPACE_URL}",
                width="stretch",
            )
            st.caption(f"URL configurada: `{HF_RAG_SPACE_URL}`")
        with c_warm:
            if st.button(
                "⚡ Verificar / Aquecer Space RAG",
                key="btn_check_hf_rag",
                width="stretch",
                help="Dispara GET rápido para despertar o Space antes da consulta.",
            ):
                ok_space, code_space, msg_space = _verificar_space_rag(HF_RAG_SPACE_URL)
                if ok_space:
                    st.success(f"HTTP {code_space}: {msg_space}")
                else:
                    st.warning(msg_space)
        with c_dl:
            if kb_bytes is not None:
                st.download_button(
                    f"📥 Baixar `{KB_PATH.name}` para o RAG",
                    data=kb_bytes,
                    file_name=KB_PATH.name,
                    mime="text/markdown",
                    key="btn_download_kb_tab",
                    width="stretch",
                )

        st.info(
            "Degradação graciosa: o Hugging Face Spaces gratuito pode hibernar após inatividade "
            "(cold start). Mesmo que o agente RAG esteja indisponível, o simulador e a API C5 "
            "na AWS continuam 100% operacionais."
        )

        if KB_PATH.exists():
            kb_text = KB_PATH.read_text(encoding="utf-8")
            with st.expander(f"📖 Pré-visualizar `frontend/knowledge_base/{KB_PATH.name}`"):
                st.markdown(kb_text)


if __name__ == "__main__":
    main()
