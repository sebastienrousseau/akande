"""Tests for akande.providers package.

Tests all 14 provider adapters, the registry, the ABC, the
response normalisation layer, and the OpenAI-compatible base.
"""

import asyncio
from unittest.mock import MagicMock, patch

import pytest

from akande.providers.base import LLMProvider
from akande.providers.registry import (
    DEFAULT_PROVIDER,
    ProviderRegistry,
    _registry,
    get_provider,
)
from akande.providers.response import (
    ProviderChoice,
    ProviderMessage,
    ProviderResponse,
)


@pytest.fixture(autouse=True)
def _clear_registry_cache():
    """Clear cached provider instances between tests."""
    _registry._instances.clear()
    yield
    _registry._instances.clear()


# ────────────────────────────────────────────────────────────
# Response normalisation
# ────────────────────────────────────────────────────────────


class TestProviderResponse:
    """Test the ProviderResponse normalisation wrapper."""

    def test_content_accessible(self):
        r = ProviderResponse("hello world")
        assert r.choices[0].message.content == "hello world"

    def test_empty_content(self):
        r = ProviderResponse("")
        assert r.choices[0].message.content == ""

    def test_message_class(self):
        m = ProviderMessage("text")
        assert m.content == "text"

    def test_choice_class(self):
        c = ProviderChoice(ProviderMessage("x"))
        assert c.message.content == "x"


# ────────────────────────────────────────────────────────────
# LLMProvider ABC
# ────────────────────────────────────────────────────────────


class TestLLMProviderABC:
    """Test that LLMProvider cannot be instantiated directly."""

    def test_cannot_instantiate(self):
        with pytest.raises(TypeError):
            LLMProvider()

    def test_concrete_subclass_works(self):
        class Dummy(LLMProvider):
            @property
            def provider_name(self):
                return "dummy"

            async def generate_response(
                self,
                user_prompt,
                system_prompt,
                model,
                params=None,
            ):
                return "ok"

            def generate_response_sync(
                self,
                user_prompt,
                system_prompt,
                model,
                params=None,
            ):
                return "ok"

        d = Dummy()
        assert d.provider_name == "dummy"
        assert d.generate_response_sync("a", "b", "c") == "ok"


# ────────────────────────────────────────────────────────────
# ProviderRegistry
# ────────────────────────────────────────────────────────────


class TestProviderRegistry:
    def test_register_and_create(self):
        reg = ProviderRegistry()

        class FakeProvider(LLMProvider):
            @property
            def provider_name(self):
                return "fake"

            async def generate_response(self, up, sp, m, params=None):
                return None

            def generate_response_sync(self, up, sp, m, params=None):
                return None

        reg.register("fake", FakeProvider)
        provider = reg.create("fake")
        assert isinstance(provider, FakeProvider)

    def test_create_unknown_raises(self):
        reg = ProviderRegistry()
        with pytest.raises(ValueError, match="Unknown LLM provider"):
            reg.create("nonexistent")

    def test_available_lists_registered(self):
        reg = ProviderRegistry()

        class FP(LLMProvider):
            @property
            def provider_name(self):
                return "fp"

            async def generate_response(self, up, sp, m, params=None):
                return None

            def generate_response_sync(self, up, sp, m, params=None):
                return None

        reg.register("alpha", FP)
        reg.register("beta", FP)
        assert "alpha" in reg.available
        assert "beta" in reg.available

    def test_create_caches_instance(self):
        reg = ProviderRegistry()

        class FP(LLMProvider):
            @property
            def provider_name(self):
                return "fp"

            async def generate_response(self, up, sp, m, params=None):
                return None

            def generate_response_sync(self, up, sp, m, params=None):
                return None

        reg.register("cached", FP)
        p1 = reg.create("cached")
        p2 = reg.create("cached")
        assert p1 is p2

    def test_lazy_registration(self):
        reg = ProviderRegistry()
        reg.register_lazy(
            "openai",
            ".openai_provider",
            "OpenAIProvider",
        )
        assert "openai" in reg.available

    def test_global_registry_has_14_providers(self):
        assert len(_registry.available) == 14

    def test_global_registry_provider_names(self):
        expected = {
            "openai",
            "anthropic",
            "google",
            "ollama",
            "azure_openai",
            "mistral",
            "cohere",
            "huggingface",
            "groq",
            "lmstudio",
            "claude_cli",
            "codex_cli",
            "copilot_cli",
            "antigravity_cli",
        }
        assert set(_registry.available) == expected


# ────────────────────────────────────────────────────────────
# get_provider
# ────────────────────────────────────────────────────────────


class TestGetProvider:
    @patch("openai.OpenAI")
    @patch(
        "akande.config.OPENAI_API_KEY",
        "sk-test-1234567890abcdef",
    )
    def test_get_provider_openai(self, mock_openai_cls):
        from akande.providers.openai_provider import (
            OpenAIProvider,
        )

        provider = get_provider("openai")
        assert isinstance(provider, OpenAIProvider)
        assert provider.provider_name == "openai"

    def test_get_provider_unknown_raises(self):
        with pytest.raises(ValueError, match="Unknown LLM provider"):
            get_provider("nonexistent_provider")

    @patch("openai.OpenAI")
    @patch(
        "akande.config.OPENAI_API_KEY",
        "sk-test-1234567890abcdef",
    )
    @patch("akande.config.LLM_PROVIDER", "openai")
    def test_get_provider_default_from_config(self, mock_openai_cls):
        from akande.providers.openai_provider import (
            OpenAIProvider,
        )

        provider = get_provider()
        assert isinstance(provider, OpenAIProvider)

    @patch("akande.config.LLM_PROVIDER", "")
    @patch("openai.OpenAI")
    @patch(
        "akande.config.OPENAI_API_KEY",
        "sk-test-1234567890abcdef",
    )
    def test_get_provider_empty_falls_back_to_default(
        self, mock_openai_cls
    ):
        provider = get_provider("")
        assert provider.provider_name == "openai"


