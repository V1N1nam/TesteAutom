"""Nível unidade: RN01 a RN06 e cálculo da RN05, sem HTTP e sem banco."""

import threading
from dataclasses import FrozenInstanceError
from datetime import date, timedelta

import pytest

from app.domain import (
    Conflito,
    NaoEncontrado,
    RegraViolada,
    Repositorio,
    ServicoManutencao,
    Situacao,
    TipoManutencao,
    calcular_situacao,
)

D1, D2, D3 = date(2026, 10, 1), date(2026, 10, 5), date(2026, 10, 10)


@pytest.fixture
def svc():
    return ServicoManutencao(Repositorio())


@pytest.fixture
def maq(svc):
    return svc.cadastrar_maquina("TOR-001", "Torno", "Usinagem", 500, 50)


# RN01
def test_rn01_codigo_duplicado_rejeitado(svc, maq):
    with pytest.raises(Conflito) as e:
        svc.cadastrar_maquina("TOR-001", "Outro", "Usinagem", 100, 10)
    assert e.value.regra == "RN01"


def test_rn01_unicidade_ignora_caixa_e_espacos(svc, maq):
    with pytest.raises(Conflito):
        svc.cadastrar_maquina("  tor-001 ", "Outro", "Usinagem", 100, 10)


@pytest.mark.parametrize("intervalo,limite", [(0, 0), (-5, 1), (100, 100), (100, 150), (100, -1)])
def test_plano_invalido_rejeitado(svc, intervalo, limite):
    with pytest.raises(RegraViolada):
        svc.cadastrar_maquina("X", "X", "S", intervalo, limite)


def test_horas_iniciais_negativas_rejeitadas(svc):
    with pytest.raises(RegraViolada):
        svc.cadastrar_maquina("X", "X", "S", 100, 10, horas_acumuladas=-1)


# RN02
def test_rn02_horas_inferiores_rejeitadas(svc, maq):
    svc.registrar_uso(maq.id, 100, D1, "Ana")
    with pytest.raises(RegraViolada) as e:
        svc.registrar_uso(maq.id, 99.9, D2, "Ana")
    assert e.value.regra == "RN02"


def test_rn02_horas_iguais_aceitas(svc, maq):
    svc.registrar_uso(maq.id, 100, D1, "Ana")
    svc.registrar_uso(maq.id, 100, D2, "Ana")
    assert maq.horas_acumuladas == 100


def test_rn02_manutencao_com_horimetro_inferior_rejeitada(svc, maq):
    svc.registrar_uso(maq.id, 200, D1, "Ana")
    with pytest.raises(RegraViolada) as e:
        svc.registrar_manutencao(maq.id, TipoManutencao.PREVENTIVA, D2, 150, "Bia", "Troca")
    assert e.value.regra == "RN02"


# RN03
def test_rn03_data_anterior_rejeitada(svc, maq):
    svc.registrar_uso(maq.id, 100, D2, "Ana")
    with pytest.raises(RegraViolada) as e:
        svc.registrar_uso(maq.id, 120, D1, "Ana")
    assert e.value.regra == "RN03"


def test_rn03_vale_entre_uso_e_manutencao(svc, maq):
    svc.registrar_manutencao(maq.id, TipoManutencao.PREVENTIVA, D3, 10, "Bia", "Revisão")
    with pytest.raises(RegraViolada) as e:
        svc.registrar_uso(maq.id, 20, D2, "Ana")
    assert e.value.regra == "RN03"


def test_rn03_mesma_data_aceita(svc, maq):
    svc.registrar_uso(maq.id, 10, D1, "Ana")
    svc.registrar_uso(maq.id, 20, D1, "Ana")
    assert [u.horas_acumuladas for u in svc.listar_usos(maq.id)] == [10, 20]


def test_data_futura_rejeitada(svc, maq):
    with pytest.raises(RegraViolada):
        svc.registrar_uso(maq.id, 10, date.today() + timedelta(days=1), "Ana")


# RN04
def test_rn04_horimetro_da_manutencao_vira_referencia(svc, maq):
    svc.registrar_uso(maq.id, 480, D1, "Ana")
    assert calcular_situacao(maq).situacao == Situacao.PROXIMA
    svc.registrar_manutencao(maq.id, TipoManutencao.PREVENTIVA, D2, 490, "Bia", "Revisão")
    sit = svc.situacao(maq.id)
    assert sit.horimetro_referencia == 490
    assert sit.horas_desde_ultima == 0
    assert sit.horas_restantes == 500
    assert sit.situacao == Situacao.EM_DIA


