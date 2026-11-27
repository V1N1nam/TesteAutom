"""Nível integração: API + repositório via requisições HTTP (CT01 a CT08)."""

from tests.conftest import MAQUINA, token


def test_ct01_cadastrar_maquina_valida(client, auth):
    r = client.post("/maquinas", json=MAQUINA, headers=auth)
    assert r.status_code == 201
    corpo = r.json()
    assert corpo["codigo"] == "TOR-001" and corpo["id"]
    assert client.get(f"/maquinas/{corpo['id']}", headers=auth).json() == corpo


def test_ct02_codigo_duplicado_409(client, auth, maquina):
    r = client.post("/maquinas", json=MAQUINA, headers=auth)
    assert r.status_code == 409
    assert r.json()["regra"] == "RN01"


def test_ct03_horas_inferiores_422(client, auth, maquina):
    url = f"/maquinas/{maquina['id']}/usos"
    assert (
        client.post(
            url, json={"horas_acumuladas": 100, "data": "2026-10-01", "responsavel": "Ana"}, headers=auth
        ).status_code
        == 201
    )
    r = client.post(
        url, json={"horas_acumuladas": 90, "data": "2026-10-02", "responsavel": "Ana"}, headers=auth
    )
    assert r.status_code == 422
    assert r.json()["regra"] == "RN02"


def test_ct04_data_anterior_422(client, auth, maquina):
    url = f"/maquinas/{maquina['id']}/usos"
    client.post(url, json={"horas_acumuladas": 100, "data": "2026-10-05", "responsavel": "Ana"}, headers=auth)
    r = client.post(
        url, json={"horas_acumuladas": 110, "data": "2026-10-01", "responsavel": "Ana"}, headers=auth
    )
    assert r.status_code == 422
    assert r.json()["regra"] == "RN03"


def test_ct05_historico_cronologico(client, auth, maquina):
    url = f"/maquinas/{maquina['id']}/manutencoes"
    for i, d in enumerate(["2026-09-01", "2026-09-15", "2026-10-01"]):
        r = client.post(
            url,
            json={
                "tipo": "preventiva",
                "data": d,
                "horimetro": i * 100,
                "responsavel": "Bia",
                "descricao": f"M{i}",
            },
            headers=auth,
        )
        assert r.status_code == 201
    r = client.get(url, headers=auth)
    assert r.status_code == 200
    assert [m["data"] for m in r.json()] == ["2026-09-01", "2026-09-15", "2026-10-01"]


def test_ct06_situacao_atrasada(client, auth, maquina):
    mid = maquina["id"]
    client.post(
        f"/maquinas/{mid}/usos",
        json={"horas_acumuladas": 501, "data": "2026-10-01", "responsavel": "Ana"},
        headers=auth,
    )
    r = client.get(f"/maquinas/{mid}/situacao", headers=auth)
    assert r.status_code == 200
    assert r.json()["situacao"] == "atrasada"
    assert r.json()["horas_restantes"] == -1


def test_ct07_alterar_ou_excluir_manutencao_405(client, auth, maquina):
    mid = maquina["id"]
    r = client.post(
        f"/maquinas/{mid}/manutencoes",
        json={
            "tipo": "corretiva",
            "data": "2026-10-01",
            "horimetro": 10,
            "responsavel": "Bia",
            "descricao": "x",
        },
        headers=auth,
    )
    man_id = r.json()["id"]
    for metodo in ("put", "patch", "delete"):
        r = getattr(client, metodo)(f"/maquinas/{mid}/manutencoes/{man_id}", headers=auth)
        assert r.status_code == 405, metodo
        assert r.json()["regra"] == "RN06"
    assert client.delete(f"/maquinas/{mid}/manutencoes", headers=auth).status_code == 405
    assert client.delete(f"/maquinas/{mid}/usos/qualquer", headers=auth).status_code == 405
    assert len(client.get(f"/maquinas/{mid}/manutencoes", headers=auth).json()) == 1


def test_ct08_maquina_inexistente_404(client, auth):
    for sufixo in ("", "/situacao", "/usos", "/manutencoes"):
        r = client.get(f"/maquinas/00000000-0000-0000-0000-000000000000{sufixo}", headers=auth)
        assert r.status_code == 404, sufixo
    r = client.post(
        "/maquinas/nao-existe/usos",
        json={"horas_acumuladas": 1, "data": "2026-10-01", "responsavel": "A"},
        headers=auth,
    )
    assert r.status_code == 404


