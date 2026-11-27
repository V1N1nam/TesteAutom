"""Nível ponta a ponta: servidor real (uvicorn) exercitado por um cliente HTTP externo.

Ciclo completo: cadastro -> apontamentos -> alerta (próxima) -> atraso -> manutenção -> em dia.
"""

import os
import socket
import subprocess
import sys
import time
from datetime import date, timedelta

import httpx
import pytest


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def base_url():
    porta = _porta_livre()
    env = {**os.environ, "APP_ENV": "test", "LOG_LEVEL": "WARNING"}
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(porta)],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    url = f"http://127.0.0.1:{porta}"
    for _ in range(100):
        try:
            if httpx.get(f"{url}/health/ready", timeout=0.5).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.1)
    else:
        proc.kill()
        pytest.fail("Servidor não subiu")
    yield url
    proc.terminate()
    proc.wait(timeout=10)


def test_ciclo_de_vida_da_maquina(base_url):
    with httpx.Client(base_url=base_url, timeout=5) as c:
        assert c.get("/maquinas").status_code == 401
        tok = c.post("/auth/token", json={"username": "admin", "password": "admin123"}).json()
        c.headers["Authorization"] = f"Bearer {tok['access_token']}"

        m = c.post(
            "/maquinas",
            json={
                "codigo": "E2E-01",
                "descricao": "Fresadora",
                "setor": "Usinagem",
                "intervalo_manutencao_horas": 250,
                "limite_alerta_horas": 25,
            },
        ).json()
        mid = m["id"]
        hoje = date.today()
        d = [(hoje - timedelta(days=n)).isoformat() for n in (30, 20, 10, 5, 0)]

        def situacao():
            return c.get(f"/maquinas/{mid}/situacao").json()["situacao"]

        assert (
            c.post(
                f"/maquinas/{mid}/usos", json={"horas_acumuladas": 100, "data": d[0], "responsavel": "Ana"}
            ).status_code
            == 201
        )
        assert situacao() == "em_dia"
        c.post(f"/maquinas/{mid}/usos", json={"horas_acumuladas": 230, "data": d[1], "responsavel": "Ana"})
        assert situacao() == "proxima"
        assert any(x["id"] == mid for x in c.get("/maquinas", params={"situacao": "pendente"}).json())
        c.post(f"/maquinas/{mid}/usos", json={"horas_acumuladas": 260, "data": d[2], "responsavel": "Ana"})
        assert situacao() == "atrasada"

        r = c.post(
            f"/maquinas/{mid}/manutencoes",
            json={
                "tipo": "preventiva",
                "data": d[3],
                "horimetro": 262,
                "responsavel": "Bia",
                "descricao": "Troca de óleo e filtros",
            },
        )
        assert r.status_code == 201
        assert situacao() == "em_dia"
        assert all(x["id"] != mid for x in c.get("/maquinas", params={"situacao": "pendente"}).json())

        assert c.delete(f"/maquinas/{mid}/manutencoes/{r.json()['id']}").status_code == 405
        assert [u["horas_acumuladas"] for u in c.get(f"/maquinas/{mid}/usos").json()] == [100, 230, 260]
        assert len(c.get(f"/maquinas/{mid}/manutencoes").json()) == 1
        assert "http_requests_total" in c.get("/metrics").text
