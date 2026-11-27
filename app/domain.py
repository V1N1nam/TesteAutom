"""Regras de negócio (RN01 a RN06) e cálculo da situação de manutenção.

Não depende de HTTP nem de persistência: recebe o repositório por injeção,
o que permite testá-las isoladamente (testes de unidade).
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from enum import StrEnum


class TipoManutencao(StrEnum):
    PREVENTIVA = "preventiva"
    CORRETIVA = "corretiva"


class Situacao(StrEnum):
    EM_DIA = "em_dia"
    PROXIMA = "proxima"
    ATRASADA = "atrasada"


class ErroDominio(Exception):
    codigo = "erro_dominio"

    def __init__(self, mensagem: str, regra: str | None = None):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.regra = regra


class NaoEncontrado(ErroDominio):
    codigo = "nao_encontrado"


class Conflito(ErroDominio):
    codigo = "conflito"


class RegraViolada(ErroDominio):
    codigo = "regra_violada"


@dataclass
class Maquina:
    codigo: str
    descricao: str
    setor: str
    intervalo_manutencao_horas: float
    limite_alerta_horas: float
    horas_acumuladas: float
    # Horímetro de referência para o próximo vencimento. Antes da primeira
    # manutenção é o horímetro informado no cadastro (decisão D04).
    horimetro_referencia: float = 0.0
    data_ultimo_registro: date | None = None
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    data_cadastro: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(frozen=True)
class ApontamentoUso:
    maquina_id: str
    horas_acumuladas: float
    data: date
    responsavel: str
    seq: int
    id: str = field(default_factory=lambda: str(uuid.uuid4()))


@dataclass(frozen=True)
class Manutencao:
    maquina_id: str
    tipo: TipoManutencao
    data: date
    horimetro: float
    responsavel: str
    descricao: str
    seq: int
    id: str = field(default_factory=lambda: str(uuid.uuid4()))


@dataclass(frozen=True)
class SituacaoManutencao:
    maquina_id: str
    codigo: str
    horas_acumuladas: float
    horimetro_referencia: float
    horas_desde_ultima: float
    horas_restantes: float
    situacao: Situacao


def calcular_situacao(maquina: Maquina) -> SituacaoManutencao:
    """RN05: atrasada se horas desde a última > intervalo; próxima se
    horas restantes <= limite de alerta; caso contrário, em dia."""
    desde = round(maquina.horas_acumuladas - maquina.horimetro_referencia, 2)
    restantes = round(maquina.intervalo_manutencao_horas - desde, 2)
    if desde > maquina.intervalo_manutencao_horas:
        situacao = Situacao.ATRASADA
    elif restantes <= maquina.limite_alerta_horas:
        situacao = Situacao.PROXIMA
    else:
        situacao = Situacao.EM_DIA
    return SituacaoManutencao(
        maquina_id=maquina.id,
        codigo=maquina.codigo,
        horas_acumuladas=maquina.horas_acumuladas,
        horimetro_referencia=maquina.horimetro_referencia,
        horas_desde_ultima=desde,
        horas_restantes=restantes,
        situacao=situacao,
    )


def _validar_plano(intervalo: float, limite: float) -> None:
    if intervalo <= 0:
        raise RegraViolada("O intervalo de manutenção deve ser maior que zero.")
    if limite < 0 or limite >= intervalo:
        raise RegraViolada("O limite de alerta deve ser maior ou igual a zero e menor que o intervalo.")


class Repositorio:
    """Persistência em memória (databaseType = in-memory no JSON do Architetto).

    Um único lock serializa as gravações, para que dois lançamentos simultâneos
    na mesma máquina não contornem RN02/RN03 (risco RSK-003 do DAS).
    """

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.maquinas: dict[str, Maquina] = {}
        self.codigos: dict[str, str] = {}
        self.usos: dict[str, list[ApontamentoUso]] = {}
        self.manutencoes: dict[str, list[Manutencao]] = {}
        self._seq = 0

    def proximo_seq(self) -> int:
        self._seq += 1
        return self._seq


class ServicoManutencao:
    def __init__(self, repo: Repositorio):
        self.repo = repo

    # ---- máquinas ---------------------------------------------------------
    def cadastrar_maquina(
        self,
        codigo: str,
        descricao: str,
        setor: str,
        intervalo_manutencao_horas: float,
        limite_alerta_horas: float,
        horas_acumuladas: float = 0.0,
    ) -> Maquina:
        _validar_plano(intervalo_manutencao_horas, limite_alerta_horas)
        if horas_acumuladas < 0:
            raise RegraViolada("As horas acumuladas não podem ser negativas.", "RN02")
        chave = codigo.strip().upper()
        with self.repo.lock:
            if chave in self.repo.codigos:  # RN01
                raise Conflito(f"Já existe máquina com o código '{codigo}'.", "RN01")
            maquina = Maquina(
                codigo=codigo.strip(),
                descricao=descricao,
                setor=setor,
                intervalo_manutencao_horas=intervalo_manutencao_horas,
                limite_alerta_horas=limite_alerta_horas,
                horas_acumuladas=horas_acumuladas,
                horimetro_referencia=horas_acumuladas,
            )
            self.repo.maquinas[maquina.id] = maquina
            self.repo.codigos[chave] = maquina.id
            self.repo.usos[maquina.id] = []
            self.repo.manutencoes[maquina.id] = []
            return maquina

    def obter_maquina(self, maquina_id: str) -> Maquina:
        maquina = self.repo.maquinas.get(maquina_id)
        if maquina is None:
            raise NaoEncontrado("Máquina não encontrada.")
        return maquina

    def listar_maquinas(self, situacoes: set[Situacao] | None = None) -> list[Maquina]:
        maquinas = sorted(self.repo.maquinas.values(), key=lambda m: m.codigo)
        if situacoes is None:
            return maquinas
        return [m for m in maquinas if calcular_situacao(m).situacao in situacoes]

    def definir_plano(self, maquina_id: str, intervalo: float, limite: float) -> Maquina:
        _validar_plano(intervalo, limite)
        with self.repo.lock:
            maquina = self.obter_maquina(maquina_id)
            maquina.intervalo_manutencao_horas = intervalo
            maquina.limite_alerta_horas = limite
            return maquina

    # ---- eventos (RN02, RN03, RN04, RN06) ---------------------------------
    def _validar_evento(self, maquina: Maquina, horimetro: float, data_evento: date) -> None:
        if horimetro < maquina.horas_acumuladas:  # RN02
            raise RegraViolada(
                f"Horímetro informado ({horimetro}) é inferior às horas acumuladas "
                f"({maquina.horas_acumuladas}).",
                "RN02",
            )
        if maquina.data_ultimo_registro and data_evento < maquina.data_ultimo_registro:  # RN03
            raise RegraViolada(
                f"A data {data_evento.isoformat()} é anterior ao último registro da máquina "
                f"({maquina.data_ultimo_registro.isoformat()}).",
                "RN03",
            )
        if data_evento > date.today():
            raise RegraViolada("A data do registro não pode estar no futuro.")

    def registrar_uso(
        self, maquina_id: str, horas_acumuladas: float, data_uso: date, responsavel: str
    ) -> ApontamentoUso:
        with self.repo.lock:
            maquina = self.obter_maquina(maquina_id)
            self._validar_evento(maquina, horas_acumuladas, data_uso)
            uso = ApontamentoUso(
                maquina_id=maquina.id,
                horas_acumuladas=horas_acumuladas,
                data=data_uso,
                responsavel=responsavel,
                seq=self.repo.proximo_seq(),
            )
            self.repo.usos[maquina.id].append(uso)
            maquina.horas_acumuladas = horas_acumuladas
            maquina.data_ultimo_registro = data_uso
            return uso

    def registrar_manutencao(
        self,
        maquina_id: str,
        tipo: TipoManutencao,
        data_manutencao: date,
        horimetro: float,
        responsavel: str,
        descricao: str,
    ) -> Manutencao:
        with self.repo.lock:
            maquina = self.obter_maquina(maquina_id)
            self._validar_evento(maquina, horimetro, data_manutencao)
            manutencao = Manutencao(
                maquina_id=maquina.id,
                tipo=tipo,
                data=data_manutencao,
                horimetro=horimetro,
                responsavel=responsavel,
                descricao=descricao,
                seq=self.repo.proximo_seq(),
            )
            self.repo.manutencoes[maquina.id].append(manutencao)
            maquina.horas_acumuladas = horimetro
            maquina.horimetro_referencia = horimetro  # RN04
            maquina.data_ultimo_registro = data_manutencao
            return manutencao

    def listar_usos(self, maquina_id: str) -> list[ApontamentoUso]:
        self.obter_maquina(maquina_id)
        return sorted(self.repo.usos[maquina_id], key=lambda u: (u.data, u.seq))

    def listar_manutencoes(self, maquina_id: str) -> list[Manutencao]:
        self.obter_maquina(maquina_id)
        return sorted(self.repo.manutencoes[maquina_id], key=lambda m: (m.data, m.seq))

    def situacao(self, maquina_id: str) -> SituacaoManutencao:
        return calcular_situacao(self.obter_maquina(maquina_id))
