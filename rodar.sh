#!/usr/bin/env sh
# Sobe a API com dados de demonstração e abre o painel no navegador.
set -e
python3 -m pip install -r requirements.txt
python3 -m app.demo
