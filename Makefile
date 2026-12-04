# SPDX-FileCopyrightText: 2023-2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT
#
# Basic Makefile for the Àkàndé application.
#
# Common targets:
#   make install         install the runtime + dev extras into the active venv
#   make check           run lint, format check, typecheck, pytest (>=95%), and audit
#   make test            run pytest with >=95% coverage gate
#   make lint            run ruff lint + formatting checks
#   make format          format Python code with ruff
#   make typecheck       run mypy
#   make audit           run bandit + pip-audit
#   make regression      tear down everything + fresh install + full test sweep
#   make smoke           fast smoke pass (imports + CLI --help)
#   make run             launch the TUI / classic CLI
#   make clean           remove build artefacts

# Copyright (C) 2023-2026 Sebastien Rousseau.
# Apache-2.0 / MIT — see LICENSE-*.

.PHONY: help install dev check test lint format typecheck audit smoke regression run clean

help:
	@echo "Common targets:"
	@echo "  install      runtime + dev install into the active venv"
	@echo "  check        full local gate (lint + typecheck + test + audit)"
	@echo "  test         pytest with >=95% coverage gate"
	@echo "  lint         ruff check + ruff format --check"
	@echo "  format       ruff format"
	@echo "  typecheck    mypy"
	@echo "  audit        bandit + pip-audit"
	@echo "  smoke        fast smoke: imports + CLI --help"
	@echo "  regression   fresh-install + full gates (./scripts/regression.sh)"
	@echo "  run          launch the assistant"
	@echo "  clean        rm build artefacts"

install:
	pip install --upgrade pip setuptools wheel
	pip install -e ".[all,dev]" mcp

dev: install

check: lint typecheck test audit

test:
	uv run --extra dev pytest

lint:
	uv run --extra dev ruff check .
	uv run --extra dev ruff format --check .

format:
	uv run --extra dev ruff format .

typecheck:
	uv run --extra dev mypy akande

audit:
	uv run --extra dev bandit -r akande -ll -q
	uv run --extra dev pip-audit --skip-editable --ignore-vuln PYSEC-2026-2132


smoke:
	python -m tests.smoke_imports
	python -m akande --help > /dev/null
	@echo "✓ smoke passed"

regression:
	./scripts/regression.sh

run:
	python -m akande

clean:
	rm -rf __pycache__
	rm -rf build/
	rm -rf dist/
	rm -rf htmlcov/
	rm -rf .pytest_cache/
	rm -rf .mypy_cache/
	rm -f  coverage.xml .coverage
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
