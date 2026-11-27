"""Configuração lida de variáveis de ambiente (12-factor)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Usuario:
    username: str
    senha: str
    setores: tuple[str, ...]  # "*" = todos os setores


@dataclass(frozen=True)
class Config:
    jwt_secret: str
    jwt_issuer: str
    jwt_ttl_min: int
    usuarios: dict[str, Usuario]
    log_level: str


# Valores apenas para dev/test; fora deles JWT_SECRET e API_USERS são obrigatórios.
_DEV_SECRET = "dev-only-secret-troque-em-producao-0123456789"  # noqa: S105  # nosec B105
_DEV_USERS = (  # noqa: S105
    '[{"username": "admin", "senha": "admin123", "setores": ["*"]},'
    ' {"username": "usinagem", "senha": "usinagem123", "setores": ["Usinagem"]}]'
)


def carregar_config() -> Config:
    ambiente = os.getenv("APP_ENV", "dev")
    secret = os.getenv("JWT_SECRET", "")
    if not secret:
        if ambiente not in ("dev", "test"):
            raise RuntimeError("JWT_SECRET é obrigatório fora de dev/test.")
        secret = _DEV_SECRET
    if len(secret) < 32:
        raise RuntimeError("JWT_SECRET deve ter pelo menos 32 caracteres.")

    usuarios_json = os.getenv("API_USERS", "")
    if not usuarios_json:
        if ambiente not in ("dev", "test"):
            raise RuntimeError("API_USERS é obrigatório fora de dev/test.")
        usuarios_json = _DEV_USERS
    usuarios = {
        u["username"]: Usuario(u["username"], u["senha"], tuple(u["setores"]))
        for u in json.loads(usuarios_json)
    }
    return Config(
        jwt_secret=secret,
        jwt_issuer=os.getenv("JWT_ISSUER", "manutencao-preventiva-api"),
        jwt_ttl_min=int(os.getenv("JWT_TTL_MIN", "60")),
        usuarios=usuarios,
        log_level=os.getenv("LOG_LEVEL", "INFO"),
    )
