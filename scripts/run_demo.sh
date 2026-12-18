#!/usr/bin/env bash
# Полный офлайн-прогон демо: сборка данных -> индекс -> поиск по всем фото -> eval.
# Использование:  bash scripts/run_demo.sh
set -euo pipefail
cd "$(dirname "$0")/.."

PY=.venv/bin/python
[ -x "$PY" ] || PY=python3

echo "== make_demo =="
"$PY" scripts/make_demo.py

echo "== index =="
PYTHONPATH=src "$PY" -m asdama_finder.cli index

echo "== search: товар есть в базе =="
PYTHONPATH=src "$PY" -m asdama_finder.cli search demo_queries/query_00.jpg || true

echo "== search: неоднозначность =="
PYTHONPATH=src "$PY" -m asdama_finder.cli search demo_queries/query_amb.jpg || true

echo "== search: не найдено =="
PYTHONPATH=src "$PY" -m asdama_finder.cli search demo_queries/query_none.jpg || true

echo "== eval =="
PYTHONPATH=src "$PY" -m asdama_finder.cli eval demo_queries/manifest.csv