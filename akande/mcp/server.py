# SPDX-FileCopyrightText: 2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT
# Copyright (C) 2026 Sebastien Rousseau.
#
# Licensed under the Apache License, Version 2.0 (the "License").
"""MCP server — exposes Àkàndé's capabilities to MCP clients.

Run with::

    akande mcp serve         # stdio transport (Claude Desktop default)
    akande mcp serve --http  # streamable HTTP + SSE (network deployments)

Tools published:

- ``akande.briefing`` — call the configured LLM provider and return
  a BLUF-formatted briefing for a question (single-turn).
- ``akande.web_search`` / ``akande.fetch_url`` — the two built-in
  tools from :mod:`akande.tools`.
- ``akande.verify_audit`` — verify a signed PDF / .audit.json
  sidecar (Ed25519).
- ``akande.verify_watermark`` — detect the AudioSeal watermark in
  an audio file.
- ``akande.conversation_list`` — list recent conversations for a
  user id.

Why expose these?  Because the MCP ecosystem (97M+ monthly SDK
downloads, every major vendor supports it as of mid-2026) is the
distribution surface for tool integrations.  Listing Àkàndé tools
on it means Claude Desktop users can use them with zero changes
to Àkàndé itself.
"""

from __future__ import annotations

import inspect
import json
import logging
from typing import Annotated, Any

from pydantic import Field

from akande.tools import default_registry
from akande.tools.base import ToolError, ToolRegistry

logger = logging.getLogger(__name__)

SERVER_NAME = "akande"

# What ``tools/list`` publishes for the four tools defined here; the
# docstrings below stay developer notes.  tests/test_mcp_descriptions.py
# fails when a description stops naming a returned field or a sibling.
DESCRIPTIONS: dict[str, str] = {
    "briefing": (
        "Answer one question as an executive briefing in BLUF form "
        "(bottom line first, then context, analysis and "
        "recommendations, in prose paragraphs), written by the LLM "
        "provider configured on the server: LLM_PROVIDER (default "
        "openai) with the model in OPENAI_DEFAULT_MODEL, else "
        "gpt-4o-mini, so set that to a model the provider serves. "
        "Single turn: no history is read or saved, so the answer "
        "does not appear in conversation_list, and no audit sidecar "
        "is written for verify_audit. It does not browse: to ground "
        "a briefing in current sources, call web_search and "
        "fetch_url first and put what they return into the "
        "question. Each call is one request to the provider, billed "
        "to the operator's key. Returns the briefing as plain text, "
        "the provider's reply verbatim, or an empty string when the "
        "provider returns no content. Fails with an error when the "
        "provider name is unknown, its API key is missing, "
        "AKANDE_MODE=offline refuses a non-local provider, or the "
        "provider request fails."
    ),
    "verify_audit": (
        "Check the Ed25519 signature on a briefing's audit sidecar, "
        "the .audit.json record Akande writes next to a briefing "
        "PDF, to show the record was signed by this installation "
        "and not altered since. Use verify_watermark instead to "
        "check the AudioSeal watermark in generated audio. The "
        "sidecar is only read; the public key comes from "
        "AKANDE_HOME/keys (default ~/.akande/keys), and when no key "
        "exists yet a new key pair is created there, so a sidecar "
        "signed elsewhere reports FAIL. Returns one line of text: "
        "'OK    signature verifies for <path>', 'FAIL  signature "
        "does NOT verify for <path>' (also for a sidecar with no "
        "signature block), or 'FAIL  audit sidecar not found: "
        "<path>', where <path> is the sidecar file inspected. A "
        "sidecar that is not JSON or has missing or unexpected "
        "manifest fields returns an error."
    ),
    "verify_watermark": (
        "Detect the AudioSeal watermark Akande can embed in the "
        "speech it synthesises (EU AI Act Article 50 marking), to "
        "check whether an audio file on the server came from "
        "Akande's text-to-speech. Use verify_audit instead to check "
        "a briefing's signed .audit.json record. Needs the "
        "akande[watermark] extra (audioseal, torch, torchaudio) on "
        "the server; the detector model loads on first use. "
        "Read-only. Returns one line of text: 'PRESENT "
        "confidence=<0.000 to 1.000> for <path>' or 'ABSENT "
        "confidence=... for <path>', where confidence is the "
        "detector's mean probability and PRESENT means it is above "
        "0.5; audio that cannot be decoded reports ABSENT with "
        "confidence=0.000. Returns a line starting 'FAIL audio file "
        "not found' when the path is not a file, and one starting "
        "'FAIL audioseal not installed' when the extra is missing."
    ),
    "conversation_list": (
        "List the conversations Akande's web server has saved for "
        "one user, most recently updated first, to find a past "
        "thread's id. Reads the conversations.db SQLite store in "
        "today's date-stamped output directory (./YYYY-MM-DD/ under "
        "the server's working directory); conversations saved on "
        "earlier days sit in earlier directories and are not "
        "listed. When that directory or database does not exist it "
        "is created empty and the result is []. Metadata only: no "
        "MCP tool reads a conversation's turns, and briefing does "
        "not save its answers here. Returns a JSON array of objects "
        "with id (the conversation identifier), title (null unless "
        "one was set; the web UI sets none), created_at and "
        "updated_at (UTC, 'YYYY-MM-DD HH:MM:SS'). An unknown "
        "user_id returns []."
    ),
}


