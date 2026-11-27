"""Dados fictícios para demonstração e atalho para rodar localmente.

Uso:  python -m app.demo      (sobe em http://127.0.0.1:8000/painel e abre o navegador)
"""

from __future__ import annotations

import os
import threading
import webbrowser
from datetime import date, timedelta

from app.domain import ServicoManutencao, TipoManutencao

# codigo, descricao, setor, intervalo, limite, horimetro na ultima manutencao, horas desde entao,
# dias desde a manutencao, responsavel
MAQUINAS = [
    ("TOR-001", "Torno CNC Romi D800", "Usinagem", 500, 50, 6420, 422, 44, "J. Almeida"),
    ("FRE-004", "Centro de usinagem vertical", "Usinagem", 400, 40, 3540, 375, 37, "J. Almeida"),
    ("PRE-012", "Prensa excêntrica 80 t", "Estamparia", 250, 25, 12020, 290, 56, "R. Souza"),
    ("INJ-002", "Injetora 220 t", "Plásticos", 600, 60, 7880, 224, 22, "M. Lima"),
    ("CMP-001", "Compressor de parafuso 50 hp", "Utilidades", 1000, 100, 20520, 930, 80, "C. Pereira"),
    ("SOL-007", "Robô de solda MIG", "Soldagem", 800, 80, 4880, 350, 30, "R. Souza"),
    ("RET-003", "Retífica plana tangencial", "Usinagem", 300, 30, 2660, 331, 58, "J. Almeida"),
    ("ESP-005", "Esteira de expedição", "Expedição", 700, 70, 9500, 370, 39, "M. Lima"),
]


def popular(svc: ServicoManutencao) -> None:
    """Cria o histórico pela própria camada de serviço, respeitando RN01 a RN06."""
    hoje = date.today()
    for cod, desc, setor, intervalo, limite, ref, desde, dias, resp in MAQUINAS:
        m = svc.cadastrar_maquina(cod, desc, setor, intervalo, limite, horas_acumuladas=ref - 300)
        d0 = hoje - timedelta(days=dias + 30)
        svc.registrar_uso(m.id, ref - 120, d0 + timedelta(days=12), "T. Ramos")
        svc.registrar_manutencao(
            m.id, TipoManutencao.PREVENTIVA, hoje - timedelta(days=dias), ref, resp, "Troca de óleo e filtros"
        )
        for frac, delta in ((0.25, 0.75), (0.6, 0.4), (1.0, 0.05)):
            svc.registrar_uso(
                m.id, ref + round(desde * frac), hoje - timedelta(days=round(dias * delta)), "T. Ramos"
            )


def main() -> None:  # pragma: no cover - atalho manual
    import uvicorn

    os.environ.setdefault("APP_ENV", "dev")
    os.environ["DEMO_DATA"] = "1"
    porta = int(os.getenv("PORT", "8000"))
    url = f"http://127.0.0.1:{porta}/painel"
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    print(f"\n  Painel: {url}\n  Swagger: http://127.0.0.1:{porta}/docs\n  Login: admin / admin123\n")
    uvicorn.run("app.main:app", host="127.0.0.1", port=porta)


if __name__ == "__main__":  # pragma: no cover
    main()
