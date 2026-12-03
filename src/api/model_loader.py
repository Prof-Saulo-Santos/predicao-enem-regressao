"""Carregador e gerenciador de inferência do modelo do ENEM (Singleton).

Gerencia o ciclo de vida do modelo serializado `models/enem.pkl` e do contrato
de governança `models/enem_model_card.json`, mantendo paridade matemática estrita
com a tipagem nominal (Opção 2A — Categorical não ordenado) usada no Notebook 06.
"""

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import pandas as pd

from src.api.schemas import CandidatoInput

_DEFAULT_FEATURES_ORDENADAS: List[str] = [
    "RENDA_PER_CAPITA",
    "Q024",
    "TP_ANO_CONCLUIU",
    "TP_LINGUA",
    "TP_COR_RACA",
    "Q002",
    "TP_ENSINO_COD",
    "TP_ESCOLA",
]

_DEFAULT_CATEGORIAS_NOMINAIS: Dict[str, List[int]] = {
    "TP_LINGUA": [0, 1],
    "TP_COR_RACA": [0, 1, 2, 3, 4, 5, 6],
    "TP_ENSINO_COD": [-9, 0, 1, 2],
    "TP_ESCOLA": [1, 2, 3],
}


class ModelManager:
    """Singleton responsável pelo carregamento e execução de inferências."""

    _instance: Optional["ModelManager"] = None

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
        self.features_ordenadas: List[str] = list(_DEFAULT_FEATURES_ORDENADAS)
        self.categorias_nominais: Dict[str, List[int]] = {
            k: list(v) for k, v in _DEFAULT_CATEGORIAS_NOMINAIS.items()
        }

    @classmethod
    def get_instance(cls) -> "ModelManager":
        """Retorna a instância única do gerenciador de modelo."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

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

            contrato_api = self.model_card.get("contrato_inferencia_api", {})
            card_features = contrato_api.get("features_ordenadas")
            if isinstance(card_features, list) and card_features:
                self.features_ordenadas = [str(col) for col in card_features]

            card_cats = contrato_api.get("categorias_nominais")
            if isinstance(card_cats, dict) and card_cats:
                self.categorias_nominais = {
                    str(col): [int(code) for code in codes]
                    for col, codes in card_cats.items()
                }

    def is_loaded(self) -> bool:
        """Verifica se o modelo está pronto na memória."""
        return self.model is not None

    def _preparar_dataframe(self, candidatos: List[CandidatoInput]) -> pd.DataFrame:
        """Converte Pydantic models em DataFrame com tipagem exata do XGBoost (Opção 2A)."""
        dados = [c.model_dump() for c in candidatos]
        df = pd.DataFrame(dados)[self.features_ordenadas].copy()

        # Colunas numéricas/ordinais compactadas em paridade com o Notebook 06
        if "RENDA_PER_CAPITA" in df.columns:
            df["RENDA_PER_CAPITA"] = df["RENDA_PER_CAPITA"].astype("float32")
        for col_int in ("Q024", "TP_ANO_CONCLUIU", "Q002"):
            if col_int in df.columns:
                df[col_int] = df[col_int].astype("int8")

        # Colunas nominais com domínios fixos não ordenados (enable_categorical=True)
        for col_nom, cats in self.categorias_nominais.items():
            if col_nom in df.columns:
                df[col_nom] = pd.Categorical(
                    df[col_nom].to_numpy(),
                    categories=cats,
                    ordered=False,
                )

        return df

    def predict_single(self, candidato: CandidatoInput) -> float:
        """Executa a predição para um único candidato."""
        if not self.is_loaded():
            raise RuntimeError("O modelo ainda não foi carregado na memória.")

        df = self._preparar_dataframe([candidato])
        pred = self.model.predict(df)[0]
        return round(float(pred), 2)

    def predict_batch(self, candidatos: List[CandidatoInput]) -> List[float]:
        """Executa a predição vetorial para um lote de candidatos."""
        if not self.is_loaded():
            raise RuntimeError("O modelo ainda não foi carregado na memória.")

        df = self._preparar_dataframe(candidatos)
        preds = self.model.predict(df)
        return [round(float(p), 2) for p in preds]

    def get_info(self) -> Dict[str, Any]:
        """Retorna informações estruturadas de governança a partir do Model Card."""
        linhagem = self.model_card.get("linhagem_dados", {})
        return {
            "nome_artefato": str(self.model_card.get("nome_artefato", self.model_path.name)),
            "cenario_aprovado": str(
                self.model_card.get("cenario_aprovado", "cenario_5_sensibilidade_tp_escola_8")
            ),
            "modelo_registrado_mlflow": str(
                self.model_card.get(
                    "modelo_registrado_mlflow", "enem_equidade_tp_ensino_producao"
                )
            ),
            "mlflow_run_id_campeao": str(
                self.model_card.get("mlflow_run_id_campeao", "desconhecido")
            ),
            "classe_modelo_campeao": str(
                self.model_card.get("classe_modelo_campeao", "XGBRegressor")
            ),
            "data_treinamento_utc": str(
                self.model_card.get("data_treinamento_utc", "desconhecida")
            ),
            "sha256_enem_pkl": self.sha256,
            "janela_historica": str(linhagem.get("janela_historica", "2020-2023")),
            "n_total_censo": int(linhagem.get("n_total_censo", 8149570)),
            "n_holdout_cego": int(linhagem.get("n_holdout_cego", 1629914)),
            "features_ordenadas": list(self.features_ordenadas),
            "features_nominais": list(self.categorias_nominais.keys()),
            "metricas_oficiais": dict(self.model_card.get("metricas_oficiais", {})),
        }