class TestDefaultProviderConstant:
    def test_default_is_openai(self):
        assert DEFAULT_PROVIDER == "openai"


# ────────────────────────────────────────────────────────────
# OpenAI Provider
# ────────────────────────────────────────────────────────────


class TestOpenAIProvider:
    @patch("openai.OpenAI")
    @patch(
        "akande.config.OPENAI_API_KEY",
        "sk-test-1234567890abcdef",
    )
    def test_provider_name(self, mock_cls):
        from akande.providers.openai_provider import (
            OpenAIProvider,
        )

        assert OpenAIProvider().provider_name == "openai"

    @patch("openai.OpenAI")
    @patch(
        "akande.config.OPENAI_API_KEY",
        "sk-test-1234567890abcdef",
    )
    def test_generate_response_sync(self, mock_cls):
        from akande.providers.openai_provider import (
            OpenAIProvider,
        )

        mock_client = MagicMock()
        mock_cls.return_value = mock_client
        mock_client.chat.completions.create.return_value = MagicMock()
        p = OpenAIProvider()
        result = p.generate_response_sync("hello", "sys", "gpt-4")
        mock_client.chat.completions.create.assert_called_once()
        assert result is not None

    @patch("openai.OpenAI")
    @patch(
        "akande.config.OPENAI_API_KEY",
        "sk-test-1234567890abcdef",
    )
    def test_generate_response_async(self, mock_cls):
        from akande.providers.openai_provider import (
            OpenAIProvider,
        )

        mock_client = MagicMock()
        mock_cls.return_value = mock_client
        mock_client.chat.completions.create.return_value = MagicMock()
        p = OpenAIProvider()
        result = asyncio.run(
            p.generate_response("hello", "sys", "gpt-4")
        )
        assert result is not None

    @patch("openai.OpenAI")
    @patch(
        "akande.config.OPENAI_API_KEY",
        "sk-test-1234567890abcdef",
    )
    def test_passes_system_and_user_messages(self, mock_cls):
        from akande.providers.openai_provider import (
            OpenAIProvider,
        )

        mock_client = MagicMock()
        mock_cls.return_value = mock_client
        mock_client.chat.completions.create.return_value = MagicMock()
        p = OpenAIProvider()
        p.generate_response_sync("user", "system", "gpt-4")
        args = mock_client.chat.completions.create.call_args
        msgs = args.kwargs.get("messages", [])
        assert msgs[0] == {"role": "system", "content": "system"}
        assert msgs[1] == {"role": "user", "content": "user"}

    @patch("openai.OpenAI")
    @patch(
        "akande.config.OPENAI_API_KEY",
        "sk-test-1234567890abcdef",
    )
    def test_passes_extra_params(self, mock_cls):
        from akande.providers.openai_provider import (
            OpenAIProvider,
        )

        mock_client = MagicMock()
        mock_cls.return_value = mock_client
        mock_client.chat.completions.create.return_value = MagicMock()
        p = OpenAIProvider()
        p.generate_response_sync(
            "hi", "sys", "gpt-4", params={"temperature": 0.5}
        )
        args = mock_client.chat.completions.create.call_args
        assert args.kwargs.get("temperature") == 0.5

    @patch("openai.OpenAI")
    @patch(
        "akande.config.OPENAI_DEFAULT_MODEL",
        "gpt-4o",
    )
    @patch(
        "akande.config.OPENAI_API_KEY",
        "sk-test-1234567890abcdef",
    )
    def test_respects_default_model_env(self, mock_cls):
        from akande.providers.openai_provider import (
            OpenAIProvider,
        )

        p = OpenAIProvider()
        assert p._default_model == "gpt-4o"

    @patch("openai.OpenAI")
    @patch(
        "akande.config.OPENAI_API_KEY",
        "sk-test-1234567890abcdef",
    )
    def test_error_logging_on_failure(self, mock_cls):
        from akande.providers.openai_provider import (
            OpenAIProvider,
        )

        mock_client = MagicMock()
        mock_cls.return_value = mock_client
        mock_client.chat.completions.create.side_effect = RuntimeError(
            "api down"
        )
        p = OpenAIProvider()
        with pytest.raises(RuntimeError, match="api down"):
            p.generate_response_sync("hi", "sys", "gpt-4")


# ────────────────────────────────────────────────────────────
# OpenAI-Compatible Providers (Ollama, Groq, LM Studio)
# ────────────────────────────────────────────────────────────


class TestOllamaProvider:
    @patch("openai.OpenAI")
    def test_provider_name(self, mock_cls):
        from akande.providers.ollama_provider import (
            OllamaProvider,
        )

        p = OllamaProvider()
        assert p.provider_name == "ollama"

    @patch("openai.OpenAI")
    def test_default_base_url(self, mock_cls):
        from akande.providers.ollama_provider import (
            OllamaProvider,
        )

        p = OllamaProvider()
        assert p._base_url == "http://localhost:11434/v1"

    @patch.dict(
        "os.environ",
        {"OLLAMA_HOST": "http://remote:11434"},
    )
    @patch("openai.OpenAI")
    def test_custom_host(self, mock_cls):
        from akande.providers.ollama_provider import (
            OllamaProvider,
        )

        p = OllamaProvider()
        assert p._base_url == "http://remote:11434/v1"

    @patch("openai.OpenAI")
    def test_sync_call(self, mock_cls):
        from akande.providers.ollama_provider import (
            OllamaProvider,
        )

        mock_client = MagicMock()
        mock_cls.return_value = mock_client
        mock_client.chat.completions.create.return_value = MagicMock()
        p = OllamaProvider()
        result = p.generate_response_sync("hi", "sys", "llama3")
        assert result is not None


