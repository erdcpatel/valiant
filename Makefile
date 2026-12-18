PYTHON ?= /Users/dhavalpatel/workspace/venv/py313/bin/python

.PHONY: install dev test lint build bundle check

install:
	$(PYTHON) -m pip install -e .

dev:
	$(PYTHON) -m valiantflow.cli.main serve --host 127.0.0.1 --port 8000

test:
	$(PYTHON) -m pytest tests/

lint:
	cd frontend && npm run lint

build:
	cd frontend && npm run lint && npm run build
	$(PYTHON) scripts/bundle_assets.py

check: test lint
	$(PYTHON) -m build
	$(PYTHON) -m twine check dist/*