def test_rn04_referencia_antes_da_primeira_manutencao_e_horimetro_do_cadastro(svc):
    m = svc.cadastrar_maquina("P-1", "Prensa", "Estamparia", 100, 10, horas_acumuladas=1000)
    sit = svc.situacao(m.id)
    assert sit.horas_desde_ultima == 0
    assert sit.situacao == Situacao.EM_DIA


# RN05 (valores-limite)
@pytest.mark.parametrize(
    "horas,esperado",
    [
        (0, Situacao.EM_DIA),
        (449.99, Situacao.EM_DIA),
        (450, Situacao.PROXIMA),  # restantes == limite -> próxima
        (500, Situacao.PROXIMA),  # desde == intervalo, ainda não ultrapassou
        (500.01, Situacao.ATRASADA),
        (900, Situacao.ATRASADA),
    ],
)
def test_rn05_limites(svc, maq, horas, esperado):
    svc.registrar_uso(maq.id, horas, D1, "Ana")
    assert svc.situacao(maq.id).situacao == esperado


def test_rn05_horas_restantes_negativas_quando_atrasada(svc, maq):
    svc.registrar_uso(maq.id, 520, D1, "Ana")
    assert svc.situacao(maq.id).horas_restantes == -20


def test_rn05_limite_zero(svc):
    m = svc.cadastrar_maquina("Z", "Z", "S", 100, 0)
    svc.registrar_uso(m.id, 99, D1, "Ana")
    assert svc.situacao(m.id).situacao == Situacao.EM_DIA
    svc.registrar_uso(m.id, 100, D1, "Ana")
    assert svc.situacao(m.id).situacao == Situacao.PROXIMA


def test_plano_altera_situacao(svc, maq):
    svc.registrar_uso(maq.id, 300, D1, "Ana")
    svc.definir_plano(maq.id, 250, 20)
    assert svc.situacao(maq.id).situacao == Situacao.ATRASADA


def test_rf06_filtro_pendentes(svc, maq):
    outra = svc.cadastrar_maquina("B", "B", "S", 100, 10)
    svc.registrar_uso(outra.id, 95, D1, "Ana")
    pendentes = svc.listar_maquinas({Situacao.PROXIMA, Situacao.ATRASADA})
    assert [m.codigo for m in pendentes] == ["B"]


# RN06
def test_rn06_eventos_sao_imutaveis(svc, maq):
    uso = svc.registrar_uso(maq.id, 10, D1, "Ana")
    man = svc.registrar_manutencao(maq.id, TipoManutencao.CORRETIVA, D1, 10, "Bia", "Ajuste")
    with pytest.raises(FrozenInstanceError):
        uso.horas_acumuladas = 0
    with pytest.raises(FrozenInstanceError):
        man.descricao = "alterada"
    assert not any(hasattr(svc, n) for n in ("excluir_uso", "alterar_manutencao"))


# RF04
def test_rf04_historico_em_ordem_cronologica(svc, maq):
    svc.registrar_manutencao(maq.id, TipoManutencao.PREVENTIVA, D1, 10, "Bia", "1")
    svc.registrar_manutencao(maq.id, TipoManutencao.CORRETIVA, D2, 20, "Bia", "2")
    svc.registrar_manutencao(maq.id, TipoManutencao.PREVENTIVA, D2, 30, "Bia", "3")
    assert [m.descricao for m in svc.listar_manutencoes(maq.id)] == ["1", "2", "3"]


def test_maquina_inexistente(svc):
    with pytest.raises(NaoEncontrado):
        svc.situacao("nao-existe")


def test_concorrencia_nao_viola_rn02(svc, maq):
    """Lançamentos simultâneos: o lock garante que nenhum valor menor seja aceito depois."""
    erros = []

    def lancar(h):
        try:
            svc.registrar_uso(maq.id, h, D1, "Ana")
        except RegraViolada:
            erros.append(h)

    threads = [threading.Thread(target=lancar, args=(h,)) for h in range(1, 201)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    usos = [u.horas_acumuladas for u in svc.listar_usos(maq.id)]
    assert usos == sorted(usos)
    assert len(usos) + len(erros) == 200
    assert maq.horas_acumuladas == max(usos)
