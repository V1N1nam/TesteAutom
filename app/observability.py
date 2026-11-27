"""Logs estruturados em JSON, métricas Prometheus e correlação por X-Request-ID."""

from __future__ import annotations

import json
import logging
import sys
import time
import uuid

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

REQUISICOES = Counter("http_requests_total", "Requisições HTTP", ["method", "route", "status"])
LATENCIA = Histogram("http_request_duration_seconds", "Latência das requisições HTTP", ["method", "route"])
EVENTOS = Counter("manutencao_eventos_total", "Eventos de domínio registrados", ["tipo"])
REJEICOES = Counter(
    "manutencao_regras_rejeitadas_total", "Registros rejeitados por regra de negócio", ["regra"]
)

log = logging.getLogger("api")


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        dados = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        dados.update(getattr(record, "extra_json", {}))
        return json.dumps(dados, ensure_ascii=False)


def configurar_logs(nivel: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_JsonFormatter())
    log.handlers = [handler]
    log.setLevel(nivel)
    log.propagate = False


def instrumentar(app: FastAPI) -> None:
    @app.middleware("http")
    async def _metricas_e_logs(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        inicio = time.perf_counter()
        response: Response = await call_next(request)
        duracao = time.perf_counter() - inicio
        rota = request.scope.get("route")
        # Usa o template da rota (/maquinas/{maquina_id}) para não explodir a cardinalidade.
        nome_rota = getattr(rota, "path", "nao_mapeada")
        REQUISICOES.labels(request.method, nome_rota, str(response.status_code)).inc()
        LATENCIA.labels(request.method, nome_rota).observe(duracao)
        response.headers["X-Request-ID"] = request_id
        log.info(
            "requisicao",
            extra={
                "extra_json": {
                    "request_id": request_id,
                    "method": request.method,
                    "route": nome_rota,
                    "status": response.status_code,
                    "duration_ms": round(duracao * 1000, 2),
                }
            },
        )
        return response

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
