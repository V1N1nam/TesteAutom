"""Nível contrato: documento OpenAPI válido e respostas aderentes aos schemas publicados."""

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from openapi_spec_validator import validate

from tests.conftest import MAQUINA

ESPERADOS = {
    ("post", "/maquinas"),
    ("get", "/maquinas"),
    ("get", "/maquinas/{maquina_id}"),
    ("put", "/maquinas/{maquina_id}/plano"),
    ("get", "/maquinas/{maquina_id}/situacao"),
    ("post", "/maquinas/{maquina_id}/usos"),
    ("get", "/maquinas/{maquina_id}/usos"),
    ("post", "/maquinas/{maquina_id}/manutencoes"),
    ("get", "/maquinas/{maquina_id}/manutencoes"),
    ("post", "/auth/token"),
}


@pytest.fixture
def spec(app):
    return app.openapi()


def test_documento_openapi_valido(spec):
    validate(spec)
    assert spec["openapi"].startswith("3.1")


def test_endpoints_do_quadro_6_publicados(spec):
    publicados = {(m, p) for p, ops in spec["paths"].items() for m in ops}
    assert publicados == ESPERADOS


def test_rotas_de_negocio_exigem_bearer(spec):
    for path, ops in spec["paths"].items():
        if path == "/auth/token":
            continue
        for op in ops.values():
            assert op.get("security") == [{"HTTPBearer": []}], path
            assert "401" in op["responses"], path


def test_openapi_versionado_em_dia(spec):
    """O openapi.json commitado deve ser igual ao gerado (rode scripts/export_openapi.py)."""
    arquivo = Path(__file__).parents[2] / "openapi.json"
    assert json.loads(arquivo.read_text(encoding="utf-8")) == spec


def _validar(spec, metodo, path_template, resposta):
    op = spec["paths"][path_template][metodo]
    codigo = str(resposta.status_code)
    assert codigo in op["responses"], f"{metodo.upper()} {path_template} -> {codigo} não documentado"
    conteudo = op["responses"][codigo].get("content", {}).get("application/json")
    if conteudo:
        schema = {**conteudo["schema"], "components": spec["components"]}
        erros = list(Draft202012Validator(schema).iter_errors(resposta.json()))
        assert not erros, [e.message for e in erros]


def test_respostas_seguem_schema(client, auth, spec):
    r = client.post("/maquinas", json=MAQUINA, headers=auth)
    _validar(spec, "post", "/maquinas", r)
    mid = r.json()["id"]
    _validar(spec, "post", "/maquinas", client.post("/maquinas", json=MAQUINA, headers=auth))  # 409
    _validar(spec, "post", "/maquinas", client.post("/maquinas", json={}, headers=auth))  # 422
    _validar(spec, "get", "/maquinas", client.get("/maquinas", headers=auth))
    _validar(spec, "get", "/maquinas", client.get("/maquinas"))  # 401
    _validar(spec, "get", "/maquinas/{maquina_id}", client.get(f"/maquinas/{mid}", headers=auth))
    _validar(spec, "get", "/maquinas/{maquina_id}", client.get("/maquinas/nao", headers=auth))  # 404
    _validar(
        spec,
        "put",
        "/maquinas/{maquina_id}/plano",
        client.put(
            f"/maquinas/{mid}/plano",
            json={"intervalo_manutencao_horas": 400, "limite_alerta_horas": 40},
            headers=auth,
        ),
    )
    uso = {"horas_acumuladas": 10, "data": "2026-10-01", "responsavel": "Ana"}
    _validar(
        spec,
        "post",
        "/maquinas/{maquina_id}/usos",
        client.post(f"/maquinas/{mid}/usos", json=uso, headers=auth),
    )
    _validar(
        spec,
        "post",
        "/maquinas/{maquina_id}/usos",
        client.post(f"/maquinas/{mid}/usos", json={**uso, "horas_acumuladas": 1}, headers=auth),
    )  # 422 RN02
    _validar(spec, "get", "/maquinas/{maquina_id}/usos", client.get(f"/maquinas/{mid}/usos", headers=auth))
    man = {
        "tipo": "preventiva",
        "data": "2026-10-02",
        "horimetro": 20,
        "responsavel": "Bia",
        "descricao": "Revisão",
    }
    _validar(
        spec,
        "post",
        "/maquinas/{maquina_id}/manutencoes",
        client.post(f"/maquinas/{mid}/manutencoes", json=man, headers=auth),
    )
    _validar(
        spec,
        "get",
        "/maquinas/{maquina_id}/manutencoes",
        client.get(f"/maquinas/{mid}/manutencoes", headers=auth),
    )
    _validar(
        spec, "get", "/maquinas/{maquina_id}/situacao", client.get(f"/maquinas/{mid}/situacao", headers=auth)
    )
    _validar(
        spec,
        "post",
        "/auth/token",
        client.post("/auth/token", json={"username": "admin", "password": "admin123"}),
    )
    _validar(
        spec, "post", "/auth/token", client.post("/auth/token", json={"username": "admin", "password": "x"})
    )
