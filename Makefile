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
#   make man             build the manual page man/akande.1
#   make man-check       fail when that page is out of date or has a fault
#   make smoke           fast smoke pass (imports + CLI --help)
#   make run             launch the TUI / classic CLI
#   make clean           remove build artefacts

# Copyright (C) 2023-2026 Sebastien Rousseau.
# Apache-2.0 / MIT — see LICENSE-*.

.PHONY: help install dev check test lint format typecheck audit man man-check smoke regression run clean

help:
	@echo "Common targets:"
	@echo "  install      runtime + dev install into the active venv"
	@echo "  check        full local gate (lint + typecheck + test + audit)"
	@echo "  test         pytest with >=95% coverage gate"
	@echo "  lint         ruff check + ruff format --check"
	@echo "  format       ruff format"
	@echo "  typecheck    mypy"
	@echo "  audit        bandit + pip-audit"
	@echo "  man          build the manual page man/akande.1"
	@echo "  man-check    fail when that page is out of date"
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


# The manual page is built from the argument parser and man/akande.include.
# It is committed, because the wheel installs it (share/man/man1) and a
# wheel is built without akande's dependencies. MAN_EPOCH is the day its
# text last changed, 2026-12-31, in seconds. release-please keeps the version in the first line.
MAN_EPOCH := 1798675200
MAN_PAGE := man/akande.1
MAN_PYTHON ?= uv run --extra dev python

man:
	SOURCE_DATE_EPOCH=$(MAN_EPOCH) COLUMNS=80 \
	$(MAN_PYTHON) -W ignore -c 'from argparse_manpage.cli import main; main()' \
	  --module akande.cli --function _build_parser --prog akande \
	  --project-name akande \
	  --version "$$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)" \
	  --description "voice assistant that writes structured briefings" \
	  --manual-title "akande manual" --author "Sebastien Rousseau" \
	  --url https://github.com/sebastienrousseau/akande \
	  --format single-commands-section \
	  --include man/akande.include --output $(MAN_PAGE)
	sed '1s/$$/ \\" x-release-please-version/' $(MAN_PAGE) > $(MAN_PAGE).new
	mv $(MAN_PAGE).new $(MAN_PAGE)

man-check:
	mkdir -p build
	$(MAKE) --no-print-directory man MAN_PAGE=build/akande.1
	diff -u man/akande.1 build/akande.1
	said=$$(man --warnings -E UTF-8 -l -Tutf8 -Z man/akande.1 2>&1 >/dev/null); \
	test -z "$$said" || { echo "$$said"; exit 1; }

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