class TestGroqProvider:
    @patch("openai.OpenAI")
    @patch.dict("os.environ", {"GROQ_API_KEY": "gsk_testkey123"})
    def test_provider_name(self, mock_cls):
        from akande.providers.groq_provider import (
            GroqProvider,
        )

        p = GroqProvider()
        assert p.provider_name == "groq"

    @patch("openai.OpenAI")
    @patch.dict("os.environ", {"GROQ_API_KEY": "gsk_testkey123"})
    def test_base_url(self, mock_cls):
        from akande.providers.groq_provider import (
            GroqProvider,
        )

        p = GroqProvider()
        assert p._base_url == "https://api.groq.com/openai/v1"

    @patch("openai.OpenAI")
    @patch.dict("os.environ", {"GROQ_API_KEY": "gsk_testkey123"})
    def test_sync_call(self, mock_cls):
        from akande.providers.groq_provider import (
            GroqProvider,
        )

        mock_client = MagicMock()
        mock_cls.return_value = mock_client
        mock_client.chat.completions.create.return_value = MagicMock()
        p = GroqProvider()
        result = p.generate_response_sync("hi", "sys", "llama3-8b-8192")
        assert result is not None

    def test_missing_api_key_raises(self):
        from akande.providers.groq_provider import (
            GroqProvider,
        )

        with patch.dict("os.environ", {}, clear=True):
            with patch.dict(
                "os.environ",
                {"GROQ_API_KEY": ""},
            ):
                with pytest.raises(ValueError, match="API key"):
                    GroqProvider()


class TestLMStudioProvider:
    @patch("openai.OpenAI")
    def test_provider_name(self, mock_cls):
        from akande.providers.lmstudio_provider import (
            LMStudioProvider,
        )

        p = LMStudioProvider()
        assert p.provider_name == "lmstudio"

    @patch("openai.OpenAI")
    def test_default_base_url(self, mock_cls):
        from akande.providers.lmstudio_provider import (
            LMStudioProvider,
        )

        p = LMStudioProvider()
        assert p._base_url == "http://localhost:1234/v1"

    @patch.dict(
        "os.environ",
        {"LMSTUDIO_HOST": "http://myhost:5555"},
    )
    @patch("openai.OpenAI")
    def test_custom_host(self, mock_cls):
        from akande.providers.lmstudio_provider import (
            LMStudioProvider,
        )

        p = LMStudioProvider()
        assert p._base_url == "http://myhost:5555/v1"


# ────────────────────────────────────────────────────────────
# Azure OpenAI Provider
# ────────────────────────────────────────────────────────────


class TestAzureOpenAIProvider:
    @patch("openai.AzureOpenAI")
    @patch.dict(
        "os.environ",
        {
            "AZURE_OPENAI_API_KEY": "test-key",
            "AZURE_OPENAI_ENDPOINT": "https://test.azure.com",
        },
    )
    def test_provider_name(self, mock_cls):
        from akande.providers.azure_openai_provider import (
            AzureOpenAIProvider,
        )

        p = AzureOpenAIProvider()
        assert p.provider_name == "azure_openai"

    @patch.dict(
        "os.environ",
        {
            "AZURE_OPENAI_API_KEY": "test-key",
            "AZURE_OPENAI_ENDPOINT": "https://test.openai.azure.com",
            "AZURE_OPENAI_API_VERSION": "2024-02-01",
        },
    )
    @patch("openai.AzureOpenAI")
    def test_reads_env_vars(self, mock_cls):
        from akande.providers.azure_openai_provider import (
            AzureOpenAIProvider,
        )

        p = AzureOpenAIProvider()
        assert p._api_key == "test-key"

    @patch("openai.AzureOpenAI")
    @patch.dict(
        "os.environ",
        {
            "AZURE_OPENAI_API_KEY": "test-key",
            "AZURE_OPENAI_ENDPOINT": "https://test.azure.com",
        },
    )
    def test_sync_call(self, mock_cls):
        from akande.providers.azure_openai_provider import (
            AzureOpenAIProvider,
        )

        mock_client = MagicMock()
        mock_cls.return_value = mock_client
        mock_client.chat.completions.create.return_value = MagicMock()
        p = AzureOpenAIProvider()
        result = p.generate_response_sync("hi", "sys", "gpt-35-turbo")
        assert result is not None

    @patch.dict(
        "os.environ",
        {"AZURE_OPENAI_ENDPOINT": "https://test.azure.com"},
        clear=False,
    )
    def test_missing_api_key_raises(self):
        import os

        from akande.providers.azure_openai_provider import (
            AzureOpenAIProvider,
        )

        os.environ.pop("AZURE_OPENAI_API_KEY", None)
        with pytest.raises(ValueError, match="AZURE_OPENAI_API_KEY"):
            AzureOpenAIProvider()

    @patch.dict(
        "os.environ",
        {"AZURE_OPENAI_API_KEY": "test-key"},
        clear=False,
    )
    def test_missing_endpoint_raises(self):
        import os

        from akande.providers.azure_openai_provider import (
            AzureOpenAIProvider,
        )

        os.environ.pop("AZURE_OPENAI_ENDPOINT", None)
        with pytest.raises(ValueError, match="AZURE_OPENAI_ENDPOINT"):
            AzureOpenAIProvider()


# ────────────────────────────────────────────────────────────
# Anthropic Provider
# ────────────────────────────────────────────────────────────