def _require_mcp_sdk() -> Any:
    """Return the MCP server class for whichever SDK major is installed.

    ``mcp`` 2.0 renamed ``FastMCP`` to ``MCPServer``; the constructor
    and the ``.tool()`` / ``.run()`` surface this module relies on are
    unchanged, so either class works. ``pyproject`` allows
    ``mcp>=0.9,<3``, so both have to be supported.
    """
    missing = ImportError(
        "The 'mcp' package is required to run the Àkàndé "
        "MCP server.  Install it with: "
        "pip install akande[mcp]"
    )
    try:
        import mcp.server as mcp_server  # type: ignore[import-not-found]
    except ImportError as exc:
        raise missing from exc

    for attr in ("MCPServer", "FastMCP"):
        server_cls = getattr(mcp_server, attr, None)
        if server_cls is not None:
            return server_cls
    raise missing


def briefing(
    question: Annotated[
        str,
        Field(
            description=(
                "The question or topic to brief on, in plain text, "
                "from the user's request, for example 'Should we "
                "move our EU workloads to a sovereign cloud this "
                "year?'. Include any web_search or fetch_url text "
                "the briefing should rely on."
            )
        ),
    ],
) -> str:  # pragma: no cover - mcp tool callback
    """Generate a BLUF-formatted executive briefing for a question.

    Calls the LLM provider configured by ``LLM_PROVIDER``
    (default ``openai``).  Returns the assistant's response
    verbatim.  This is the headline Àkàndé capability — most
    MCP clients should reach for it first.
    """
    from akande.config import OPENAI_DEFAULT_MODEL
    from akande.providers import get_provider
    from akande.services import SYSTEM_PROMPT

    provider = get_provider()
    response = provider.generate_response_sync(
        question,
        SYSTEM_PROMPT,
        OPENAI_DEFAULT_MODEL or "gpt-4o-mini",
        None,
    )
    try:
        return str(response.choices[0].message.content or "")
    except (AttributeError, IndexError, TypeError):
        return ""


def verify_audit(
    path: Annotated[
        str,
        Field(
            description=(
                "Path on the server's filesystem to the .audit.json "
                "sidecar, or to the briefing .pdf it sits beside (the "
                "tool then reads <pdf>.audit.json), for example "
                "'2026-12-05/briefing.pdf'. Relative paths resolve "
                "against the server's working directory."
            )
        ),
    ],
) -> str:  # pragma: no cover - mcp tool callback
    """Verify the Ed25519 signature on a sidecar audit JSON.

    Pass the path to either the ``.audit.json`` sidecar or the
    ``.pdf`` it was emitted alongside.  Returns ``OK`` or
    ``FAIL`` plus the path inspected.
    """
    from pathlib import Path

    from akande.audit import AUDIT_SUFFIX, verify_sidecar

    target = Path(path)
    if target.suffix.lower() == ".pdf":
        target = Path(str(target) + AUDIT_SUFFIX)
    if not target.is_file():
        return f"FAIL  audit sidecar not found: {target}"
    ok = verify_sidecar(target)
    return (
        f"OK    signature verifies for {target}"
        if ok
        else f"FAIL  signature does NOT verify for {target}"
    )


def verify_watermark(
    path: Annotated[
        str,
        Field(
            description=(
                "Path on the server's filesystem to the audio file, "
                "usually one Akande's text-to-speech wrote, for "
                "example '2026-12-05/answer.mp3'. Files ending .wav "
                "are decoded as WAV and all others as MP3."
            )
        ),
    ],
) -> str:  # pragma: no cover - mcp tool callback
    """Detect the AudioSeal watermark in an audio file.

    Returns ``PRESENT``/``ABSENT`` plus the mean detector
    confidence.  Requires the ``audioseal`` package to be
    installed (``pip install akande[watermark]``); reports
    the missing-dep state honestly otherwise.
    """
    from pathlib import Path

    from akande.watermark import (
        _audioseal_available,
        detect_watermark,
    )

    target = Path(path)
    if not target.is_file():
        return f"FAIL audio file not found: {target}"
    if not _audioseal_available():
        return "FAIL audioseal not installed — cannot verify watermark"
    suffix = target.suffix.lower().lstrip(".")
    fmt = suffix if suffix in {"mp3", "wav"} else "mp3"
    present, confidence = detect_watermark(target.read_bytes(), fmt=fmt)
    label = "PRESENT" if present else "ABSENT"
    return f"{label} confidence={confidence:.3f} for {target}"


