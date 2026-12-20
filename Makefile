.PHONY: install demo index search eval test doctor clean

install:
	python -m venv .venv
	.venv/bin/pip install --upgrade pip
	.venv/bin/pip install -e .
	.venv/bin/pip install pytest

demo: install
	.venv/bin/python scripts/make_demo.py
	.venv/bin/python -m asdama_finder.cli index

index:
	.venv/bin/python -m asdama_finder.cli index

search:
	.venv/bin/python -m asdama_finder.cli search "$(IMG)"

eval:
	.venv/bin/python -m asdama_finder.cli eval demo_queries/manifest.csv

test:
	.venv/bin/python scripts/run_tests.py

doctor:
	.venv/bin/python -m asdama_finder.cli doctor

clean:
	rm -rf data/images data/index data/catalog.json demo_queries .pytest_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +