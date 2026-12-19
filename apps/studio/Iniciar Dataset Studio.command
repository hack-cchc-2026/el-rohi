#!/bin/bash
# Doble clic: inicia FAENA Dataset Studio en http://127.0.0.1:9100 y abre el navegador.
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "Creando entorno (.venv)…"; uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt || exit 1
fi
if lsof -ti tcp:9100 -sTCP:LISTEN >/dev/null; then echo "Ya está corriendo."; open "http://127.0.0.1:9100"; exit 0; fi
(sleep 2; open "http://127.0.0.1:9100") &
.venv/bin/python run.py
