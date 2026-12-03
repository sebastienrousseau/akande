# SPDX-FileCopyrightText: 2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT

"""Unit tests for the GitHub Copilot CLI provider adapter."""

from __future__ import annotations

import asyncio
import subprocess
from unittest.mock import MagicMock, patch

import pytest

from akande.providers.copilot_cli_provider import CopilotCliProvider


def test_copilot_cli_invokes_chat_with_system_prompt() -> None:
    completed = MagicMock(stdout="briefing ready\n", returncode=0)
    with patch(
        "akande.providers.copilot_cli_provider.shutil.which",
        return_value="/usr/local/bin/copilot",
    ):
        provider = CopilotCliProvider()

    assert provider.provider_name == "copilot_cli"

    with patch(
        "akande.providers.copilot_cli_provider.subprocess.run",
        return_value=completed,
    ) as mock_run:
        out = provider.generate_response_sync(
            "summarize today",
            "executive tone",
            "",
        )

    argv = mock_run.call_args.args[0]
    sent_input = mock_run.call_args.kwargs["input"]
    assert argv == ["/usr/local/bin/copilot", "chat", "--no-color"]
    assert "<system>\nexecutive tone\n</system>" in sent_input
    assert out.choices[0].message.content == "briefing ready"


def test_copilot_cli_async_and_timeout() -> None:
    completed = MagicMock(stdout="ok\n", returncode=0)
    with patch(
        "akande.providers.copilot_cli_provider.shutil.which",
        return_value="/usr/local/bin/copilot",
    ):
        provider = CopilotCliProvider()

    with patch(
        "akande.providers.copilot_cli_provider.subprocess.run",
        return_value=completed,
    ):
        resp = asyncio.run(
            provider.generate_response("ping", "", "auto")
        )
    assert resp.choices[0].message.content == "ok"

    with (
        patch(
            "akande.providers.copilot_cli_provider.subprocess.run",
            side_effect=subprocess.TimeoutExpired(
                cmd=["copilot"], timeout=5
            ),
        ),
        pytest.raises(RuntimeError, match="timed out"),
    ):
        provider.generate_response_sync("ping", "", "auto")
