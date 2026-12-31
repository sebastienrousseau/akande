# SPDX-FileCopyrightText: 2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT
"""Every file that names the version names the one of pyproject.toml.

release-please raises the version in the files of its configuration,
so each of them has to stand there as well.
"""

import json
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

WHERE = {
    "akande/__init__.py": r'^__version__ = "([^"]+)"',
    "CITATION.cff": r'^version: "([^"]+)"',
    "man/akande.1": r'^\.TH .*"akande ([0-9.]+)"',
}


def _named_in(path, pattern):
    text = (ROOT / path).read_text(encoding="utf-8")
    found = re.search(pattern, text, re.MULTILINE)
    assert found, f"{path} names no version"
    return found[1]


def _version():
    with (ROOT / "pyproject.toml").open("rb") as file:
        return tomllib.load(file)["project"]["version"]


@pytest.mark.parametrize("path", WHERE)
def test_version_is_the_one_of_the_project(path):
    assert _named_in(path, WHERE[path]) == _version()


def test_manifest_names_the_same_version():
    manifest = json.loads(
        (ROOT / ".release-please-manifest.json").read_text()
    )
    assert manifest == {".": _version()}


@pytest.mark.parametrize("path", WHERE)
def test_release_please_raises_each_of_them(path):
    config = json.loads(
        (ROOT / "release-please-config.json").read_text()
    )
    assert path in config["packages"]["."]["extra-files"]
    text = (ROOT / path).read_text(encoding="utf-8")
    line = next(
        line
        for line in text.splitlines()
        if re.match(WHERE[path], line)
    )
    if not path.endswith(".py"):
        assert "x-release-please-version" in line
