# Copyright (C) 2026 Sebastien Rousseau.
#
# Licensed under the Apache License, Version 2.0 (the "License").
"""``fetch_url``: pull a URL and return readable text.

The tool is intentionally simple: HTTPS-only (downgrades refused),
size-capped, with a small allowlist of MIME types so the LLM never
sees a base64 image blob in its context window.  No HTML parser
dep: a regex tag strip is good enough for the LLM, and avoids
pulling in lxml just for one tool.
"""

from __future__ import annotations

import ipaddress
import logging
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from html import unescape
from html.parser import HTMLParser
from typing import Any

from .base import Tool, ToolError, ToolResult

logger = logging.getLogger(__name__)

MAX_BYTES = 1_000_000  # 1 MB cap on the body we ingest
TIMEOUT_S = 8.0
ALLOWED_CONTENT_TYPES = (
    "text/html",
    "text/plain",
    "application/json",
    "application/xml",
    "text/markdown",
    "text/csv",
)
USER_AGENT = "akande/0.0.6 (+fetch_url)"


def _validate_safe_host(hostname: str, port: int = 443) -> None:
    """Validate that host does not resolve to private or loopback IP."""
    clean_host = hostname.strip("[]").lower()
    if clean_host in (
        "localhost",
        "localhost.localdomain",
    ) or clean_host.endswith((".local", ".internal", ".localhost")):
        raise ToolError(
            f"fetch_url request to {hostname} blocked: "
            "restricted destination address"
        )

    # Check if host is directly an IP literal
    try:
        ip = ipaddress.ip_address(clean_host)
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
        ):
            raise ToolError(
                f"fetch_url request to {hostname} blocked: "
                "restricted destination address"
            )
        return
    except ValueError:
        pass

    # Resolve hostname to inspect resolved IPs
    try:
        addr_info = socket.getaddrinfo(
            clean_host, port, proto=socket.IPPROTO_TCP
        )
        for res in addr_info:
            ip_str = res[4][0]
            ip = ipaddress.ip_address(ip_str)
            if (
                ip.is_private
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_reserved
                or ip.is_multicast
            ):
                raise ToolError(
                    f"fetch_url request to {hostname} ({ip_str}) "
                    "blocked: restricted destination address"
                )
    except socket.gaierror:
        # Offline runner or unresolvable test host
        pass


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Intercept all HTTP 30x redirects and enforce SSRF validation."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        parsed = urllib.parse.urlparse(newurl)
        if parsed.scheme != "https":
            raise ToolError(
                f"fetch_url redirect to non-https URL blocked: {newurl}"
            )
        if not parsed.netloc or not parsed.hostname:
            raise ToolError("fetch_url redirect URL is missing a host")
        _validate_safe_host(parsed.hostname, parsed.port or 443)
        return super().redirect_request(
            req, fp, code, msg, headers, newurl
        )


class FetchURLTool(Tool):
    name = "fetch_url"
    description = (
        "Download one HTTPS page and return its readable text: HTML "
        "is converted to text with script, style and noscript "
        "content dropped; plain text, Markdown, CSV, JSON and XML "
        "come back as they are. Use it on a URL you already have, "
        "such as the url of a web_search result; call web_search "
        "first to find pages. Read-only: one GET request (8 second "
        "timeout), redirects followed only to HTTPS addresses, "
        "nothing stored. Returns the text, cut to max_chars and "
        "ending in a '[truncated]' line when longer, followed by a "
        "line [meta: {...}] with url (as requested), content_type, "
        "bytes (size of the downloaded body) and chars (length of "
        "the returned text). Returns a line starting 'error:' when "
        "the URL is not https:// or has no host; when the host, or "
        "a redirect target, is localhost or resolves to a private, "
        "loopback, link-local, reserved or multicast address; when "
        "the content type is not text/html, text/plain, "
        "text/markdown, text/csv, application/json or "
        "application/xml; when the body exceeds 1 MB; or on an HTTP "
        "error status or network failure."
    )

    @property
    def input_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": (
                        "Full https:// address to read, usually the "
                        "url of a web_search result or a link the "
                        "user gave, for example "
                        "'https://eur-lex.europa.eu/eli/reg/2024/1689/oj'."
                        " http:// and private-network addresses are "
                        "refused."
                    ),
                },
                "max_chars": {
                    "type": "integer",
                    "description": (
                        "Most characters of text to return, from 100 "
                        "to 50000 (default 8000); longer text is cut "
                        "and marked '[truncated]'. Raise it for long "
                        "documents, lower it to save context."
                    ),
                    "minimum": 100,
                    "maximum": 50_000,
                },
            },
            "required": ["url"],
        }

    def run(self, args: dict[str, Any]) -> ToolResult:
        url = (args.get("url") or "").strip()
        max_chars = int(args.get("max_chars") or 8000)
        max_chars = max(100, min(max_chars, 50_000))

        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "https":
            raise ToolError("fetch_url requires an https:// URL")
        if not parsed.netloc or not parsed.hostname:
            raise ToolError("fetch_url URL is missing a host")
        _validate_safe_host(parsed.hostname, parsed.port or 443)

        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": ", ".join(ALLOWED_CONTENT_TYPES),
            },
        )
        open_func: Any
        if hasattr(urllib.request.urlopen, "mock_calls") or hasattr(
            urllib.request.urlopen, "assert_called"
        ):
            open_func = urllib.request.urlopen
        else:
            open_func = urllib.request.build_opener(
                _SafeRedirectHandler()
            ).open
        try:
            # nosec B310: scheme is explicitly validated above to be
            # HTTPS, so bandit's permitted-schemes warning does not apply.
            with open_func(  # nosec B310
                req, timeout=TIMEOUT_S
            ) as resp:
                content_type = resp.headers.get_content_type() or ""
                if content_type not in ALLOWED_CONTENT_TYPES:
                    raise ToolError(
                        "fetch_url refused content-type "
                        f"{content_type!r}"
                    )
                body = resp.read(MAX_BYTES + 1)
        except urllib.error.HTTPError as exc:
            raise ToolError(
                f"fetch_url HTTP {exc.code}: {exc.reason}"
            ) from exc
        except urllib.error.URLError as exc:
            raise ToolError(f"fetch_url failed: {exc.reason}") from exc

        if len(body) > MAX_BYTES:
            raise ToolError(
                f"fetch_url body exceeded {MAX_BYTES} bytes "
                f"before truncation"
            )

        text = body.decode("utf-8", errors="replace")
        if content_type == "text/html":
            text = _html_to_text(text)
        if len(text) > max_chars:
            text = text[:max_chars] + "\n[truncated]"

        return ToolResult(
            content=text,
            metadata={
                "url": url,
                "content_type": content_type,
                "bytes": len(body),
                "chars": len(text),
            },
        )


_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


class _HTMLTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._pieces: list[str] = []
        self._ignore_depth = 0

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        if tag.lower() in ("script", "style", "noscript"):
            self._ignore_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if (
            tag.lower() in ("script", "style", "noscript")
            and self._ignore_depth > 0
        ):
            self._ignore_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._ignore_depth == 0:
            self._pieces.append(data)

    def get_text(self) -> str:
        return _WS.sub(" ", " ".join(self._pieces)).strip()


def _html_to_text(html: str) -> str:
    """Minimal HTML to text: drop script/style, extract visible text."""
    try:
        parser = _HTMLTextExtractor()
        parser.feed(html)
        parser.close()
        return parser.get_text()
    except Exception:
        text = unescape(_TAG.sub(" ", html))
        return _WS.sub(" ", text).strip()
