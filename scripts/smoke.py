"""Smoke test pós-deploy (não altera dados). Uso:

BASE_URL=https://homolog.exemplo SMOKE_USER=... SMOKE_PASSWORD=... python scripts/smoke.py
"""

import os
import sys

import httpx

base = os.environ["BASE_URL"].rstrip("/")
falhas = []


def checar(nome, condicao):
    print(("OK   " if condicao else "FALHA"), nome)
    if not condicao:
        falhas.append(nome)


with httpx.Client(base_url=base, timeout=10) as c:
    checar("liveness", c.get("/health/live").status_code == 200)
    checar("readiness", c.get("/health/ready").status_code == 200)
    checar("rota protegida sem token = 401", c.get("/maquinas").status_code == 401)
    r = c.post(
        "/auth/token", json={"username": os.environ["SMOKE_USER"], "password": os.environ["SMOKE_PASSWORD"]}
    )
    checar("login", r.status_code == 200)
    if r.status_code == 200:
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        checar(
            "listar pendentes",
            c.get("/maquinas", params={"situacao": "pendente"}, headers=h).status_code == 200,
        )
    checar("métricas expostas", "http_requests_total" in c.get("/metrics").text)

sys.exit(1 if falhas else 0)
