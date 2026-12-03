"""Esquemas Pydantic para validação e serialização da API de inferência do ENEM.

Baseado estritamente no contrato canônico do cenário campeão C5
(cenario_5_sensibilidade_tp_escola_8 — 8 features) formalizado em
models/enem_model_card.json.
"""

from typing import Any, Dict, List, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CandidatoInput(BaseModel):
    """Esquema de entrada para um candidato individual (Cenário C5 — 8 features).

    Inclui trava anti-leakage (extra='forbid') e validação cruzada (Opção 1A)
    entre modalidade de ensino (TP_ENSINO_COD), rede escolar (TP_ESCOLA) e
    ano de conclusão (TP_ANO_CONCLUIU).
    """

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "RENDA_PER_CAPITA": 1.5,
                "Q024": 1,
                "TP_ANO_CONCLUIU": 0,
                "TP_LINGUA": 0,
                "TP_COR_RACA": 3,
                "Q002": 4,
                "TP_ENSINO_COD": 1,
                "TP_ESCOLA": 2,
            }
        },
    )

    RENDA_PER_CAPITA: float = Field(
        ...,
        ge=0.0,
        le=25.0,
        description="Renda familiar per capita em salários mínimos por morador (0.0 a 25.0).",
    )
    Q024: int = Field(
        ...,
        ge=0,
        le=4,
        description=(
            "Posse de computador no domicílio: 0=Não tem, 1=Um, 2=Dois, 3=Três, 4=Quatro ou mais."
        ),
    )
    TP_ANO_CONCLUIU: int = Field(
        ...,
        ge=0,
        le=14,
        description=(
            "Anos desde a conclusão do Ensino Médio: 0=Concluinte no ano/não informado, "
            "1=1 ano ... 14=14 ou mais anos."
        ),
    )
    TP_LINGUA: Literal[0, 1] = Field(
        ...,
        description="Língua estrangeira escolhida: 0=Inglês, 1=Espanhol.",
    )
    TP_COR_RACA: int = Field(
        ...,
        ge=0,
        le=6,
        description=(
            "Cor/raça autodeclarada: 0=Não declarado, 1=Branca, 2=Preta, 3=Parda, "
            "4=Amarela, 5=Indígena, 6=Sem informação."
        ),
    )
    Q002: int = Field(
        ...,
        ge=0,
        le=7,
        description=(
            "Escolaridade da mãe / mulher responsável: 0=Nunca estudou ... 6=Pós-graduação, "
            "7=Não sei."
        ),
    )
    TP_ENSINO_COD: Literal[-9, 0, 1, 2] = Field(
        ...,
        description=(
            "Modalidade de ensino desambiguada: -9=Já Concluiu (Egresso), "
            "0=Concluinte modalidade não informada, 1=Concluinte Ensino Regular, "
            "2=Concluinte Educação Especial."
        ),
    )
    TP_ESCOLA: Literal[1, 2, 3] = Field(
        ...,
        description="Rede de ensino médio: 1=Não Respondeu (Egresso), 2=Pública, 3=Privada.",
    )

    @model_validator(mode="after")
    def validar_consistencia_ensino_escola(self) -> "CandidatoInput":
        """Garante consistência estrutural do INEP entre modalidade, rede e conclusão (Opção 1A)."""
        if self.TP_ENSINO_COD == -9 and self.TP_ESCOLA != 1:
            raise ValueError(
                "Para candidato egresso (TP_ENSINO_COD=-9), TP_ESCOLA deve ser 1 "
                "(Não Respondeu / Egresso)."
            )
        if self.TP_ENSINO_COD in (0, 1, 2) and self.TP_ESCOLA == 1:
            raise ValueError(
                "Para candidato concluinte (TP_ENSINO_COD em {0, 1, 2}), TP_ESCOLA deve "
                "ser 2 (Pública) ou 3 (Privada)."
            )
        if self.TP_ENSINO_COD in (0, 1, 2) and self.TP_ANO_CONCLUIU != 0:
            raise ValueError(
                "Para candidato concluinte no ano (TP_ENSINO_COD em {0, 1, 2}), "
                "TP_ANO_CONCLUIU deve ser 0."
            )
        return self


class BatchCandidatosInput(BaseModel):
    """Esquema de entrada para lote de candidatos."""

    candidatos: List[CandidatoInput] = Field(
        ...,
        min_length=1,
        max_length=10000,
        description="Lista de candidatos para inferência vetorial (máximo de 10.000 por requisição).",
    )


class PredictionOutput(BaseModel):
    """Resultado da inferência para um candidato individual."""

    target_m4: float = Field(
        ...,
        description="Nota prevista TARGET_M4 (média das 4 provas objetivas na escala TRI).",
    )
    unidade: str = Field(
        default="pontos_escala_tri_0_a_1000",
        description="Unidade psicométrica da predição.",
    )
    modelo: str = Field(
        default="enem_equidade_tp_ensino_producao:v1",
        description="Identificador e versão do modelo de produção.",
    )


class BatchPredictionOutput(BaseModel):
    """Resultado da inferência em lote."""

    total_candidatos: int = Field(
        ...,
        description="Quantidade total de candidatos processados no lote.",
    )
    predicoes: List[float] = Field(
        ...,
        description="Lista de notas previstas TARGET_M4 na ordem de entrada.",
    )
    tempo_inferencia_ms: float = Field(
        ...,
        description="Tempo de execução da inferência em milissegundos.",
    )
    unidade: str = Field(
        default="pontos_escala_tri_0_a_1000",
        description="Unidade psicométrica da predição.",
    )
    modelo: str = Field(
        default="enem_equidade_tp_ensino_producao:v1",
        description="Identificador e versão do modelo de produção.",
    )


class HealthResponse(BaseModel):
    """Resposta do healthcheck da API."""

    status: str = Field(default="healthy", description="Estado de integridade do serviço.")
    model_loaded: bool = Field(..., description="Indica se o modelo está carregado na memória.")
    model_version: str = Field(..., description="Versão do modelo carregado.")
    artifact_sha256: str = Field(..., description="Hash SHA-256 do arquivo enem.pkl.")


class ModelInfoResponse(BaseModel):
    """Metadados e métricas oficiais de governança do modelo."""

    nome_artefato: str
    cenario_aprovado: str
    modelo_registrado_mlflow: str
    mlflow_run_id_campeao: str
    classe_modelo_campeao: str
    data_treinamento_utc: str
    sha256_enem_pkl: str
    janela_historica: str
    n_total_censo: int
    n_holdout_cego: int
    features_ordenadas: List[str]
    features_nominais: List[str]
    metricas_oficiais: Dict[str, Any]