def conversation_list(  # pragma: no cover - mcp tool callback
    user_id: Annotated[
        str,
        Field(
            description=(
                "Owner of the conversations. The web UI saves every "
                "conversation as 'default' (the default); use another "
                "id only if the operator stores conversations under "
                "it, the same id `akande data export --user` takes."
            )
        ),
    ] = "default",
    limit: Annotated[
        int,
        Field(
            description=(
                "Most conversations to return, newest first (default "
                "20). Raise it to look further back in today's store."
            )
        ),
    ] = 20,
) -> str:
    """List recent conversations for a user.

    Returns JSON-encoded ``[{id, title, created_at, updated_at}]``
    sorted by ``updated_at`` descending.  Useful as the entry
    point for an MCP client that wants to drill into a past
    thread.
    """
    from akande.conversation import ConversationStore

    store = ConversationStore()
    convs = store.list(user_id=user_id, limit=int(limit))
    return json.dumps(
        [
            {
                "id": c.id,
                "title": c.title,
                "created_at": str(c.created_at),
                "updated_at": str(c.updated_at),
            }
            for c in convs
        ],
        sort_keys=True,
    )


def build_server(
    tool_registry: ToolRegistry | None = None,
) -> Any:
    """Construct a :class:`mcp.server.FastMCP` populated with Àkàndé tools.

    Factored out of :func:`serve` so tests can introspect the
    registered tools without driving the transport.
    """
    FastMCP = _require_mcp_sdk()
    registry = tool_registry or default_registry()
    app = FastMCP(SERVER_NAME)

    for name in registry.names():
        tool = registry.get(name)
        if tool is not None:
            _register_tool(app, tool)

    for callback in (
        briefing,
        verify_audit,
        verify_watermark,
        conversation_list,
    ):
        app.tool(description=DESCRIPTIONS[callback.__name__])(callback)

    logger.info(
        "Akande MCP server built",
        extra={
            "event": "MCPServer:Built",
            "extra_data": {
                "tool_names": list_tool_names(app),
            },
        },
    )
    return app


def list_tool_names(app: Any) -> list[str]:
    """Best-effort introspection of registered tool names.

    FastMCP doesn't ship a stable ``list`` accessor across versions,
    so we probe a couple of plausible internals and fall back to an
    empty list.  Used for logging only — never for dispatch.
    """
    for attr in ("_tool_manager", "_tools", "tools"):
        obj = getattr(app, attr, None)
        if obj is None:
            continue
        for sub in (
            "_tools",
            "tools",
            "list_tools",
        ):
            inner = getattr(obj, sub, None)
            if isinstance(inner, dict):
                return sorted(inner.keys())
            if callable(inner):
                try:
                    result = inner()
                    if isinstance(result, dict):
                        return sorted(result.keys())
                except Exception:  # pragma: no cover
                    pass
    return []


def _register_tool(app: Any, tool: Any) -> None:
    """Bridge an :class:`~akande.tools.base.Tool` onto a FastMCP app.

    We register a thin closure that unpacks the FastMCP-supplied
    kwargs into the ``args`` dict our ``Tool`` ABC expects.  The
    docstring is taken from the tool's description so MCP clients
    see the same one-line summary we use elsewhere.
    """

    name = tool.name
    description = tool.description

    def _runner(
        **kwargs: Any,
    ) -> str:  # pragma: no cover - mcp tool callback
        args = {k: v for k, v in kwargs.items() if v is not None}
        try:
            result = tool.run(args)
        except ToolError as exc:
            return f"error: {exc}"
        if result.metadata:
            return f"{result.content}\n\n[meta: {json.dumps(result.metadata)}]"
        return result.content

    _runner.__name__ = name
    _runner.__doc__ = description
    # FastMCP derives the published ``inputSchema`` from the
    # signature; a bare ``**kwargs`` would publish one required
    # ``kwargs`` argument instead of the tool's own fields.
    vars(_runner)["__signature__"] = _schema_signature(
        tool.input_schema
    )
    app.add_tool(_runner, name=name, description=description)


_JSON_TYPES: dict[str, type] = {
    "string": str,
    "integer": int,
    "number": float,
    "boolean": bool,
}


def _schema_signature(schema: dict[str, Any]) -> inspect.Signature:
    """Build a keyword-only signature from a tool's JSON input schema.

    Each property becomes a parameter whose pydantic ``Field`` keeps
    the property's description and ``minimum``/``maximum`` bounds;
    properties outside ``required`` default to ``None``.
    """
    required = set(schema.get("required", ()))
    params = []
    for prop_name, prop in schema.get("properties", {}).items():
        py_type = _JSON_TYPES[prop.get("type", "string")]
        field = Field(
            default=... if prop_name in required else None,
            description=prop.get("description"),
            ge=prop.get("minimum"),
            le=prop.get("maximum"),
        )
        params.append(
            inspect.Parameter(
                prop_name,
                inspect.Parameter.KEYWORD_ONLY,
                default=field,
                annotation=py_type
                if prop_name in required
                else py_type | None,
            )
        )
    return inspect.Signature(params, return_annotation=str)


def serve(
    stdio: bool = True,
) -> None:  # pragma: no cover - spawns real mcp server
    """Run the server on stdio (default) or via FastMCP's HTTP transport."""
    app = build_server()
    if stdio:
        import anyio  # type: ignore[import-not-found]

        anyio.run(app.run_stdio_async)
    else:  # pragma: no cover - exercised by integration tests only
        import anyio

        anyio.run(app.run_streamable_http_async)
