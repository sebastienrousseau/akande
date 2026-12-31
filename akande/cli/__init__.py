# SPDX-FileCopyrightText: 2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT
# Copyright (C) 2026 Sebastien Rousseau.
#
# Licensed under the Apache License, Version 2.0 (the "License").
"""Subcommand router for the Àkàndé CLI.

Used by ``akande/__main__.py``: :func:`dispatch_subcommand` runs a
subcommand and returns its exit code.  Without a command the caller
starts the interactive TUI / classic loop; a word that is no command
is an error, never the start of a conversation.
"""

from __future__ import annotations

import argparse
import difflib
import sys
from collections.abc import Callable, Iterator
from typing import TypeAlias

from .audit import verify_command, verify_watermark_command
from .data import data_command
from .install_local import install_local_command
from .mcp import mcp_command
from .server import server_command
from .skill import skill_command

_COMMAND_HANDLERS: dict[str, Callable[[argparse.Namespace], int]] = {
    "data": data_command,
    "verify-audit": verify_command,
    "verify-pdf": verify_command,
    "verify-watermark": verify_watermark_command,
    "mcp": mcp_command,
    "install-local": install_local_command,
    "skill": skill_command,
    "server": server_command,
}

KNOWN_SUBCOMMANDS = set(_COMMAND_HANDLERS)


# What ``add_subparsers`` returns; argparse has no public name for it.
_Commands: TypeAlias = (
    "argparse._SubParsersAction[argparse.ArgumentParser]"
)


def _add_data(sub: _Commands) -> None:
    data_parser = sub.add_parser(
        "data",
        help="GDPR data subject controls (export / delete)",
    )
    data_sub = data_parser.add_subparsers(dest="data_command")

    export = data_sub.add_parser(
        "export",
        help=(
            "Dump the conversations + turns of every day for a "
            "user as JSON"
        ),
    )
    export.add_argument(
        "--user",
        default="default",
        help="Data subject identifier (default: 'default')",
    )
    export.add_argument(
        "--output",
        type=str,
        help="Write JSON here (default: stdout)",
    )

    delete = data_sub.add_parser(
        "delete",
        help=(
            "Delete the conversations, files, saved answers and "
            "memories of every day for a user"
        ),
    )
    delete.add_argument(
        "--user",
        required=True,
        help="Data subject identifier to delete",
    )
    delete.add_argument(
        "--yes",
        action="store_true",
        help="Delete; without it, only say what would go",
    )
    delete.add_argument(
        "--unnamed",
        action="store_true",
        help=(
            "Also delete the briefings, audio files and logs of days "
            "that other people used too, and the history of memories "
            "deleted earlier: they do not say whose they are"
        ),
    )


def _add_verify(sub: _Commands) -> None:
    for name in ("verify-audit", "verify-pdf"):
        v = sub.add_parser(
            name,
            help=(
                "Verify a signed audit sidecar JSON file "
                "(produced alongside every signed briefing)"
            ),
        )
        v.add_argument(
            "path",
            help="Path to the .audit.json file (or .pdf)",
        )

    vw = sub.add_parser(
        "verify-watermark",
        help=(
            "Detect the AudioSeal watermark in an audio file "
            "(MP3 or WAV)"
        ),
    )
    vw.add_argument(
        "path",
        help="Path to the audio file to inspect",
    )
    vw.add_argument(
        "--threshold",
        type=float,
        default=0.5,
        help=(
            "Confidence threshold for declaring the watermark "
            "present (default 0.5)"
        ),
    )


def _add_skill(sub: _Commands) -> None:
    skill_parser = sub.add_parser(
        "skill",
        help="Manage skills (list / enable / disable / consent / revoke)",
    )
    skill_sub = skill_parser.add_subparsers(dest="skill_command")
    skill_sub.add_parser("list", help="List registered skills")
    for action in ("enable", "disable", "consent", "revoke"):
        ap = skill_sub.add_parser(
            action,
            help=f"{action} a skill by name",
        )
        ap.add_argument("name", help="Skill name")


def _add_install_local(sub: _Commands) -> None:
    install_local = sub.add_parser(
        "install-local",
        help=(
            "Bootstrap the fully-offline Àkàndé stack "
            "(checks Ollama, pulls the LLM model, installs "
            "local STT, writes an offline .env)"
        ),
    )
    install_local.add_argument(
        "--model",
        default="llama3.1",
        help="Ollama LLM model to pull (default llama3.1)",
    )
    install_local.add_argument(
        "--env-path",
        default=".env",
        help="Where to write the merged .env (default ./.env)",
    )
    install_local.add_argument(
        "--dry-run",
        action="store_true",
        help="Print intended actions without executing them",
    )


