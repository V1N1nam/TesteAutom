"""Gera openapi.json a partir do código (contrato versionado no repositório)."""

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("APP_ENV", "dev")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app  # noqa: E402

destino = Path(__file__).resolve().parents[1] / "openapi.json"
destino.write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Contrato gravado em {destino}")