class TestAnthropicProvider:
    @patch("anthropic.Anthropic")
    @patch.dict(
        "os.environ",
        {"ANTHROPIC_API_KEY": "sk-ant-test123"},
    )
    def test_provider_name(self, mock_cls):
        from akande.providers.anthropic_provider import (
            AnthropicProvider,
        )

        p = AnthropicProvider()
        assert p.provider_name == "anthropic"

    @patch("anthropic.Anthropic")
    @patch.dict(
        "os.environ",
        {"ANTHROPIC_API_KEY": "sk-ant-test123"},
    )
    def test_sync_call_returns_provider_response(self, mock_cls):
        from akande.providers.anthropic_provider import (
            AnthropicProvider,
        )

        mock_client = MagicMock()
        mock_cls.return_value = mock_client

        mock_block = MagicMock()
        mock_block.text = "hello response"
        mock_response = MagicMock()
        mock_response.content = [mock_block]
        mock_client.messages.create.return_value = mock_response

        p = AnthropicProvider()
        result = p.generate_response_sync(
            "hi", "sys", "claude-3-haiku-20240307"
        )
        assert result.choices[0].message.content == ("hello response")

    @patch("anthropic.Anthropic")
    @patch.dict(
        "os.environ",
        {"ANTHROPIC_API_KEY": "sk-ant-test123"},
    )
    def test_async_call(self, mock_cls):
        from akande.providers.anthropic_provider import (
            AnthropicProvider,
        )

        mock_client = MagicMock()
        mock_cls.return_value = mock_client

        mock_block = MagicMock()
        mock_block.text = "async result"
        mock_response = MagicMock()
        mock_response.content = [mock_block]
        mock_client.messages.create.return_value = mock_response

        p = AnthropicProvider()
        result = asyncio.run(
            p.generate_response("hi", "sys", "claude-3-haiku-20240307")
        )
        assert result.choices[0].message.content == ("async result")

    @patch("anthropic.Anthropic")
    @patch.dict(
        "os.environ",
        {"ANTHROPIC_API_KEY": "sk-ant-test123"},
    )
    def test_passes_system_as_param(self, mock_cls):
        from akande.providers.anthropic_provider import (
            AnthropicProvider,
        )

        mock_client = MagicMock()
        mock_cls.return_value = mock_client

        mock_block = MagicMock()
        mock_block.text = ""
        mock_response = MagicMock()
        mock_response.content = [mock_block]
        mock_client.messages.create.return_value = mock_response

        p = AnthropicProvider()
        p.generate_response_sync(
            "user msg",
            "system msg",
            "claude-3-haiku-20240307",
        )
        args = mock_client.messages.create.call_args
        assert args.kwargs.get("system") == "system msg"

    def test_missing_api_key_raises(self):
        from akande.providers.anthropic_provider import (
            AnthropicProvider,
        )

        with patch.dict("os.environ", {"ANTHROPIC_API_KEY": ""}):
            with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
                AnthropicProvider()

    @patch("anthropic.Anthropic")
    @patch.dict(
        "os.environ",
        {"ANTHROPIC_API_KEY": "sk-ant-test123"},
    )
    def test_error_logging_on_failure(self, mock_cls):
        from akande.providers.anthropic_provider import (
            AnthropicProvider,
        )

        mock_client = MagicMock()
        mock_cls.return_value = mock_client
        mock_client.messages.create.side_effect = RuntimeError(
            "api down"
        )
        p = AnthropicProvider()
        with pytest.raises(RuntimeError, match="api down"):
            p.generate_response_sync(
                "hi", "sys", "claude-3-haiku-20240307"
            )


# ────────────────────────────────────────────────────────────
# Google Gemini Provider
# ────────────────────────────────────────────────────────────


class TestGoogleProvider:
    @patch("google.genai.Client")
    @patch.dict(
        "os.environ",
        {"GOOGLE_API_KEY": "test-google-key"},
    )
    def test_provider_name(self, mock_client_cls):
        from akande.providers.google_provider import (
            GoogleProvider,
        )

        p = GoogleProvider()
        assert p.provider_name == "google"
        mock_client_cls.assert_called_once_with(
            api_key="test-google-key"
        )

    @patch("google.genai.Client")
    @patch.dict(
        "os.environ",
        {"GOOGLE_API_KEY": "test-google-key"},
    )
    def test_sync_call(self, mock_client_cls):
        from akande.providers.google_provider import (
            GoogleProvider,
        )

        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client
        mock_response = MagicMock()
        mock_response.text = "gemini says hi"
        mock_client.models.generate_content.return_value = mock_response

        p = GoogleProvider()
        result = p.generate_response_sync(
            "hi", "sys", "gemini-2.5-flash"
        )
        assert result.choices[0].message.content == ("gemini says hi")
        call_kwargs = (
            mock_client.models.generate_content.call_args.kwargs
        )
        assert call_kwargs["model"] == "gemini-2.5-flash"
        assert call_kwargs["contents"] == "hi"
        assert call_kwargs["config"].system_instruction == "sys"

    def test_missing_api_key_raises(self):
        from akande.providers.google_provider import (
            GoogleProvider,
        )

        with patch("google.genai.Client"):
            with patch.dict("os.environ", {"GOOGLE_API_KEY": ""}):
                with pytest.raises(ValueError, match="GOOGLE_API_KEY"):
                    GoogleProvider()


# ────────────────────────────────────────────────────────────
# Mistral Provider
# ────────────────────────────────────────────────────────────

try:
    import mistralai

    if not hasattr(mistralai, "Mistral"):
        from mistralai.client import (
            Mistral as _Mistral,  # type: ignore[no-redef]
        )

        mistralai.Mistral = _Mistral  # type: ignore[attr-defined]
except ImportError:
    pass


