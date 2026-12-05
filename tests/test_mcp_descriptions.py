# Copyright (C) 2026 Sebastien Rousseau.
#
# Licensed under the Apache License, Version 2.0 (the "License").
"""Contract tests for the descriptions the MCP server publishes.

An MCP client learns from ``tools/list`` alone what each tool
returns and which sibling to call instead, so every description
must name each field of its result and at least one sibling tool,
and every argument must carry a description.  The fields of the
JSON and ``[meta: ...]`` results are read from the handlers' real
output, so a field added to a handler fails here until the
description names it.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from akande.mcp import server as srv
from akande.tools import FetchURLTool, WebSearchTool

# Result vocabulary of the tools that return one line of text.
TEXT_RESULT_FIELDS: dict[str, set[str]] = {
    "briefing": {"plain text", "empty string"},
    "verify_audit": {"OK", "FAIL"},
    "verify_watermark": {"PRESENT", "ABSENT", "confidence", "FAIL"},
}


def _published_tools() -> dict[str, dict[str, Any]]:
    pytest.importorskip("mcp")
    tools = asyncio.run(srv.build_server().list_tools())
    return {t.name: t.model_dump(by_alias=True) for t in tools}


def _conversation_list_fields(directory) -> set[str]:
    from akande.conversation import ConversationStore

    with pytest.MonkeyPatch.context() as mp:
        mp.chdir(directory)
        store = ConversationStore()
        store.create(title="t")
        store.db.conn.close()
        rows = json.loads(srv.conversation_list())
    return set(rows[0])


def _web_search_fields() -> set[str]:
    tool = WebSearchTool()
    hit = {"title": "T", "url": "https://example.com", "snippet": "S"}
    with patch.object(tool, "_search", return_value=("brave", [hit])):
        result = tool.run({"query": "q"})
    return set(hit) | set(result.metadata)


def _fetch_url_fields() -> set[str]:
    resp = MagicMock()
    resp.__enter__.return_value = resp
    resp.headers.get_content_type.return_value = "text/plain"
    resp.read.return_value = b"hello"
    with (
        patch("akande.tools.fetch_url._validate_safe_host"),
        patch("urllib.request.urlopen", return_value=resp),
    ):
        result = FetchURLTool().run({"url": "https://example.com"})
    return set(result.metadata)


@pytest.fixture(scope="module")
def returned_fields(tmp_path_factory) -> dict[str, set[str]]:
    return {
        **TEXT_RESULT_FIELDS,
        "conversation_list": _conversation_list_fields(
            tmp_path_factory.mktemp("conversations")
        ),
        "web_search": _web_search_fields(),
        "fetch_url": _fetch_url_fields(),
    }


def _names(text: str, word: str) -> bool:
    return (
        re.search(rf"(?<![\w.]){re.escape(word)}(?!\w)", text)
        is not None
    )


def test_every_tool_has_a_result_contract(returned_fields):
    assert set(_published_tools()) == set(returned_fields)


def test_descriptions_name_every_returned_field(returned_fields):
    tools = _published_tools()
    missing = {
        name: sorted(
            f
            for f in fields
            if not _names(tools[name]["description"], f)
        )
        for name, fields in returned_fields.items()
    }
    assert {k: v for k, v in missing.items() if v} == {}


def test_descriptions_name_a_sibling_tool():
    tools = _published_tools()
    lonely = [
        name
        for name, tool in tools.items()
        if not any(
            _names(tool["description"], other)
            for other in tools
            if other != name
        )
    ]
    assert lonely == []


def test_every_argument_is_described():
    undescribed = [
        f"{name}.{arg}"
        for name, tool in _published_tools().items()
        for arg, prop in tool["inputSchema"]["properties"].items()
        if len(prop.get("description", "").split()) < 8
    ]
    assert undescribed == []
