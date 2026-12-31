# Copyright (C) 2026 Sebastien Rousseau.
#
# Licensed under the Apache License, Version 2.0 (the "License").
"""Long-term memory integration (Mem0-backed, optional).

Àkàndé carries two layers of state:

- :class:`~akande.conversation.ConversationStore` — *exact* history
  of every turn, by conversation, used to inject recent context
  into the prompt.  This is the v0.0.6-dev.2 layer.
- :class:`MemoryStore` (here) — *summarised* facts about the user
  and their conversations, retrieved by semantic similarity, used
  to give the model durable context across sessions.  Backed by
  Mem0 (`pip install mem0ai`) when available; a silent no-op
  otherwise so the rest of the system never branches on whether
  Mem0 is installed.

The module is intentionally side-effect free at import time: nothing
touches the network or loads a model unless a caller asks for a
:class:`MemoryStore` instance and the operator opted in.

Activation
----------
Memory is **off by default**.  Operators turn it on with::

    export AKANDE_MEMORY=1
    export OPENAI_API_KEY=...      # or other Mem0-supported backend

When ``AKANDE_PROFILE=eu`` or ``strict``, memory is permitted but
the operator is responsible for ensuring the chosen Mem0 backend
honours GDPR (right of access / right to erasure).  The
``akande data export`` / ``akande data delete`` CLI commands cover
the memories of a user, and what the history of Mem0 keeps of them,
while memory is switched on.
"""

from __future__ import annotations

import logging
import os
import sqlite3
from dataclasses import dataclass
from typing import Any

from akande.day_stores import scrub_file

logger = logging.getLogger(__name__)

DEFAULT_USER_ID = "default"
DEFAULT_MAX_MEMORIES = 5
DEFAULT_TOKEN_BUDGET = 400  # ~ 300 words, well under any model's ctx
_ALL_MEMORIES = 1_000_000

# The entries of memories that are gone. Mem0 writes one when it deletes.
_COUNT_GONE = """
    SELECT count(DISTINCT memory_id) FROM history
    WHERE is_deleted = 1 OR event = 'DELETE'
"""
_DELETE_GONE = """
    DELETE FROM history WHERE memory_id IN (
        SELECT memory_id FROM history
        WHERE is_deleted = 1 OR event = 'DELETE'
    )
"""


class MemoryStoreError(RuntimeError):
    """The memories of a user could not be read or deleted.

    ``removed`` says how many of them went before it failed.
    """

    def __init__(self, message: str, removed: int = 0) -> None:
        super().__init__(message)
        self.removed = removed


@dataclass(frozen=True)
class MemoryHit:
    """A single retrieved memory plus its similarity score."""

    text: str
    score: float
    memory_id: str | None = None


def _mem0_available() -> bool:
    try:
        import mem0  # noqa: F401
    except ImportError:  # pragma: no cover - dep-presence check
        return False
    return True


def _enabled_via_env() -> bool:
    return os.getenv("AKANDE_MEMORY", "0") == "1"