def test_rn04_manutencao_reinicia_contagem(client, auth, maquina):
    mid = maquina["id"]
    client.post(
        f"/maquinas/{mid}/usos",
        json={"horas_acumuladas": 520, "data": "2026-10-01", "responsavel": "Ana"},
        headers=auth,
    )
    assert client.get(f"/maquinas/{mid}/situacao", headers=auth).json()["situacao"] == "atrasada"
    client.post(
        f"/maquinas/{mid}/manutencoes",
        json={
            "tipo": "preventiva",
            "data": "2026-10-02",
            "horimetro": 525,
            "responsavel": "Bia",
            "descricao": "Revisão",
        },
        headers=auth,
    )
    sit = client.get(f"/maquinas/{mid}/situacao", headers=auth).json()
    assert sit["situacao"] == "em_dia" and sit["horimetro_referencia"] == 525


def test_rf06_listar_pendentes(client, auth, maquina):
    outra = client.post("/maquinas", json={**MAQUINA, "codigo": "PRE-01"}, headers=auth).json()
    client.post(
        f"/maquinas/{outra['id']}/usos",
        json={"horas_acumuladas": 460, "data": "2026-10-01", "responsavel": "Ana"},
        headers=auth,
    )
    r = client.get("/maquinas", params={"situacao": "pendente"}, headers=auth)
    assert r.status_code == 200
    assert [(m["codigo"], m["situacao"]) for m in r.json()] == [("PRE-01", "proxima")]
    assert len(client.get("/maquinas", headers=auth).json()) == 2
    assert [m["codigo"] for m in client.get("/maquinas?situacao=em_dia", headers=auth).json()] == ["TOR-001"]
    assert client.get("/maquinas?situacao=invalida", headers=auth).status_code == 422


def test_put_plano_idempotente(client, auth, maquina):
    url = f"/maquinas/{maquina['id']}/plano"
    corpo = {"intervalo_manutencao_horas": 300, "limite_alerta_horas": 30}
    r1 = client.put(url, json=corpo, headers=auth)
    r2 = client.put(url, json=corpo, headers=auth)
    assert r1.status_code == r2.status_code == 200
    assert r1.json() == r2.json()
    assert (
        client.put(
            url, json={"intervalo_manutencao_horas": 30, "limite_alerta_horas": 30}, headers=auth
        ).status_code
        == 422
    )


def test_validacao_de_entrada(client, auth):
    casos = [
        {**MAQUINA, "codigo": ""},
        {**MAQUINA, "codigo": "com espaço"},
        {**MAQUINA, "descricao": "   "},
        {**MAQUINA, "intervalo_manutencao_horas": -50},
        {**MAQUINA, "limite_alerta_horas": "abc"},
        {**MAQUINA, "campo_extra": 1},
        {k: v for k, v in MAQUINA.items() if k != "setor"},
        {**MAQUINA, "descricao": "x" * 20001},
    ]
    for corpo in casos:
        r = client.post("/maquinas", json=corpo, headers=auth)
        assert r.status_code == 422, corpo
        assert r.json()["erro"] == "dados_invalidos"


def test_tipo_manutencao_enum(client, auth, maquina):
    r = client.post(
        f"/maquinas/{maquina['id']}/manutencoes",
        json={
            "tipo": "preditiva",
            "data": "2026-10-01",
            "horimetro": 1,
            "responsavel": "B",
            "descricao": "x",
        },
        headers=auth,
    )
    assert r.status_code == 422


def test_health_e_metricas(client, auth, maquina):
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").json()["status"] == "ok"
    m = client.get("/metrics").text
    assert "http_requests_total" in m and 'route="/maquinas"' in m


def test_request_id_propagado(client, auth):
    r = client.get("/maquinas", headers={**auth, "X-Request-ID": "abc-123"})
    assert r.headers["X-Request-ID"] == "abc-123"


def test_painel_web_servido(client):
    r = client.get("/painel")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]


def test_dados_de_demonstracao(monkeypatch, auth):
    from fastapi.testclient import TestClient

    from app.config import carregar_config
    from app.main import create_app

    monkeypatch.setenv("DEMO_DATA", "1")
    c = TestClient(create_app(carregar_config()))
    h = token(c)
    todas = c.get("/maquinas", headers=h).json()
    assert len(todas) == 8
    sit = sorted(m["situacao"] for m in todas)
    assert sit.count("atrasada") == 2 and sit.count("proxima") == 2 and sit.count("em_dia") == 4
