# SPDX-FileCopyrightText: 2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT
"""A mistyped command is an error and starts no conversation."""

import sys

import pytest

from akande import __main__ as entry
from akande.cli import KNOWN_SUBCOMMANDS, dispatch_subcommand

MISTYPED = [
    (["delte"], "data delete"),
    (["data-delete"], "data delete"),
    (["exprot"], "data export"),
    (["Data"], "data"),
    (["severs"], "server"),
    (["--classic", "servr"], "server"),
    (["verify-adio"], "verify-audit"),
    (["mpc", "serve"], "mcp serve"),
    (["install"], "install-local"),
]


@pytest.fixture
def no_conversation(tmp_path, monkeypatch):
    """Fail as soon as anything would start to talk to a provider."""

    def refuse(*_args, **_kwargs):
        raise AssertionError("a conversation would start")

    monkeypatch.setattr(entry, "_build_akande", refuse)
    monkeypatch.setattr(entry, "get_provider", refuse)
    monkeypatch.setattr(entry, "basic_config", refuse)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _run(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["akande", *args])
    with pytest.raises(SystemExit) as end:
        entry.run()
    return end.value.code


@pytest.mark.parametrize(("typed", "meant"), MISTYPED)
def test_mistyped_command_names_the_nearest(
    typed, meant, no_conversation, monkeypatch, capsys
):
    assert _run(monkeypatch, *typed) == 2
    said = capsys.readouterr()
    assert said.out == ""
    assert f"Did you mean 'akande {meant}'?" in said.err
    assert list(no_conversation.iterdir()) == []


def test_far_off_word_gets_no_guess(
    no_conversation, monkeypatch, capsys
):
    assert _run(monkeypatch, "what", "is", "tea") == 2
    said = capsys.readouterr().err
    assert "no such command: 'what'" in said
    assert "Did you mean" not in said
    assert "akande --help" in said


@pytest.mark.parametrize("option", ["--clasic", "--class", "-x"])
def test_mistyped_option_is_an_error(
    option, no_conversation, monkeypatch, capsys
):
    assert _run(monkeypatch, option) == 2
    assert option in capsys.readouterr().err


@pytest.mark.parametrize("args", [[], ["--classic"]])
def test_without_a_command_the_caller_goes_on(args):
    assert dispatch_subcommand(args) is None


def test_version_counts_after_another_option(capsys):
    assert dispatch_subcommand(["--classic", "--version"]) == 0
    assert "." in capsys.readouterr().out


@pytest.mark.parametrize("name", sorted(KNOWN_SUBCOMMANDS))
def test_every_command_is_still_known(name, capsys):
    with pytest.raises(SystemExit) as end:
        dispatch_subcommand([name, "--help"])
    assert end.value.code == 0