class TestMistralProvider:
    @patch("mistralai.Mistral")
    @patch.dict(
        "os.environ",
        {"MISTRAL_API_KEY": "test-mistral-key"},
    )
    def test_provider_name(self, mock_cls):
        from akande.providers.mistral_provider import (
            MistralProvider,
        )

        p = MistralProvider()
        assert p.provider_name == "mistral"

    @patch("mistralai.Mistral")
    @patch.dict(
        "os.environ",
        {"MISTRAL_API_KEY": "test-mistral-key"},
    )
    def test_sync_call(self, mock_cls):
        from akande.providers.mistral_provider import (
            MistralProvider,
        )

        mock_client = MagicMock()
        mock_cls.return_value = mock_client

        mock_choice = MagicMock()
        mock_choice.message.content = "mistral response"
        mock_response = MagicMock()
        mock_response.choices = [mock_choice]
        mock_client.chat.complete.return_value = mock_response

        p = MistralProvider()
        result = p.generate_response_sync(
            "hi", "sys", "mistral-small-latest"
        )
        assert result.choices[0].message.content == ("mistral response")

    def test_missing_api_key_raises(self):
        from akande.providers.mistral_provider import (
            MistralProvider,
        )

        with patch.dict("os.environ", {"MISTRAL_API_KEY": ""}):
            with pytest.raises(ValueError, match="MISTRAL_API_KEY"):
                MistralProvider()


# ────────────────────────────────────────────────────────────
# Cohere Provider
# ────────────────────────────────────────────────────────────


class TestCohereProvider:
    @patch("cohere.ClientV2")
    @patch.dict(
        "os.environ",
        {"COHERE_API_KEY": "test-cohere-key"},
    )
    def test_provider_name(self, mock_cls):
        from akande.providers.cohere_provider import (
            CohereProvider,
        )

        p = CohereProvider()
        assert p.provider_name == "cohere"

    @patch("cohere.ClientV2")
    @patch.dict(
        "os.environ",
        {"COHERE_API_KEY": "test-cohere-key"},
    )
    def test_sync_call(self, mock_cls):
        from akande.providers.cohere_provider import (
            CohereProvider,
        )

        mock_client = MagicMock()
        mock_cls.return_value = mock_client

        mock_text_block = MagicMock()
        mock_text_block.text = "cohere response"
        mock_msg = MagicMock()
        mock_msg.content = [mock_text_block]
        mock_response = MagicMock()
        mock_response.message = mock_msg
        mock_client.chat.return_value = mock_response

        p = CohereProvider()
        result = p.generate_response_sync("hi", "sys", "command-r")
        assert result.choices[0].message.content == ("cohere response")

    def test_missing_api_key_raises(self):
        from akande.providers.cohere_provider import (
            CohereProvider,
        )

        with patch.dict("os.environ", {"COHERE_API_KEY": ""}):
            with pytest.raises(ValueError, match="COHERE_API_KEY"):
                CohereProvider()


# ────────────────────────────────────────────────────────────
# Hugging Face Provider
# ────────────────────────────────────────────────────────────


class TestHuggingFaceProvider:
    @patch("huggingface_hub.InferenceClient")
    @patch.dict(
        "os.environ",
        {"HUGGINGFACE_API_KEY": "hf_testtoken123"},
    )
    def test_provider_name(self, mock_cls):
        from akande.providers.huggingface_provider import (
            HuggingFaceProvider,
        )

        p = HuggingFaceProvider()
        assert p.provider_name == "huggingface"

    @patch("huggingface_hub.InferenceClient")
    @patch.dict(
        "os.environ",
        {"HUGGINGFACE_API_KEY": "hf_testtoken123"},
    )
    def test_sync_call(self, mock_cls):
        from akande.providers.huggingface_provider import (
            HuggingFaceProvider,
        )

        mock_client = MagicMock()
        mock_cls.return_value = mock_client

        mock_choice = MagicMock()
        mock_choice.message.content = "hf response"
        mock_response = MagicMock()
        mock_response.choices = [mock_choice]
        mock_client.chat_completion.return_value = mock_response

        p = HuggingFaceProvider()
        result = p.generate_response_sync(
            "hi",
            "sys",
            "mistralai/Mistral-7B-Instruct-v0.2",
        )
        assert result.choices[0].message.content == ("hf response")

    def test_missing_api_key_raises(self):
        from akande.providers.huggingface_provider import (
            HuggingFaceProvider,
        )

        with patch.dict("os.environ", {"HUGGINGFACE_API_KEY": ""}):
            with pytest.raises(ValueError, match="HUGGINGFACE_API_KEY"):
                HuggingFaceProvider()


# ────────────────────────────────────────────────────────────
# Adapter Compliance: all providers share the LLMProvider ABC
# ────────────────────────────────────────────────────────────


class TestAdapterCompliance:
    """Verify every registered provider is a LLMProvider."""

    def test_all_registered_are_llm_providers(self):
        for name in _registry.available:
            cls = _registry._resolve_class(name)
            assert issubclass(cls, LLMProvider), (
                f"{name} ({cls}) is not a LLMProvider subclass"
            )

    def test_all_have_provider_name_property(self):
        for name in _registry.available:
            cls = _registry._resolve_class(name)
            assert hasattr(cls, "provider_name")

    def test_all_have_generate_response(self):
        for name in _registry.available:
            cls = _registry._resolve_class(name)
            assert hasattr(cls, "generate_response")

    def test_all_have_generate_response_sync(self):
        for name in _registry.available:
            cls = _registry._resolve_class(name)
            assert hasattr(cls, "generate_response_sync")


# ────────────────────────────────────────────────────────────
# Import error handling for native SDK providers
# ────────────────────────────────────────────────────────────


