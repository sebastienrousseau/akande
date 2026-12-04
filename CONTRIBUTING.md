<!-- SPDX-FileCopyrightText: 2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com> -->
<!-- SPDX-License-Identifier: Apache-2.0 OR MIT -->

# Contributing to Àkàndé

Thanks for your interest in contributing. This document describes the
ground rules and the local development loop.

## Code of Conduct

By participating you agree to abide by the [Code of Conduct](CODE_OF_CONDUCT.md).

## Reporting bugs and security issues

- **Non-security bugs**: open a GitHub issue using the bug-report template.
- **Security vulnerabilities**: please do not open a public issue. Follow
  the disclosure process in [SECURITY.md](SECURITY.md).

## Development setup

```bash
git clone https://github.com/sebastienrousseau/akande.git
cd akande

# System deps (one-off)
# macOS:  brew install portaudio ffmpeg
# Ubuntu: sudo apt install portaudio19-dev ffmpeg

python -m venv .venv && source .venv/bin/activate
pip install --upgrade pip setuptools wheel
pip install -e ".[all,dev]"

cp .env.example .env
# Edit .env to set OPENAI_API_KEY or another provider
```

## Local quality gates (mirror of CI)

```bash
# Single command for all local gates
make check

# Or run each gate directly:
uv run --extra dev ruff check .
uv run --extra dev ruff format --check .
uv run --extra dev mypy akande
uv run --extra dev pytest
uv run --extra dev bandit -r akande -ll -q
uv run --extra dev pip-audit --skip-editable --ignore-vuln PYSEC-2026-2132
```

All gates (including the >= 95% line+branch coverage floor and McCabe
complexity <= 10) must pass before a PR is mergeable.

### One-command regression suite

For the "does a fresh install actually work?" question — what you
want before a release tag or when reviewing someone else's
environment-sensitive PR — run:

```bash
./scripts/regression.sh                # tears down + recreates the venv
./scripts/regression.sh --keep-venv    # keep the venv for inspection
./scripts/regression.sh --skip-gates   # only validate install + smoke
```

The script runs six phases (fresh venv → install → import smoke →
CLI smoke → quality gates → summary) and writes per-phase logs to
`.regression-logs/` so a failure tells you exactly which step
regressed.

A fast subset for tight loops is wired into `make smoke` — it
re-runs the import and CLI smoke tests against the *active* venv
without tearing anything down.

## Pull-request workflow

1. Fork the repo and create a feature branch from `main`
   (e.g. `feat/`*xxx*, `fix/`*yyy*, `docs/`*zzz*).
2. Keep PRs small and focused. Prefer multiple small PRs over a single
   large one.
3. Follow [Conventional Commits](https://www.conventionalcommits.org/)
   in commit messages (`feat:`, `fix:`, `docs:`, `chore:`, `refactor:`,
   `test:`, `perf:`, `ci:`).
4. Add or update tests for any user-visible behaviour change.
5. Update `README.md` and any affected docs.
6. Fill in the PR template; link the issue it resolves.
7. CI must be green (lint, test, typecheck, security, build).

## Commit signing

The project uses signed commits where possible. See the
[GitHub docs on commit signing](https://docs.github.com/en/authentication/managing-commit-signature-verification)
for setup.

## Style

- **Python**: `ruff check .` (including `C901` McCabe ceiling <= 10) and
  `ruff format --check .` (line length 72).
- **Type hints**: required for everything under `akande/providers/`,
  `akande/cache.py`, `akande/budgets.py`, and `akande/exceptions.py`.
  Encouraged everywhere else.
- **Docstrings**: short imperative summaries; avoid restating the
  signature.
- **Comments**: explain *why*, not *what*. Don't leave commented-out
  code in PRs.

## What we are *not* looking for in v0.0.x

To keep the v0.0.6 release scope coherent the following are out of
scope and will be politely declined or deferred:

- Tauri desktop / mobile wrappers (v0.0.7+).
- Wake-word implementations and skill marketplaces (v0.0.7+).
- Home Assistant integrations (v0.0.7+).
- Provider additions beyond the existing 10 (after MCP lands, route
  via MCP instead).
- Breaking API changes to the public CLI surface.

See `~/Drop/akande-ip.md` or the GitHub project board for the
authoritative scope.

## Release process

Maintainer-only. Releases progress strictly along `0.0.x` in `0.0.1`
increments via `feat/v<next-version>` pull requests into `main`
followed by `release-please` (`.github/workflows/release-please.yml`)
and OIDC PyPI Trusted Publishing (`.github/workflows/publish.yml`).
Configure a fine-grained repository secret `RELEASE_PLEASE_TOKEN`
(`Contents: Read and write`, `Pull requests: Read and write` on
`sebastienrousseau/akande`) so `release-please` PRs and `publish.yml`
trigger downstream workflows automatically without `GITHUB_TOKEN`
suppression.

## Licence

By contributing, you agree that your contributions will be dual
licensed under the [Apache 2.0](LICENSE-APACHE) and [MIT](LICENSE-MIT)
licences.
