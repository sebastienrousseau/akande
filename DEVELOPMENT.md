<!-- SPDX-License-Identifier: Apache-2.0 OR MIT -->

# Development

The single entry point for working on `akande`: toolchain, how to
reproduce every CI gate locally, where tests live, and how releases happen.

## Toolchain

| Tool | Version | Where it is pinned |
| :--- | :--- | :--- |
| Python | 3.12 for local development; 3.11 is the floor | `pyproject.toml` (`requires-python = ">=3.11"`), CI matrix 3.11 to 3.14 |
| uv / pip | Latest | `requirements.txt` for pinned dependencies; `pyproject.toml` for ranges |

```bash
git clone https://github.com/sebastienrousseau/akande
cd akande
uv venv
uv pip install -e ".[all,dev]" mcp
```

## Reproducing every CI gate

| Gate | Local command | Purpose |
| :--- | :--- | :--- |
| Tests & Coverage | `uv run --extra dev pytest` | Run test suite with >= 95% line+branch coverage gate |
| Lint | `uv run --extra dev ruff check .` | Verify code quality and styling rules |
| Formatting | `uv run --extra dev ruff format --check .` | Verify code formatting |
| Typecheck | `uv run --extra dev mypy akande` | Static type checking |
| Security | `uv run --extra dev bandit -r akande -ll -q` | Security linter |
| Vulnerabilities | `uv run --extra dev pip-audit --skip-editable --ignore-vuln PYSEC-2026-2132` | Dependency CVE audit |
| Regression suite | `./scripts/regression.sh` | Clean-environment end-to-end regression |

## Test layout

```
tests/
  test_<module>.py      unit tests, one file per module or concern
  test_tools.py         tools testing including SSRF prevention
  test_server_routes.py route testing and voice hardening assertions
  test_stt.py           STT backend and transcriber tests
  test_watermark.py     AudioSeal watermarking unit and integration tests
```

## Releasing

`release-please` (`.github/workflows/release-please.yml`) keeps the
release PR `chore(main): release <ver>` up to date: version bump,
`CHANGELOG.md`, `.release-please-manifest.json`. It does not tag or
publish: `release-please-config.json` sets `"skip-github-release": true`,
because its tags are lightweight and unsigned, and a release it creates
with `GITHUB_TOKEN` does not trigger `.github/workflows/publish.yml`.

After the maintainer merges the release PR, `scripts/release.sh` does
the rest from the maintainer's machine:

1. Write the Highlights, 2 to 4 bullets of the form
   `* **Headline**: one or two plain sentences.`, no heading, to
   `/tmp/akande/highlights-v<ver>.md` (or pass `--highlights FILE`).
2. Check the gates without changing anything:

   ```bash
   zsh scripts/release.sh --preflight
   ```

   It requires that main's HEAD is the merge of the release PR, with 0
   open Dependabot alerts, 0 open issues, every check on that commit
   green, and the Highlights file present.
3. Release:

   ```bash
   zsh scripts/release.sh
   ```

   It creates the signed annotated tag `v<ver>` (message
   `akande v<ver>`, signed with `~/.ssh/id_ed25519`, override with
   `AKANDE_SIGNING_KEY`), verifies it with `git verify-tag`, and pushes
   it. It then creates the GitHub release `akande <ver>` with the
   maintainer's `gh` login, which triggers `publish.yml` (PyPI Trusted
   Publishing). It waits for that run, checks the wheel and sdist
   against PyPI's SHA-256, attaches them, completes the notes
   (Highlights, What's Changed, Checksums, Full Changelog), and audits
   the live release.
4. Finally it moves the release PR from `autorelease: pending` to
   `autorelease: tagged`. Until that label changes, `release-please`
   refuses to open the next release PR ("There are untagged, merged
   release PRs outstanding - aborting"); it opens it on the next push
   to main.

Each step checks what already exists, so a failed run can be rerun and
resumes where it stopped.

Tagging and publishing no longer depend on a `RELEASE_PLEASE_TOKEN`
secret. Without one, `release-please` pushes the release PR with
`GITHUB_TOKEN`, so CI does not run on that PR; it runs on the merge
commit on main, and `scripts/release.sh` refuses to tag until those
checks are green.