class TestImportErrors:
    """Verify clear ImportError for missing optional SDKs."""

    def test_anthropic_import_error(self):
        import sys

        saved = sys.modules.get("anthropic")
        sys.modules["anthropic"] = None
        try:
            from akande.providers.anthropic_provider import (
                AnthropicProvider,
            )

            with pytest.raises(ImportError, match="anthropic"):
                AnthropicProvider()
        finally:
            if saved is not None:
                sys.modules["anthropic"] = saved
            else:
                sys.modules.pop("anthropic", None)

    def test_google_import_error(self):
        import sys

        saved = sys.modules.get("google.genai")
        saved_google = sys.modules.get("google")
        sys.modules["google.genai"] = None
        sys.modules["google"] = None
        try:
            from akande.providers.google_provider import (
                GoogleProvider,
            )

            with pytest.raises(ImportError, match="google-genai"):
                GoogleProvider()
        finally:
            if saved is not None:
                sys.modules["google.genai"] = saved
            else:
                sys.modules.pop("google.genai", None)
            if saved_google is not None:
                sys.modules["google"] = saved_google
            else:
                sys.modules.pop("google", None)

    def test_mistral_import_error(self):
        import sys

        saved = sys.modules.get("mistralai")
        sys.modules["mistralai"] = None
        try:
            from akande.providers.mistral_provider import (
                MistralProvider,
            )

            with pytest.raises(ImportError, match="mistralai"):
                MistralProvider()
        finally:
            if saved is not None:
                sys.modules["mistralai"] = saved
            else:
                sys.modules.pop("mistralai", None)

    def test_cohere_import_error(self):
        import sys

        saved = sys.modules.get("cohere")
        sys.modules["cohere"] = None
        try:
            from akande.providers.cohere_provider import (
                CohereProvider,
            )

            with pytest.raises(ImportError, match="cohere"):
                CohereProvider()
        finally:
            if saved is not None:
                sys.modules["cohere"] = saved
            else:
                sys.modules.pop("cohere", None)

    def test_huggingface_import_error(self):
        import sys

        saved = sys.modules.get("huggingface_hub")
        sys.modules["huggingface_hub"] = None
        try:
            from akande.providers.huggingface_provider import (
                HuggingFaceProvider,
            )

            with pytest.raises(ImportError, match="huggingface_hub"):
                HuggingFaceProvider()
        finally:
            if saved is not None:
                sys.modules["huggingface_hub"] = saved
            else:
                sys.modules.pop("huggingface_hub", None)


# ────────────────────────────────────────────────────────────
# Claude CLI provider — wraps the local `claude` binary
# ────────────────────────────────────────────────────────────


