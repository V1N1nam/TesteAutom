"""Nível segurança: autenticação e autorização (OWASP API Security Top 10 2023)."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from tests.conftest import MAQUINA, token

ROTAS = [
    ("post", "/maquinas"),
    ("get", "/maquinas"),
    ("get", "/maquinas/x"),
    ("put", "/maquinas/x/plano"),
    ("get", "/maquinas/x/situacao"),
    ("post", "/maquinas/x/usos"),
    ("get", "/maquinas/x/usos"),
    ("post", "/maquinas/x/manutencoes"),
    ("get", "/maquinas/x/manutencoes"),
    ("delete", "/maquinas/x/manutencoes/y"),
]


@pytest.mark.parametrize("metodo,rota", ROTAS)
def test_ct09_sem_token_401_em_todas_as_rotas(client, metodo, rota):
    r = getattr(client, metodo)(rota)
    assert r.status_code == 401
    assert r.headers["WWW-Authenticate"] == "Bearer"


def _forjar(app, **claims):
    cfg = app.state.config
    base = {
        "sub": "admin",
        "setores": ["*"],
        "iss": cfg.jwt_issuer,
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + timedelta(minutes=5),
    }
    base.update(claims)
    return base


@pytest.mark.parametrize(
    "descricao,gerar",
    [
        ("malformado", lambda app: "abc.def.ghi"),
        ("assinatura errada", lambda app: jwt.encode(_forjar(app), "x" * 40, algorithm="HS256")),
        (
            "expirado",
            lambda app: jwt.encode(
                _forjar(app, exp=datetime.now(UTC) - timedelta(seconds=1)),
                app.state.config.jwt_secret,
                algorithm="HS256",
            ),
        ),
        (
            "emissor errado",
            lambda app: jwt.encode(_forjar(app, iss="outro"), app.state.config.jwt_secret, algorithm="HS256"),
        ),
        ("alg none", lambda app: jwt.encode(_forjar(app), None, algorithm="none")),
        (
            "sem setores",
            lambda app: jwt.encode(
                {k: v for k, v in _forjar(app).items() if k != "setores"},
                app.state.config.jwt_secret,
                algorithm="HS256",
            ),
        ),
    ],
)
def test_tokens_invalidos_401(app, client, descricao, gerar):
    r = client.get("/maquinas", headers={"Authorization": f"Bearer {gerar(app)}"})
    assert r.status_code == 401, descricao


def test_esquema_basic_rejeitado(client):
    assert client.get("/maquinas", headers={"Authorization": "Basic YWRtaW46YWRtaW4xMjM="}).status_code == 401


def test_login_invalido_401(client):
    assert client.post("/auth/token", json={"username": "admin", "password": "errada"}).status_code == 401
    assert client.post("/auth/token", json={"username": "ninguem", "password": "x"}).status_code == 401


def test_bola_maquina_de_outro_setor_retorna_404(client, auth):
    """API1:2023: usuário do setor Usinagem não acessa máquina da Estamparia pelo id."""
    outra = client.post(
        "/maquinas", json={**MAQUINA, "codigo": "PRE-9", "setor": "Estamparia"}, headers=auth
    ).json()
    usinagem = token(client, "usinagem", "usinagem123")
    for sufixo in ("", "/situacao", "/usos", "/manutencoes"):
        assert client.get(f"/maquinas/{outra['id']}{sufixo}", headers=usinagem).status_code == 404
    assert (
        client.post(
            f"/maquinas/{outra['id']}/usos",
            json={"horas_acumuladas": 1, "data": "2026-10-01", "responsavel": "X"},
            headers=usinagem,
        ).status_code
        == 404
    )
    assert (
        client.put(
            f"/maquinas/{outra['id']}/plano",
            json={"intervalo_manutencao_horas": 10, "limite_alerta_horas": 1},
            headers=usinagem,
        ).status_code
        == 404
    )
    assert client.get("/maquinas", headers=usinagem).json() == []
    # e o próprio setor continua acessível
    propria = client.post("/maquinas", json=MAQUINA, headers=usinagem)
    assert propria.status_code == 201
    assert [m["codigo"] for m in client.get("/maquinas", headers=usinagem).json()] == ["TOR-001"]


def test_cadastro_em_setor_sem_permissao_403(client):
    usinagem = token(client, "usinagem", "usinagem123")
    r = client.post("/maquinas", json={**MAQUINA, "setor": "Estamparia"}, headers=usinagem)
    assert r.status_code == 403


def test_payload_xss_armazenado_como_texto(client, auth):
    """Entrada não é interpretada; resposta é JSON (sem HTML)."""
    xss = "<script>alert(1)</script>"
    r = client.post("/maquinas", json={**MAQUINA, "descricao": xss}, headers=auth)
    assert r.status_code == 201
    assert r.headers["content-type"].startswith("application/json")
    assert r.json()["descricao"] == xss


def test_config_exige_segredo_em_producao(monkeypatch):
    from app.config import carregar_config

    monkeypatch.setenv("APP_ENV", "producao")
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(RuntimeError):
        carregar_config()
    monkeypatch.setenv("JWT_SECRET", "curto")
    with pytest.raises(RuntimeError):
        carregar_config()
    monkeypatch.setenv("JWT_SECRET", "s" * 40)
    monkeypatch.delenv("API_USERS", raising=False)
    with pytest.raises(RuntimeError):
        carregar_config()
