"""Ponto de entrada: `uvicorn app.main:app`."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import auth_router, router
from app.config import Config, carregar_config
from app.domain import Conflito, ErroDominio, NaoEncontrado, Repositorio, ServicoManutencao
from app.observability import REJEICOES, configurar_logs, instrumentar

VERSAO = "1.0.0"

_CODIGOS_HTTP = {
    401: "nao_autenticado",
    403: "proibido",
    404: "nao_encontrado",
    405: "metodo_nao_permitido",
    409: "conflito",
    422: "dados_invalidos",
}


def _erro(status: int, erro: str, mensagem: str, regra=None, detalhes=None, headers=None):
    corpo = {"erro": erro, "mensagem": mensagem, "regra": regra, "detalhes": detalhes}
    return JSONResponse(status_code=status, content=corpo, headers=headers)


def create_app(config: Config | None = None) -> FastAPI:
    config = config or carregar_config()
    configurar_logs(config.log_level)
    app = FastAPI(
        title="API de Manutenção Preventiva",
        version=VERSAO,
        description=(
            "Controle da manutenção preventiva de equipamentos industriais: cadastro de "
            "máquinas, apontamentos de uso, manutenções e situação de vencimento. "
            "Todas as operações de negócio exigem `Authorization: Bearer <token>` "
            "(obtido em `POST /auth/token`)."
        ),
    )
    app.state.config = config
    app.state.servico = ServicoManutencao(Repositorio())
    if os.getenv("DEMO_DATA") == "1":
        from app.demo import popular

        popular(app.state.servico)

    @app.exception_handler(ErroDominio)
    async def _dominio(_: Request, exc: ErroDominio):
        if isinstance(exc, NaoEncontrado):
            return _erro(404, exc.codigo, exc.mensagem, exc.regra)
        if exc.regra:
            REJEICOES.labels(exc.regra).inc()
        status = 409 if isinstance(exc, Conflito) else 422
        return _erro(status, exc.codigo, exc.mensagem, exc.regra)

    @app.exception_handler(RequestValidationError)
    async def _validacao(_: Request, exc: RequestValidationError):
        detalhes = [{"campo": ".".join(str(p) for p in e["loc"]), "problema": e["msg"]} for e in exc.errors()]
        return _erro(422, "dados_invalidos", "Requisição com dados inválidos.", None, detalhes)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        erro = _CODIGOS_HTTP.get(exc.status_code, "erro_http")
        historico = "/usos" in request.url.path or "/manutencoes" in request.url.path
        regra = "RN06" if exc.status_code == 405 and historico else None
        return _erro(exc.status_code, erro, str(exc.detail), regra, headers=exc.headers)

    @app.get("/painel", include_in_schema=False)
    def painel():
        return FileResponse(Path(__file__).parent / "static" / "painel.html")

    @app.get("/health/live", include_in_schema=False)
    def live():
        return {"status": "ok"}

    @app.get("/health/ready", include_in_schema=False)
    def ready():
        return {"status": "ok", "versao": VERSAO}

    app.include_router(auth_router)
    app.include_router(router)
    instrumentar(app)
    return app


app = create_app()
