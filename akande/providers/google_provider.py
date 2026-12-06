# SPDX-FileCopyrightText: 2024-2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT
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
"""Google Gemini API provider backed by the unified google-genai SDK."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from collections.abc import AsyncIterator
from typing import Any

from .base import LLMProvider
from .response import ProviderResponse


def _log_google_event(
    level: int,
    message: str,
    event: str,
    model_name: str,
    *,
    exc_info: bool = False,
    **extra_fields: Any,
) -> None:
    payload: dict[str, Any] = {
        "provider": "google",
        "model": model_name,
        **extra_fields,
    }
    logging.log(
        level,
        message,
        exc_info=exc_info,
        extra={"event": event, "extra_data": payload},
    )


class GoogleProvider(LLMProvider):
    """Google Gemini API provider.

    Env vars: GOOGLE_API_KEY
    """

    @property
    def provider_name(self) -> str:
        return "google"

    def __init__(self) -> None:
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise ImportError(
                "The 'google-genai' package is required "
                "for the Google provider. "
                "Install it with: pip install akande[google]"
            ) from exc
        api_key = os.getenv("GOOGLE_API_KEY", "")
        if not api_key:
            raise ValueError(
                "GOOGLE_API_KEY environment variable "
                "is required for the Google provider."
            )
        self._client: Any = genai.Client(api_key=api_key)
        self._types: Any = types
        self._default_model = "gemini-2.5-flash"

    def _build_config(
        self,
        system_prompt: str,
        params: dict[str, Any] | None,
    ) -> Any:
        config_kwargs: dict[str, Any] = dict(params or {})
        if system_prompt:
            config_kwargs["system_instruction"] = system_prompt
        if not config_kwargs:
            return None
        return self._types.GenerateContentConfig(**config_kwargs)

    def _call(
        self,
        user_prompt: str,
        system_prompt: str,
        model: str | None,
        params: dict[str, Any] | None = None,
    ) -> ProviderResponse:
        model_name = model or self._default_model
        config = self._build_config(system_prompt, params)
        response = self._client.models.generate_content(
            model=model_name,
            contents=user_prompt,
            config=config,
        )
        text = getattr(response, "text", "") or ""
        return ProviderResponse(text)

    async def generate_response(
        self,
        user_prompt: str,
        system_prompt: str,
        model: str | None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        model_name = model or self._default_model
        _log_google_event(
            logging.INFO,
            "LLM request sent",
            "LLM:RequestSent",
            model_name,
        )
        start = time.time()
        try:
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self._call(
                    user_prompt, system_prompt, model, params
                ),
            )
        except Exception:  # pragma: no cover - upstream failure logging
            latency = round((time.time() - start) * 1000, 2)
            _log_google_event(
                logging.ERROR,
                "LLM request failed",
                "LLM:RequestFailed",
                model_name,
                exc_info=True,
                latency_ms=latency,
            )
            raise
        latency = round((time.time() - start) * 1000, 2)
        _log_google_event(
            logging.INFO,
            "LLM response received",
            "LLM:ResponseReceived",
            model_name,
            latency_ms=latency,
        )
        return response

    def _open_stream(
        self,
        user_prompt: str,
        system_prompt: str,
        model_name: str,
        params: dict[str, Any] | None,
    ) -> Any:
        config = self._build_config(system_prompt, params)
        return self._client.models.generate_content_stream(
            model=model_name,
            contents=user_prompt,
            config=config,
        )

    async def generate_stream(
        self,
        user_prompt: str,
        system_prompt: str,
        model: str | None,
        params: dict[str, Any] | None = None,
    ) -> AsyncIterator[str]:
        """Native streaming via ``models.generate_content_stream``."""
        model_name = model or self._default_model
        _log_google_event(
            logging.INFO,
            "LLM stream request sent",
            "LLM:StreamRequestSent",
            model_name,
        )
        start = time.time()
        loop = asyncio.get_running_loop()
        try:
            stream = await loop.run_in_executor(
                None,
                self._open_stream,
                user_prompt,
                system_prompt,
                model_name,
                params,
            )
        except Exception:  # pragma: no cover - upstream failure logging
            latency = round((time.time() - start) * 1000, 2)
            _log_google_event(
                logging.ERROR,
                "LLM stream open failed",
                "LLM:StreamRequestFailed",
                model_name,
                exc_info=True,
                latency_ms=latency,
            )
            raise

        sentinel: Any = object()
        chunk_count = 0
        try:
            while True:
                item: Any = await loop.run_in_executor(
                    None, lambda: next(stream, sentinel)
                )
                if item is sentinel:
                    break
                delta = getattr(item, "text", "") or ""
                if delta:
                    chunk_count += 1
                    yield delta
        finally:
            latency = round((time.time() - start) * 1000, 2)
            _log_google_event(
                logging.INFO,
                "LLM stream completed",
                "LLM:StreamCompleted",
                model_name,
                chunks=chunk_count,
                latency_ms=latency,
            )

    def generate_response_sync(
        self,
        user_prompt: str,
        system_prompt: str,
        model: str | None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        model_name = model or self._default_model
        _log_google_event(
            logging.INFO,
            "LLM sync request sent",
            "LLM:RequestSent",
            model_name,
        )
        start = time.time()
        try:
            response = self._call(
                user_prompt, system_prompt, model, params
            )
        except Exception:  # pragma: no cover - upstream failure logging
            latency = round((time.time() - start) * 1000, 2)
            _log_google_event(
                logging.ERROR,
                "LLM sync request failed",
                "LLM:RequestFailed",
                model_name,
                exc_info=True,
                latency_ms=latency,
            )
            raise
        latency = round((time.time() - start) * 1000, 2)
        _log_google_event(
            logging.INFO,
            "LLM sync response received",
            "LLM:ResponseReceived",
            model_name,
            latency_ms=latency,
        )
        return response
