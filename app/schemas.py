"""Contrato da API (gera o documento OpenAPI exibido no Swagger)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.domain import Situacao, TipoManutencao

Horas = Field(ge=0, le=10_000_000, description="Horas de operação")
Texto = {"min_length": 1, "max_length": 120, "pattern": r"\S"}


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class MaquinaCriar(Entrada):
    codigo: str = Field(
        min_length=1, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$", examples=["TOR-001"]
    )
    descricao: str = Field(**Texto, examples=["Torno CNC Romi"])
    setor: str = Field(**Texto, examples=["Usinagem"])
    intervalo_manutencao_horas: float = Field(gt=0, le=1_000_000, examples=[500])
    limite_alerta_horas: float = Field(ge=0, le=1_000_000, examples=[50])
    horas_acumuladas: float = Field(
        default=0, ge=0, le=10_000_000, description="Horímetro no momento do cadastro"
    )


class PlanoDefinir(Entrada):
    intervalo_manutencao_horas: float = Field(gt=0, le=1_000_000)
    limite_alerta_horas: float = Field(ge=0, le=1_000_000)


class MaquinaSaida(BaseModel):
    id: str
    codigo: str
    descricao: str
    setor: str
    intervalo_manutencao_horas: float
    limite_alerta_horas: float
    horas_acumuladas: float
    data_cadastro: datetime


class UsoCriar(Entrada):
    horas_acumuladas: float = Horas
    data: date
    responsavel: str = Field(**Texto)


class UsoSaida(BaseModel):
    id: str
    maquina_id: str
    horas_acumuladas: float
    data: date
    responsavel: str


class ManutencaoCriar(Entrada):
    tipo: TipoManutencao
    data: date
    horimetro: float = Horas
    responsavel: str = Field(**Texto)
    descricao: str = Field(min_length=1, max_length=2000, pattern=r"\S")


class ManutencaoSaida(BaseModel):
    id: str
    maquina_id: str
    tipo: TipoManutencao
    data: date
    horimetro: float
    responsavel: str
    descricao: str


class SituacaoSaida(BaseModel):
    maquina_id: str
    codigo: str
    horas_acumuladas: float
    horimetro_referencia: float
    horas_desde_ultima: float
    horas_restantes: float
    situacao: Situacao


class MaquinaComSituacao(MaquinaSaida):
    situacao: Situacao
    horas_restantes: float


class LoginEntrada(Entrada):
    username: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=200)


class TokenSaida(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105 (tipo do token, não é senha)
    expires_in: int


class Erro(BaseModel):
    erro: str = Field(examples=["regra_violada"])
    mensagem: str
    regra: str | None = Field(default=None, examples=["RN02"])
    detalhes: list[dict] | None = None