class TestClaudeCliProvider:
    """The `claude_cli` provider piggybacks on Claude Code's local
    session; we never need to network out in tests."""

    def test_missing_cli_raises_importerror(self):
        from akande.providers.claude_cli_provider import (
            ClaudeCliProvider,
        )

        with patch(
            "akande.providers.claude_cli_provider.shutil.which",
            return_value=None,
        ):
            with pytest.raises(ImportError, match="claude"):
                ClaudeCliProvider()

    def test_provider_name(self):
        from akande.providers.claude_cli_provider import (
            ClaudeCliProvider,
        )

        with patch(
            "akande.providers.claude_cli_provider.shutil.which",
            return_value="/usr/local/bin/claude",
        ):
            p = ClaudeCliProvider()
        assert p.provider_name == "claude_cli"
        assert p._default_model == "sonnet"

    def test_generate_response_sync_returns_envelope(self):
        from akande.providers.claude_cli_provider import (
            ClaudeCliProvider,
        )

        completed = MagicMock()
        completed.stdout = "  the answer is 42  \n"
        completed.returncode = 0

        with patch(
            "akande.providers.claude_cli_provider.shutil.which",
            return_value="/usr/local/bin/claude",
        ):
            p = ClaudeCliProvider()

        with patch(
            "akande.providers.claude_cli_provider.subprocess.run",
            return_value=completed,
        ) as mock_run:
            out = p.generate_response_sync(
                "what's the answer?",
                "you are concise",
                "sonnet",
            )

        # Whitespace stripped + envelope shape matches every other
        # provider's response.
        assert out.choices[0].message.content == "the answer is 42"
        # System prompt is forwarded via --append-system-prompt; the
        # model flag is passed through.
        argv = mock_run.call_args.args[0]
        assert argv[0] == "/usr/local/bin/claude"
        assert "-p" in argv
        assert "--append-system-prompt" in argv
        assert "you are concise" in argv
        assert "--model" in argv
        assert "sonnet" in argv

    def test_skips_model_flag_for_openai_shaped_default(self):
        # The launcher auto-sets OPENAI_DEFAULT_MODEL which may leak
        # an OpenAI-shaped name like `gpt-4o-mini` into the call;
        # the CLI does not understand those, so we drop the flag.
        from akande.providers.claude_cli_provider import (
            ClaudeCliProvider,
        )

        completed = MagicMock(stdout="hello", returncode=0)

        with patch(
            "akande.providers.claude_cli_provider.shutil.which",
            return_value="/usr/local/bin/claude",
        ):
            p = ClaudeCliProvider()

        with patch(
            "akande.providers.claude_cli_provider.subprocess.run",
            return_value=completed,
        ) as mock_run:
            p.generate_response_sync("hi", "system", "gpt-4o-mini")

        argv = mock_run.call_args.args[0]
        assert "--model" not in argv

    def test_timeout_raises_runtime_error(self):
        import subprocess as sp

        from akande.providers.claude_cli_provider import (
            ClaudeCliProvider,
        )

        with patch(
            "akande.providers.claude_cli_provider.shutil.which",
            return_value="/usr/local/bin/claude",
        ):
            p = ClaudeCliProvider()

        with patch(
            "akande.providers.claude_cli_provider.subprocess.run",
            side_effect=sp.TimeoutExpired(cmd=["claude"], timeout=30),
        ):
            with pytest.raises(RuntimeError, match="timed out"):
                p.generate_response_sync("hi", "s", "sonnet")

    def test_async_wrapper_runs_subprocess(self):
        from akande.providers.claude_cli_provider import (
            ClaudeCliProvider,
        )

        completed = MagicMock(stdout="async ok", returncode=0)

        with patch(
            "akande.providers.claude_cli_provider.shutil.which",
            return_value="/usr/local/bin/claude",
        ):
            p = ClaudeCliProvider()

        async def _go():
            with patch(
                "akande.providers.claude_cli_provider.subprocess.run",
                return_value=completed,
            ):
                return await p.generate_response("hi", "s", "sonnet")

        result = asyncio.run(_go())
        assert result.choices[0].message.content == "async ok"

    def test_registry_resolves_claude_cli(self):
        # The registry's lazy import map should know the new
        # provider — same shape as every other entry.
        from akande.providers.registry import _PROVIDER_MAP

        assert "claude_cli" in _PROVIDER_MAP
        assert _PROVIDER_MAP["claude_cli"] == (
            ".claude_cli_provider",
            "ClaudeCliProvider",
        )

    def test_registry_resolves_v0_0_7_cli_providers(self):
        """v0.0.7-dev.22: three new CLI-wrapping providers join
        the registry alongside claude_cli."""
        from akande.providers.registry import _PROVIDER_MAP

        for name, expected in (
            (
                "codex_cli",
                (".codex_cli_provider", "CodexCliProvider"),
            ),
            (
                "copilot_cli",
                (".copilot_cli_provider", "CopilotCliProvider"),
            ),
            (
                "antigravity_cli",
                (
                    ".antigravity_cli_provider",
                    "AntigravityCliProvider",
                ),
            ),
        ):
            assert name in _PROVIDER_MAP
            assert _PROVIDER_MAP[name] == expected

    def test_codex_cli_missing_binary_raises(self):
        from akande.providers.codex_cli_provider import (
            CodexCliProvider,
        )

        with patch(
            "akande.providers.codex_cli_provider.shutil.which",
            return_value=None,
        ):
            with pytest.raises(ImportError, match="codex"):
                CodexCliProvider()

    def test_copilot_cli_missing_binary_raises(self):
        from akande.providers.copilot_cli_provider import (
            CopilotCliProvider,
        )

        # Neither `copilot` nor `gh` is present.
        with patch(
            "akande.providers.copilot_cli_provider.shutil.which",
            return_value=None,
        ):
            with pytest.raises(ImportError, match="Copilot"):
                CopilotCliProvider()

    def test_antigravity_cli_missing_binary_raises(self):
        from akande.providers.antigravity_cli_provider import (
            AntigravityCliProvider,
        )

        with patch(
            "akande.providers.antigravity_cli_provider.shutil.which",
            return_value=None,
        ):
            with pytest.raises(ImportError, match="antigravity"):
                AntigravityCliProvider()

    def test_codex_cli_invokes_codex_exec(self):
        from akande.providers.codex_cli_provider import (
            CodexCliProvider,
        )

        completed = MagicMock(stdout="42\n", returncode=0)
        with patch(
            "akande.providers.codex_cli_provider.shutil.which",
            return_value="/usr/local/bin/codex",
        ):
            p = CodexCliProvider()

        with patch(
            "akande.providers.codex_cli_provider.subprocess.run",
            return_value=completed,
        ) as mock_run:
            out = p.generate_response_sync(
                "what is the answer?",
                "be concise",
                "gpt-5-codex",
            )

        argv = mock_run.call_args.args[0]
        assert argv[0] == "/usr/local/bin/codex"
        assert "exec" in argv
        assert "--model" in argv
        assert "gpt-5-codex" in argv
        assert out.choices[0].message.content == "42"

    def test_copilot_cli_prefers_standalone_binary(self):
        """When both `copilot` and `gh` are present the standalone
        binary wins so we don't pay the `gh` warm-up cost."""
        from akande.providers.copilot_cli_provider import (
            CopilotCliProvider,
        )

        def which(name):
            if name == "copilot":
                return "/usr/local/bin/copilot"
            if name == "gh":
                return "/usr/local/bin/gh"
            return None

        with patch(
            "akande.providers.copilot_cli_provider.shutil.which",
            side_effect=which,
        ):
            p = CopilotCliProvider()

        assert p._cli_path == "/usr/local/bin/copilot"
        assert p._cli_argv == ["/usr/local/bin/copilot"]

    def test_copilot_cli_falls_back_to_gh_extension(self):
        from akande.providers.copilot_cli_provider import (
            CopilotCliProvider,
        )

        def which(name):
            if name == "copilot":
                return None
            if name == "gh":
                return "/usr/local/bin/gh"
            return None

        with patch(
            "akande.providers.copilot_cli_provider.shutil.which",
            side_effect=which,
        ):
            p = CopilotCliProvider()

        assert p._cli_path == "/usr/local/bin/gh"
        assert p._cli_argv == ["/usr/local/bin/gh", "copilot"]

    def test_antigravity_cli_invokes_prompt_print(self):
        from akande.providers.antigravity_cli_provider import (
            AntigravityCliProvider,
        )

        completed = MagicMock(stdout="hello\n", returncode=0)
        with patch(
            "akande.providers.antigravity_cli_provider.shutil.which",
            return_value="/usr/local/bin/antigravity",
        ):
            p = AntigravityCliProvider()

        with patch(
            "akande.providers.antigravity_cli_provider.subprocess.run",
            return_value=completed,
        ) as mock_run:
            out = p.generate_response_sync(
                "hi", "be concise", "gemini-2.5-pro"
            )

        argv = mock_run.call_args.args[0]
        assert argv[0] == "/usr/local/bin/antigravity"
        assert "prompt" in argv
        assert "--print" in argv
        assert "--model" in argv
        assert "gemini-2.5-pro" in argv
        assert out.choices[0].message.content == "hello"

    # ── v0.0.7-dev.11: real streaming via --output-format stream-json

    @staticmethod
    def _fake_proc(stdout_lines: list[bytes]):
        """Build a fake `asyncio.subprocess.Process` whose stdout
        yields the supplied lines, then EOF."""

        class FakeStdin:
            def __init__(self) -> None:
                self.closed = False

            def write(self, data: bytes) -> None:
                pass

            async def drain(self) -> None:
                pass

            def close(self) -> None:
                self.closed = True

        class FakeStdout:
            def __init__(self, lines: list[bytes]) -> None:
                self._lines = list(lines) + [b""]

            async def readline(self) -> bytes:
                return self._lines.pop(0)

        class FakeProc:
            def __init__(self, lines: list[bytes]) -> None:
                self.stdin = FakeStdin()
                self.stdout = FakeStdout(lines)
                self.returncode: int | None = None

            async def wait(self) -> int:
                self.returncode = 0
                return 0

            def kill(self) -> None:  # pragma: no cover - safety only
                pass

        return FakeProc(stdout_lines)

    def test_generate_stream_parses_content_block_deltas(self):
        import json as _json

        from akande.providers.claude_cli_provider import (
            ClaudeCliProvider,
        )

        with patch(
            "akande.providers.claude_cli_provider.shutil.which",
            return_value="/usr/local/bin/claude",
        ):
            p = ClaudeCliProvider()

        lines = [
            (
                _json.dumps(
                    {"type": "system", "subtype": "init"}
                ).encode()
                + b"\n"
            ),
            (
                _json.dumps(
                    {
                        "type": "stream_event",
                        "event": {
                            "type": "content_block_delta",
                            "delta": {
                                "type": "text_delta",
                                "text": "Hello",
                            },
                        },
                    }
                ).encode()
                + b"\n"
            ),
            (
                _json.dumps(
                    {
                        "type": "stream_event",
                        "event": {
                            "type": "content_block_delta",
                            "delta": {
                                "type": "text_delta",
                                "text": " world",
                            },
                        },
                    }
                ).encode()
                + b"\n"
            ),
            (
                _json.dumps(
                    {
                        "type": "stream_event",
                        "event": {"type": "message_stop"},
                    }
                ).encode()
                + b"\n"
            ),
            (
                _json.dumps(
                    {"type": "result", "subtype": "success"}
                ).encode()
                + b"\n"
            ),
        ]
        proc = self._fake_proc(lines)

        async def _spawn(*_a, **_kw):
            return proc

        async def go():
            collected = []
            with patch(
                "akande.providers.claude_cli_provider"
                ".asyncio.create_subprocess_exec",
                side_effect=_spawn,
            ):
                async for delta in p.generate_stream(
                    "hi", "you are concise", "sonnet"
                ):
                    collected.append(delta)
            return collected

        result = asyncio.run(go())
        assert result == ["Hello", " world"]
        assert proc.stdin.closed is True

    def test_generate_stream_messages_collapses_history(self):
        import json as _json

        from akande.providers.claude_cli_provider import (
            ClaudeCliProvider,
        )

        with patch(
            "akande.providers.claude_cli_provider.shutil.which",
            return_value="/usr/local/bin/claude",
        ):
            p = ClaudeCliProvider()

        lines = [
            (
                _json.dumps(
                    {
                        "type": "stream_event",
                        "event": {
                            "type": "content_block_delta",
                            "delta": {
                                "type": "text_delta",
                                "text": "ok",
                            },
                        },
                    }
                ).encode()
                + b"\n"
            )
        ]
        proc = self._fake_proc(lines)
        captured: dict[str, list[str]] = {}

        async def _spawn(*args, **_kw):
            captured["argv"] = list(args)
            return proc

        async def go():
            collected = []
            with patch(
                "akande.providers.claude_cli_provider"
                ".asyncio.create_subprocess_exec",
                side_effect=_spawn,
            ):
                async for delta in p.generate_stream_messages(
                    [
                        {
                            "role": "system",
                            "content": "system prompt",
                        },
                        {
                            "role": "user",
                            "content": "first user",
                        },
                        {
                            "role": "assistant",
                            "content": "earlier reply",
                        },
                        {
                            "role": "user",
                            "content": "current question",
                        },
                    ],
                    "sonnet",
                    None,
                ):
                    collected.append(delta)
            return collected

        result = asyncio.run(go())
        assert result == ["ok"]
        # The collapsed system prompt should carry both the
        # original system text and the prior transcript inside
        # <previous_conversation> tags.
        argv = captured["argv"]
        idx = argv.index("--append-system-prompt")
        system_payload = argv[idx + 1]
        assert "system prompt" in system_payload
        assert "<previous_conversation>" in system_payload
        assert "earlier reply" in system_payload
        assert "first user" in system_payload

    def test_generate_stream_skips_non_text_events(self):
        import json as _json

        from akande.providers.claude_cli_provider import (
            ClaudeCliProvider,
        )

        with patch(
            "akande.providers.claude_cli_provider.shutil.which",
            return_value="/usr/local/bin/claude",
        ):
            p = ClaudeCliProvider()

        lines = [
            # content_block_delta but with non-text delta — skip
            (
                _json.dumps(
                    {
                        "type": "stream_event",
                        "event": {
                            "type": "content_block_delta",
                            "delta": {
                                "type": "thinking_delta",
                                "thinking": "internal",
                            },
                        },
                    }
                ).encode()
                + b"\n"
            ),
            # Real text delta
            (
                _json.dumps(
                    {
                        "type": "stream_event",
                        "event": {
                            "type": "content_block_delta",
                            "delta": {
                                "type": "text_delta",
                                "text": "real",
                            },
                        },
                    }
                ).encode()
                + b"\n"
            ),
        ]
        proc = self._fake_proc(lines)

        async def _spawn(*_a, **_kw):
            return proc

        async def go():
            out = []
            with patch(
                "akande.providers.claude_cli_provider"
                ".asyncio.create_subprocess_exec",
                side_effect=_spawn,
            ):
                async for delta in p.generate_stream(
                    "q", "s", "sonnet"
                ):
                    out.append(delta)
            return out

        assert asyncio.run(go()) == ["real"]
