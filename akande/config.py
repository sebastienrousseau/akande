# Copyright (C) 2024 Sebastien Rousseau.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or
# implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
import os

from dotenv import load_dotenv

# Loads environment variables from a .env file into the environment.
load_dotenv()

# Configuration

# Number of seconds allowed per API call before timing out.
API_CALL_TIMEOUT = 90

# Gets OpenAI API key from the environment variables loaded by load_dotenv().
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# Gets the name of default OpenAI model to use from the environment variables
OPENAI_DEFAULT_MODEL = os.getenv("OPENAI_DEFAULT_MODEL")

# Provider-neutral model override.  Takes precedence over
# OPENAI_DEFAULT_MODEL, which is kept as a fallback for existing setups.
AKANDE_MODEL = os.getenv("AKANDE_MODEL")


def configured_model() -> str | None:
    """Return the model the operator configured, or None.

    None means "no model configured": callers pass it through so the
    active provider falls back to its own default model.
    """
    return AKANDE_MODEL or OPENAI_DEFAULT_MODEL or None


def effective_model(provider: object) -> str:
    """Return the model requests to ``provider`` go to.

    The configured model when one is set, else the provider's own
    default, else "" when neither is known.
    """
    default = getattr(provider, "_default_model", "")
    if not isinstance(default, str):
        default = ""
    return configured_model() or default


# LLM provider to use (default: "openai"). See akande/providers/ for options.
# Available: openai, anthropic, google, ollama, azure_openai, mistral,
#            cohere, huggingface, groq, lmstudio
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai")

# Optional shared API key for the Web/HTTP surface.  When set, callers
# must supply the same value in the ``X-Akande-Key`` request header on
# every ``/api/*`` route.  Leave unset for purely local development; the
# server logs a startup warning in that case.
AKANDE_API_KEY = os.getenv("AKANDE_API_KEY")

# Optional Redis URL for distributed rate limiting.  When set, the
# server uses a Redis-backed sliding-window limiter so multiple
# instances share state.  Falls back to in-memory if Redis is
# unreachable (with a warning log).
REDIS_URL = os.getenv("REDIS_URL")
