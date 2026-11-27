"""Recursos HTTP (Quadro 6 do artigo / service_definition do Architetto)."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status

from app import schemas as s
from app.domain import (
    Maquina,
    NaoEncontrado,
    ServicoManutencao,
    Situacao,
    calcular_situacao,
)
from app.observability import EVENTOS
from app.security import Principal, autenticar, principal_atual

ERROS_COMUNS = {
    401: {"model": s.Erro, "description": "Token ausente, inválido ou expirado"},
    422: {"model": s.Erro, "description": "Dados inválidos ou regra de negócio violada"},
}
ERRO_404 = {404: {"model": s.Erro, "description": "Máquina não encontrada"}}

MaquinaId = Annotated[str, Path(min_length=1, max_length=64)]
Auth = Annotated[Principal, Depends(principal_atual)]

auth_router = APIRouter(tags=["autenticação"])
router = APIRouter(dependencies=[Depends(principal_atual)])


def servico(request: Request) -> ServicoManutencao:
    return request.app.state.servico


Servico = Annotated[ServicoManutencao, Depends(servico)]


def _maquina_autorizada(svc: ServicoManutencao, principal: Principal, maquina_id: str) -> Maquina:
    """BOLA: máquina de outro setor responde 404, sem revelar que ela existe."""
    maquina = svc.obter_maquina(maquina_id)
    if not principal.pode_acessar(maquina.setor):
        raise NaoEncontrado("Máquina não encontrada.")
    return maquina


def _maquina_saida(m: Maquina) -> s.MaquinaSaida:
    return s.MaquinaSaida(
        id=m.id,
        codigo=m.codigo,
        descricao=m.descricao,
        setor=m.setor,
        intervalo_manutencao_horas=m.intervalo_manutencao_horas,
        limite_alerta_horas=m.limite_alerta_horas,
        horas_acumuladas=m.horas_acumuladas,
        data_cadastro=m.data_cadastro,
    )


# ---- autenticação ----------------------------------------------------------
@auth_router.post(
    "/auth/token",
    response_model=s.TokenSaida,
    summary="Obter token JWT",
    responses={401: {"model": s.Erro, "description": "Credenciais inválidas"}},
)
def obter_token(dados: s.LoginEntrada, request: Request) -> s.TokenSaida:
    config = request.app.state.config
    token = autenticar(config, dados.username, dados.password)
    if token is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Credenciais inválidas.")
    return s.TokenSaida(access_token=token, expires_in=config.jwt_ttl_min * 60)


# ---- máquinas --------------------------------------------------------------
class FiltroSituacao(StrEnum):
    PENDENTE = "pendente"
    EM_DIA = "em_dia"
    PROXIMA = "proxima"
    ATRASADA = "atrasada"


@router.post(
    "/maquinas",
    status_code=status.HTTP_201_CREATED,
    response_model=s.MaquinaSaida,
    summary="Cadastrar máquina (RF01)",
    tags=["máquinas"],
    responses={
        **ERROS_COMUNS,
        403: {"model": s.Erro, "description": "Usuário sem acesso ao setor informado"},
        409: {"model": s.Erro, "description": "Código já existe (RN01)"},
    },
)
def cadastrar_maquina(dados: s.MaquinaCriar, svc: Servico, principal: Auth) -> s.MaquinaSaida:
    if not principal.pode_acessar(dados.setor):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Sem permissão para o setor informado.")
    return _maquina_saida(svc.cadastrar_maquina(**dados.model_dump()))


@router.get(
    "/maquinas",
    response_model=list[s.MaquinaComSituacao],
    summary="Listar máquinas; situacao=pendente lista as próximas ou atrasadas (RF06)",
    tags=["máquinas"],
    responses=ERROS_COMUNS,
)
def listar_maquinas(
    svc: Servico, principal: Auth, situacao: FiltroSituacao | None = Query(default=None)
) -> list[s.MaquinaComSituacao]:
    filtro = None
    if situacao == FiltroSituacao.PENDENTE:
        filtro = {Situacao.PROXIMA, Situacao.ATRASADA}
    elif situacao is not None:
        filtro = {Situacao(situacao.value)}
    saida = []
    for m in svc.listar_maquinas(filtro):
        if not principal.pode_acessar(m.setor):
            continue
        sit = calcular_situacao(m)
        saida.append(
            s.MaquinaComSituacao(
                **_maquina_saida(m).model_dump(),
                situacao=sit.situacao,
                horas_restantes=sit.horas_restantes,
            )
        )
    return saida


@router.get(
    "/maquinas/{maquina_id}",
    response_model=s.MaquinaSaida,
    summary="Consultar dados de uma máquina",
    tags=["máquinas"],
    responses={**ERROS_COMUNS, **ERRO_404},
)
def consultar_maquina(maquina_id: MaquinaId, svc: Servico, principal: Auth) -> s.MaquinaSaida:
    return _maquina_saida(_maquina_autorizada(svc, principal, maquina_id))


@router.put(
    "/maquinas/{maquina_id}/plano",
    response_model=s.MaquinaSaida,
    summary="Definir intervalo e limite de alerta (idempotente)",
    tags=["máquinas"],
    responses={**ERROS_COMUNS, **ERRO_404},
)
def definir_plano(
    maquina_id: MaquinaId, dados: s.PlanoDefinir, svc: Servico, principal: Auth
) -> s.MaquinaSaida:
    _maquina_autorizada(svc, principal, maquina_id)
    m = svc.definir_plano(maquina_id, dados.intervalo_manutencao_horas, dados.limite_alerta_horas)
    return _maquina_saida(m)


@router.get(
    "/maquinas/{maquina_id}/situacao",
    response_model=s.SituacaoSaida,
    summary="Consultar situação de manutenção (RF05)",
    tags=["máquinas"],
    responses={**ERROS_COMUNS, **ERRO_404},
)
def consultar_situacao(maquina_id: MaquinaId, svc: Servico, principal: Auth) -> s.SituacaoSaida:
    _maquina_autorizada(svc, principal, maquina_id)
    return s.SituacaoSaida(**svc.situacao(maquina_id).__dict__)


# ---- apontamentos de uso ---------------------------------------------------
@router.post(
    "/maquinas/{maquina_id}/usos",
    status_code=status.HTTP_201_CREATED,
    response_model=s.UsoSaida,
    summary="Registrar horas de uso (RF02)",
    tags=["usos"],
    responses={**ERROS_COMUNS, **ERRO_404},
)
def registrar_uso(maquina_id: MaquinaId, dados: s.UsoCriar, svc: Servico, principal: Auth) -> s.UsoSaida:
    _maquina_autorizada(svc, principal, maquina_id)
    uso = svc.registrar_uso(maquina_id, dados.horas_acumuladas, dados.data, dados.responsavel)
    EVENTOS.labels("uso").inc()
    return s.UsoSaida(**{k: getattr(uso, k) for k in s.UsoSaida.model_fields})


@router.get(
    "/maquinas/{maquina_id}/usos",
    response_model=list[s.UsoSaida],
    summary="Consultar apontamentos de uso em ordem cronológica (RF04)",
    tags=["usos"],
    responses={**ERROS_COMUNS, **ERRO_404},
)
def listar_usos(maquina_id: MaquinaId, svc: Servico, principal: Auth) -> list[s.UsoSaida]:
    _maquina_autorizada(svc, principal, maquina_id)
    return [
        s.UsoSaida(**{k: getattr(u, k) for k in s.UsoSaida.model_fields}) for u in svc.listar_usos(maquina_id)
    ]


# ---- manutenções -----------------------------------------------------------
@router.post(
    "/maquinas/{maquina_id}/manutencoes",
    status_code=status.HTTP_201_CREATED,
    response_model=s.ManutencaoSaida,
    summary="Registrar manutenção (RF03)",
    tags=["manutenções"],
    responses={**ERROS_COMUNS, **ERRO_404},
)
def registrar_manutencao(
    maquina_id: MaquinaId, dados: s.ManutencaoCriar, svc: Servico, principal: Auth
) -> s.ManutencaoSaida:
    _maquina_autorizada(svc, principal, maquina_id)
    m = svc.registrar_manutencao(
        maquina_id, dados.tipo, dados.data, dados.horimetro, dados.responsavel, dados.descricao
    )
    EVENTOS.labels("manutencao").inc()
    return s.ManutencaoSaida(**{k: getattr(m, k) for k in s.ManutencaoSaida.model_fields})


@router.get(
    "/maquinas/{maquina_id}/manutencoes",
    response_model=list[s.ManutencaoSaida],
    summary="Consultar histórico de manutenções em ordem cronológica (RF04)",
    tags=["manutenções"],
    responses={**ERROS_COMUNS, **ERRO_404},
)
def listar_manutencoes(maquina_id: MaquinaId, svc: Servico, principal: Auth) -> list[s.ManutencaoSaida]:
    _maquina_autorizada(svc, principal, maquina_id)
    return [
        s.ManutencaoSaida(**{k: getattr(m, k) for k in s.ManutencaoSaida.model_fields})
        for m in svc.listar_manutencoes(maquina_id)
    ]


# ---- RN06: histórico imutável ----------------------------------------------
@router.api_route(
    "/maquinas/{maquina_id}/usos/{registro_id}",
    methods=["PUT", "PATCH", "DELETE"],
    include_in_schema=False,
)
@router.api_route(
    "/maquinas/{maquina_id}/manutencoes/{registro_id}",
    methods=["PUT", "PATCH", "DELETE"],
    include_in_schema=False,
)
def historico_imutavel(maquina_id: str, registro_id: str) -> None:
    raise HTTPException(
        status.HTTP_405_METHOD_NOT_ALLOWED,
        "Registros de uso e manutenção não podem ser alterados nem excluídos (RN06). "
        "Registre um novo evento para corrigir.",
        headers={"Allow": ""},
    )