def _add_mcp(sub: _Commands) -> None:
    mcp_parser = sub.add_parser(
        "mcp",
        help="Model Context Protocol integration (server + client)",
    )
    mcp_sub = mcp_parser.add_subparsers(dest="mcp_command")
    mcp_serve = mcp_sub.add_parser(
        "serve",
        help=(
            "Run Àkàndé as an MCP server (stdio by default; "
            "--http for the streamable HTTP transport)"
        ),
    )
    mcp_serve.add_argument(
        "--http",
        action="store_true",
        help="Use streamable HTTP transport instead of stdio",
    )
    mcp_list = mcp_sub.add_parser(
        "list",
        help=(
            "List configured upstream MCP servers from "
            "~/.akande/mcp.json, or tools from a named server"
        ),
    )
    mcp_list.add_argument(
        "server",
        nargs="?",
        help="Name of the upstream server to introspect",
    )


def _add_server(sub: _Commands) -> None:
    server_parser = sub.add_parser(
        "server",
        help=(
            "Start the CherryPy briefing server in the "
            "foreground (used by the Go TUI and headless "
            "deployments)"
        ),
    )
    server_parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host (default 127.0.0.1)",
    )
    server_parser.add_argument(
        "--port",
        type=int,
        default=8080,
        help="Bind port (default 8080)",
    )


def _build_parser() -> argparse.ArgumentParser:
    """The command line; ``make man`` builds the manual page from it."""
    parser = argparse.ArgumentParser(
        prog="akande",
        description=("Self-hosted, provider-agnostic voice assistant"),
        # ``__main__`` looks for ``--classic`` in full.
        allow_abbrev=False,
    )
    # ``dispatch_subcommand`` and ``__main__.run`` act on these two
    # before the parser runs; they stand here for the help.
    parser.add_argument(
        "-V",
        "--version",
        action="store_true",
        help="Print the version and exit",
    )
    parser.add_argument(
        "--classic",
        action="store_true",
        help="Talk in the plain terminal, without the full-screen view",
    )
    sub = parser.add_subparsers(title="commands", dest="command")
    for add in (
        _add_data,
        _add_verify,
        _add_skill,
        _add_install_local,
        _add_mcp,
        _add_server,
    ):
        add(sub)
    return parser


def _print_version() -> int:
    try:
        from importlib.metadata import version

        print(version("akande"))
    except Exception:
        print("akande (version unknown)")
    return 0


def _command_names(
    parser: argparse.ArgumentParser, before: str = ""
) -> Iterator[str]:
    """Yield every command as it is typed, such as ``data delete``."""
    for action in parser._actions:
        if not isinstance(action, argparse._SubParsersAction):
            continue
        for name, child in action.choices.items():
            yield before + name
            yield from _command_names(child, f"{before}{name} ")


def _nearest_command(
    words: list[str], parser: argparse.ArgumentParser
) -> str | None:
    """Return the command that ``words`` most likely stand for.

    The last word of a command counts too, so ``delte`` finds
    ``data delete``.
    """
    typed = " ".join(words[:2]).lower()
    first = words[0].lower()
    best, name_of_best = 0.0, None
    for name in _command_names(parser):
        score = max(
            _likeness(typed, name),
            _likeness(first, name),
            _likeness(first, name.split()[-1]),
        )
        if score > best:
            best, name_of_best = score, name
    return name_of_best if best >= 0.6 else None


def _likeness(typed: str, name: str) -> float:
    return difflib.SequenceMatcher(None, typed, name).ratio()


def _reject_unknown(
    words: list[str], parser: argparse.ArgumentParser
) -> int:
    """Say that there is no such command; return the usage status."""
    message = f"akande: error: no such command: {words[0]!r}."
    nearest = _nearest_command(words, parser)
    if nearest:
        message += f" Did you mean 'akande {nearest}'?"
    print(message, file=sys.stderr)
    print("'akande --help' lists the commands.", file=sys.stderr)
    return 2


def dispatch_subcommand(
    argv: list[str] | None = None,
) -> int | None:
    """Route ``argv`` to a subcommand handler.

    Returns ``None`` when no command is given (so the caller
    proceeds to the interactive loop).  Returns an integer exit code
    otherwise; it is 2 for a word that is no command.  An unknown
    option ends in ``SystemExit(2)``, as argparse does it.

    Special cases:
    - ``akande --help`` / ``akande -h``: print the top-level help
      and exit 0.  Without this, the caller would fall through to
      ``_build_akande()`` which complains about a missing
      ``OPENAI_API_KEY`` — a confusing first-run experience.
    - ``akande --version`` / ``-V``: print the installed package
      version and exit 0.
    """
    args_list = list(argv if argv is not None else sys.argv[1:])
    if args_list and args_list[0] in {"--help", "-h"}:
        _build_parser().print_help()
        return 0
    if args_list and args_list[0] in {"--version", "-V"}:
        return _print_version()
    parser = _build_parser()
    words = [arg for arg in args_list if not arg.startswith("-")]
    if words and words[0] not in KNOWN_SUBCOMMANDS:
        return _reject_unknown(words, parser)
    ns = parser.parse_args(args_list)
    if ns.version:
        return _print_version()
    if ns.command is None:
        return None
    return _COMMAND_HANDLERS[ns.command](ns)
