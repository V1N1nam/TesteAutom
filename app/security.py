"""Autenticação JWT (HS256) e autorização por setor (BOLA, OWASP API1:2023)."""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Config

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    username: str
    setores: tuple[str, ...]

    def pode_acessar(self, setor: str) -> bool:
        return "*" in self.setores or setor in self.setores


def autenticar(config: Config, username: str, senha: str) -> str | None:
    usuario = config.usuarios.get(username)
    # compare_digest evita ataque de tempo na comparação da senha.
    if usuario is None or not hmac.compare_digest(usuario.senha, senha):
        return None
    agora = datetime.now(UTC)
    claims = {
        "sub": usuario.username,
        "setores": list(usuario.setores),
        "iss": config.jwt_issuer,
        "iat": agora,
        "exp": agora + timedelta(minutes=config.jwt_ttl_min),
    }
    return jwt.encode(claims, config.jwt_secret, algorithm="HS256")


def _nao_autorizado(mensagem: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=mensagem,
        headers={"WWW-Authenticate": "Bearer"},
    )


def principal_atual(
    request: Request,
    credenciais: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> Principal:
    if credenciais is None or credenciais.scheme.lower() != "bearer":
        raise _nao_autorizado("Token de autenticação ausente.")
    config: Config = request.app.state.config
    try:
        claims = jwt.decode(
            credenciais.credentials,
            config.jwt_secret,
            algorithms=["HS256"],  # fixo: rejeita alg=none e troca de algoritmo
            issuer=config.jwt_issuer,
            options={"require": ["exp", "iat", "sub", "iss"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise _nao_autorizado("Token expirado.") from exc
    except jwt.InvalidTokenError as exc:
        raise _nao_autorizado("Token inválido.") from exc
    setores = claims.get("setores")
    if not isinstance(setores, list) or not all(isinstance(s, str) for s in setores):
        raise _nao_autorizado("Token sem setores válidos.")
    return Principal(username=claims["sub"], setores=tuple(setores))
