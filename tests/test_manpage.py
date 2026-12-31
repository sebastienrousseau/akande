# SPDX-FileCopyrightText: 2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT
"""The manual page says what ``akande --help`` says, both ways."""

from __future__ import annotations

import argparse
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from akande import __version__
from akande.cli import _build_parser, dispatch_subcommand

PAGE = Path(__file__).resolve().parents[1] / "man" / "akande.1"
OPTION = r"(?<![\w-])--?[a-zA-Z][a-z-]*"
SECTIONS = [
    "NAME",
    "SYNOPSIS",
    "DESCRIPTION",
    "OPTIONS",
    "COMMANDS",
    "EXIT STATUS",
    "ENVIRONMENT",
    "FILES",
    "EXAMPLES",
    "REPORTING BUGS",
    "SEE ALSO",
]


def _parsers(
    parser: argparse.ArgumentParser,
) -> Iterator[argparse.ArgumentParser]:
    yield parser
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for child in action.choices.values():
                yield from _parsers(child)


def _offered() -> dict[str, set[str]]:
    """Command -> the options its ``--help`` lists."""
    found = {}
    for parser in _parsers(_build_parser()):
        text = parser.format_help().split("\noptions:\n")[1]
        entries = re.findall(r"^  (-.*?)(?:  |$)", text, re.MULTILINE)
        found[parser.prog] = set(re.findall(OPTION, " ".join(entries)))
    return found


def _page() -> str:
    text = PAGE.read_text(encoding="utf-8").replace("\\-", "-")
    return text.replace(".SH\n", ".SH ")


def _documented() -> dict[str, set[str]]:
    """Command -> the options that the page lists."""
    text = _page()
    general = text.split(".SH OPTIONS\n")[1].split("\n.SH ")[0]
    parts = {"akande": general}
    commands = text.split(".SH COMMANDS\n")[1].split("\n.SH ")[0]
    for block in commands.split(".SS \\fB")[1:]:
        name, _, rest = block.partition("\\fR")
        parts[name] = rest
    found = {}
    for name, body in parts.items():
        entries = re.findall(r"^\.TP\n(\\fB-.*)$", body, re.MULTILINE)
        plain = re.sub(r"\\f[BIR]", " ", " ".join(entries))
        found[name] = set(re.findall(OPTION, plain))
        if "[-h]" in body:  # only in the usage line of a command
            found[name] |= {"-h", "--help"}
    return found


def test_the_page_and_the_help_have_the_same_commands_and_options():
    offered = _offered()
    assert "--classic" in offered["akande"]
    assert "--http" in offered["akande mcp serve"]
    assert _documented() == offered


def test_the_page_has_every_section_in_order():
    found = re.findall(r"^\.SH (.+)$", _page(), re.MULTILINE)
    assert [name for name in found if name in SECTIONS] == SECTIONS


def test_the_page_names_the_version():
    title = _page().splitlines()[0]
    assert f'"akande {__version__}"' in title


@pytest.mark.parametrize("option", ["-h", "--help", "-V", "--version"])
def test_help_and_version_print_to_stdout_and_end_well(option, capsys):
    assert dispatch_subcommand([option]) == 0
    said = capsys.readouterr()
    assert said.out.strip()
    assert said.err == ""