class MemoryStore:
    """Façade over Mem0 with an honest no-op fallback.

    Construction always succeeds.  When Mem0 isn't installed or the
    operator hasn't opted in, every method returns an empty result
    so call sites never need to branch.
    """

    def __init__(
        self,
        *,
        user_id: str = DEFAULT_USER_ID,
        client: Any | None = None,
    ) -> None:
        self.user_id = user_id
        self._client = client
        self._enabled = False
        #: Switched on by the operator, but could not be opened.
        self.unavailable = False
        if client is not None:
            self._enabled = True
            return
        if not _enabled_via_env():
            return
        if not _mem0_available():
            self.unavailable = True
            logger.info(
                "Memory disabled — mem0ai not installed",
                extra={
                    "event": "Memory:NotInstalled",
                },
            )
            return
        try:  # pragma: no cover - mem0 not installed in CI
            from mem0 import Memory

            self._client = Memory()
            self._enabled = True
            logger.info(
                "Memory store initialised",
                extra={
                    "event": "Memory:Initialised",
                    "extra_data": {
                        "user_id": user_id,
                    },
                },
            )
        except Exception as exc:
            self.unavailable = True
            logger.warning(
                "Memory init failed — continuing without",
                extra={
                    "event": "Memory:InitFailed",
                    "extra_data": {
                        "error": type(exc).__name__,
                    },
                },
            )

    @property
    def enabled(self) -> bool:
        return self._enabled

    # -- write ------------------------------------------------------

    def remember(
        self,
        text: str,
        *,
        metadata: dict | None = None,
    ) -> None:
        """Persist a memory atom.

        Atoms should be short statements about user preferences,
        facts, or context summaries — not raw conversation turns
        (those live in :class:`~akande.conversation.ConversationStore`).
        """
        if (
            not self._enabled
            or self._client is None
            or not text.strip()
        ):
            return
        try:
            self._client.add(
                text,
                user_id=self.user_id,
                metadata=metadata or {},
            )
        except Exception as exc:
            logger.warning(
                "Memory add failed",
                extra={
                    "event": "Memory:AddFailed",
                    "extra_data": {
                        "error": type(exc).__name__,
                    },
                },
            )

    # -- read -------------------------------------------------------

    def recall(
        self,
        query: str,
        *,
        limit: int = DEFAULT_MAX_MEMORIES,
    ) -> list[MemoryHit]:
        """Return memories semantically similar to ``query``."""
        if (
            not self._enabled
            or self._client is None
            or not query.strip()
        ):
            return []
        try:
            raw = self._client.search(
                query, user_id=self.user_id, limit=limit
            )
        except Exception as exc:
            logger.warning(
                "Memory search failed",
                extra={
                    "event": "Memory:SearchFailed",
                    "extra_data": {
                        "error": type(exc).__name__,
                    },
                },
            )
            return []
        return _normalise_hits(raw)

    # -- everything of one user -------------------------------------

    def list_all(self) -> list[MemoryHit]:
        """Return every memory of this user.

        Unlike :meth:`recall`, a failure raises
        :class:`MemoryStoreError`: an export or a deletion must not
        take "cannot tell" for "nothing there".
        """
        return _normalise_hits(self._raw_all())

    def _raw_all(self) -> list[dict]:
        if not self._enabled or self._client is None:
            return []
        try:
            # Mem0 stops at 100 unless told otherwise.
            return _coerce_iter(
                self._client.get_all(
                    user_id=self.user_id, limit=_ALL_MEMORIES
                )
            )
        except Exception as exc:
            raise MemoryStoreError(
                f"cannot be read ({type(exc).__name__})"
            ) from exc

    def forget_all(self) -> int:
        """Delete every memory for this user.  Returns the count.

        The words go out of the history that Mem0 keeps as well: it
        writes down each memory again when it deletes it.

        Raises :class:`MemoryStoreError` when something stays.
        """
        gone: list[str] = []
        trouble: list[str] = []
        try:
            for item in self._raw_all():
                gone.append(self._forget(item))
            if gone and self._raw_all():
                trouble.append("some memories are still there")
        except MemoryStoreError as exc:
            trouble.append(str(exc))
        try:
            self._forget_history(gone)
        except MemoryStoreError as exc:
            trouble.append(str(exc))
        if trouble:
            raise MemoryStoreError("; ".join(trouble), len(gone))
        logger.info(
            "Memory cleared",
            extra={
                "event": "Memory:Cleared",
                "extra_data": {
                    "user_id": self.user_id,
                    "count": len(gone),
                },
            },
        )
        return len(gone)

    def _forget(self, item: dict) -> str:
        ident = item.get("id") or item.get("memory_id")
        if not ident or self._client is None:
            raise MemoryStoreError("a memory without an id stays")
        try:
            self._client.delete(ident)
        except Exception as exc:
            raise MemoryStoreError(
                f"cannot be deleted ({type(exc).__name__})"
            ) from exc
        return str(ident)

    # -- the history of Mem0 ----------------------------------------

    def _forget_history(self, idents: list[str]) -> None:
        """Delete what the history says about the memories."""
        if not idents:
            return
        try:
            history = self._history()
            with history:
                history.executemany(
                    "DELETE FROM history WHERE memory_id = ?",
                    [(ident,) for ident in idents],
                )
            scrub_file(history)
        except (MemoryStoreError, sqlite3.Error) as exc:
            raise MemoryStoreError(
                f"the history of deleted memories stays ({exc})"
            ) from exc

    def _history(self) -> sqlite3.Connection:
        """The history of Mem0: a SQLite file without user names."""
        found = getattr(
            getattr(self._client, "db", None), "connection", None
        )
        if not isinstance(found, sqlite3.Connection):
            raise MemoryStoreError("the history cannot be reached")
        return found

    def count_gone(self) -> int:
        """Count the deleted memories that the history still quotes.

        It does not say whose they were.
        """
        if not self._enabled:
            return 0
        try:
            row = self._history().execute(_COUNT_GONE).fetchone()
        except sqlite3.Error as exc:
            raise MemoryStoreError(
                f"the history cannot be read ({exc})"
            ) from exc
        return int(row[0])

    def forget_gone(self) -> None:
        """Delete the history of all memories that are gone."""
        try:
            history = self._history()
            with history:
                history.execute(_DELETE_GONE)
            scrub_file(history)
        except sqlite3.Error as exc:
            raise MemoryStoreError(
                f"the history cannot be cleared ({exc})"
            ) from exc


def _normalise_hits(raw: Any) -> list[MemoryHit]:
    """Best-effort normalisation of Mem0's varied return shapes."""
    out: list[MemoryHit] = []
    for item in _coerce_iter(raw):
        text = (
            item.get("memory")
            or item.get("text")
            or item.get("content")
            or ""
        )
        score = float(item.get("score", 1.0))
        ident = item.get("id") or item.get("memory_id")
        if text:
            out.append(
                MemoryHit(text=text, score=score, memory_id=ident)
            )
    return out


def _coerce_iter(raw: Any) -> list[dict]:
    """Mem0 SDK has returned dict-of-list, list-of-dict, and bare
    list across versions; normalise to a list of dicts."""
    if isinstance(raw, dict):
        for key in ("results", "memories", "data"):
            if isinstance(raw.get(key), list):
                return [m for m in raw[key] if isinstance(m, dict)]
        return []
    if isinstance(raw, list):
        return [m for m in raw if isinstance(m, dict)]
    return []


def format_for_prompt(
    hits: list[MemoryHit],
    *,
    token_budget: int = DEFAULT_TOKEN_BUDGET,
) -> str:
    """Render hits as a system-prompt block under a token budget.

    Token estimation uses a 4-character-per-token rule of thumb —
    accurate enough for budget enforcement without pulling in a
    real tokeniser.  Hits past the budget are dropped silently so
    the rest of the prompt isn't truncated downstream.
    """
    if not hits:
        return ""
    char_budget = token_budget * 4
    lines: list[str] = []
    used = 0
    for h in hits:
        line = f"- {h.text.strip()}"
        if used + len(line) > char_budget:
            break
        lines.append(line)
        used += len(line)
    if not lines:
        return ""
    return (
        "<long_term_memory>\n"
        "Relevant memories from previous sessions:\n"
        + "\n".join(lines)
        + "\n</long_term_memory>"
    )
