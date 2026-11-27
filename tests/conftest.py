import os

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("LOG_LEVEL", "WARNING")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import carregar_config  # noqa: E402
from app.main import create_app  # noqa: E402

MAQUINA = {
    "codigo": "TOR-001",
    "descricao": "Torno CNC",
    "setor": "Usinagem",
    "intervalo_manutencao_horas": 500,
    "limite_alerta_horas": 50,
    "horas_acumuladas": 0,
}


@pytest.fixture
def app():
    return create_app(carregar_config())


@pytest.fixture
def client(app):
    return TestClient(app)


def token(client, username="admin", password="admin123"):
    r = client.post("/auth/token", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth(client):
    return token(client)


@pytest.fixture
def maquina(client, auth):
    r = client.post("/maquinas", json=MAQUINA, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()
