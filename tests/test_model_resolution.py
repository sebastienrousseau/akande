# Copyright (C) 2026 Sebastien Rousseau.
#
# Licensed under the Apache License, Version 2.0 (the "License").
"""Callers pass a model only when one is configured.

With no model configured, each provider must fall back to its own
default rather than receive an OpenAI model id.
"""

from unittest.mock import MagicMock, patch

import pytest

from akande import config
from akande.providers.registry import _registry


@pytest.fixture
def anthropic_unset(monkeypatch):
    """Select Anthropic with no model configured; capture calls."""
    monkeypatch.setattr(config, "LLM_PROVIDER", "anthropic")
    monkeypatch.setattr(config, "OPENAI_DEFAULT_MODEL", None)
    monkeypatch.setattr(config, "AKANDE_MODEL", None, raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("AKANDE_MODE", "online")
    block = MagicMock()
    block.text = "ok"
    _registry._instances.clear()
    with patch("anthropic.Anthropic") as cls:
        create = cls.return_value.messages.create
        create.return_value = MagicMock(content=[block])
        yield create
    _registry._instances.clear()


def _sent_model(create):
    return create.call_args.kwargs["model"]


def _anthropic_default():
    from akande.providers.anthropic_provider import (
        AnthropicProvider,
    )

    return AnthropicProvider()._default_model


def test_pipeline_briefing_uses_provider_default(anthropic_unset):
    from akande.pipeline import _default_briefing_fn

    assert _default_briefing_fn("what is QE?") == "ok"
    assert _sent_model(anthropic_unset) == _anthropic_default()


def test_briefing_skill_uses_provider_default(anthropic_unset):
    from akande.skills.base import Intent, SkillContext
    from akande.skills.briefing import BriefingSkill

    skill = BriefingSkill()
    intent = Intent(name="briefing", args={"text": "hi"}, raw_text="hi")
    result = skill.handle(intent, MagicMock(spec=SkillContext))
    default = _anthropic_default()
    assert _sent_model(anthropic_unset) == default
    assert result.metadata["model"] == default


def test_configured_model_prefers_akande_model(monkeypatch):
    monkeypatch.setattr(config, "AKANDE_MODEL", "claude-sonnet-5-5")
    monkeypatch.setattr(config, "OPENAI_DEFAULT_MODEL", "gpt-4o")
    assert config.configured_model() == "claude-sonnet-5-5"


def test_configured_model_falls_back_to_openai_var(monkeypatch):
    monkeypatch.setattr(config, "AKANDE_MODEL", None)
    monkeypatch.setattr(config, "OPENAI_DEFAULT_MODEL", "gpt-4o")
    assert config.configured_model() == "gpt-4o"


def test_configured_model_none_when_unset(monkeypatch):
    monkeypatch.setattr(config, "AKANDE_MODEL", "")
    monkeypatch.setattr(config, "OPENAI_DEFAULT_MODEL", "")
    assert config.configured_model() is None


def test_akande_model_read_from_environment(monkeypatch):
    import importlib

    monkeypatch.setenv("AKANDE_MODEL", "llama3.1")
    try:
        importlib.reload(config)
        assert config.AKANDE_MODEL == "llama3.1"
    finally:
        monkeypatch.delenv("AKANDE_MODEL")
        importlib.reload(config)


def test_configured_model_reaches_provider(
    anthropic_unset, monkeypatch
):
    from akande.pipeline import _default_briefing_fn

    monkeypatch.setattr(config, "AKANDE_MODEL", "claude-opus-5-5")
    _default_briefing_fn("what is QE?")
    assert _sent_model(anthropic_unset) == "claude-opus-5-5"


class _Provider:
    _default_model = "provider-default"


def test_effective_model_uses_provider_default(monkeypatch):
    monkeypatch.setattr(config, "AKANDE_MODEL", None)
    monkeypatch.setattr(config, "OPENAI_DEFAULT_MODEL", None)
    assert config.effective_model(_Provider()) == "provider-default"
    assert config.effective_model(object()) == ""
    assert config.effective_model(MagicMock()) == ""


def test_effective_model_prefers_configured(monkeypatch):
    monkeypatch.setattr(config, "AKANDE_MODEL", "chosen")
    assert config.effective_model(_Provider()) == "chosen"


def test_banner_reports_provider_default(monkeypatch):
    from akande.akande import Akande

    monkeypatch.setattr(config, "AKANDE_MODEL", None)
    monkeypatch.setattr(config, "OPENAI_DEFAULT_MODEL", None)
    akande = Akande.__new__(Akande)
    akande.openai_service = _Provider()
    assert akande.model_label() == "provider-default"
    akande.openai_service = object()
    assert akande.model_label() == "default"


def test_openai_default_matches_previous_caller_fallback():
    """OpenAI users kept getting gpt-4o-mini from the callers."""
    from akande.providers.openai_provider import OpenAIProvider

    with (
        patch.object(config, "OPENAI_DEFAULT_MODEL", None),
        patch.object(config, "OPENAI_API_KEY", "sk-test"),
    ):
        assert OpenAIProvider()._default_model == "gpt-4o-mini"


def test_anthropic_default_is_current():
    from akande.providers.anthropic_provider import (
        AnthropicProvider,
    )

    with (
        patch.dict("os.environ", {"ANTHROPIC_API_KEY": "k"}),
        patch("anthropic.Anthropic"),
    ):
        assert AnthropicProvider()._default_model == "claude-haiku-5-5"
