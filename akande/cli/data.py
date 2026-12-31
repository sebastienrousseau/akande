# Copyright (C) 2026 Sebastien Rousseau.
#
# Licensed under the Apache License, Version 2.0 (the "License").
"""``akande data {export, delete}`` — GDPR data subject controls.

These commands operate on the conversation store of every day below
the current directory, and let an operator satisfy Articles 15 (right
of access) and 17 (right to erasure) without writing SQL.  The
implementation is deliberately small — formats are JSON, output goes
to stdout by default, deletion is opt-in via ``--yes`` so a typo
can't wipe a user's history.

What cannot be read or removed is named, and the command fails.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sqlite3
import sys
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any, TypeVar

from akande.conversation import ConversationStore
from akande.day_stores import delete_user, find_day_stores, scrub
from akande.db import ConversationDB
from akande.memory import MemoryHit, MemoryStore, MemoryStoreError

_T = TypeVar("_T")


def _dump_store(
    store: ConversationStore, user_id: str
) -> list[dict[str, Any]]:
    """Every conversation of ``user_id`` in one store, with turns."""
    # A negative limit is SQLite's "no limit".
    return [
        {
            "conversation": dataclasses.asdict(conv),
            "turns": [
                dataclasses.asdict(turn)
                for turn in store.recent_turns(conv.id, limit=-1)
            ],
        }
        for conv in store.list(user_id=user_id, limit=-1)
    ]


def _payload(
    user_id: str,
    conversations: list[dict[str, Any]],
    memories: list[MemoryHit],
    *,
    memory_enabled: bool,
) -> dict[str, Any]:
    """Build the JSON dump for a single data subject.

    Includes:

    - every conversation owned by ``user_id`` and all of its turns
      (Article 15: right of access to the categories of personal
      data processed)
    - every Mem0 memory atom for that user when a memory store is
      active (long-term inferred facts also fall under Article 15)
    """
    return {
        "user_id": user_id,
        "conversation_count": len(conversations),
        "conversations": conversations,
        "memory_enabled": memory_enabled,
        "memory_count": len(memories),
        "memories": [dataclasses.asdict(hit) for hit in memories],
    }


def data_command(ns: argparse.Namespace) -> int:
    if ns.data_command == "export":
        return _export(ns)
    if ns.data_command == "delete":
        return _delete(ns)
    print(
        "usage: akande data {export,delete} …",
        file=sys.stderr,
    )
    return 2


def _over_days(
    paths: list[Path],
    problems: list[str],
    action: Callable[[ConversationStore], _T],
) -> dict[Path, _T]:
    """Run ``action`` on the store of each day.

    A store that fails is noted in ``problems``; the others still
    get their turn.
    """
    results: dict[Path, _T] = {}
    for path in paths:
        try:
            with closing(ConversationDB(str(path))) as db:
                results[path] = action(ConversationStore(db=db))
        except (OSError, sqlite3.Error, ValueError) as exc:
            problems.append(f"{path}: {exc}")
    return results


def _memories(
    memory: MemoryStore, problems: list[str]
) -> list[MemoryHit]:
    if memory.unavailable:
        problems.append("long-term memory: on, but cannot be opened")
    try:
        return memory.list_all()
    except MemoryStoreError as exc:
        problems.append(f"long-term memory: {exc}")
        return []


def _report(problems: list[str]) -> None:
    for problem in problems:
        print(f"  {problem}", file=sys.stderr)


def _export(ns: argparse.Namespace) -> int:
    paths, problems = find_day_stores(Path())
    days = _over_days(
        paths, problems, lambda store: _dump_store(store, ns.user)
    )
    memory = MemoryStore(user_id=ns.user)
    payload = _payload(
        ns.user,
        [conv for day in days.values() for conv in day],
        _memories(memory, problems),
        memory_enabled=memory.enabled,
    )
    text = json.dumps(
        payload,
        sort_keys=True,
        indent=2,
        ensure_ascii=False,
        # SQLite returns datetimes for declared TIMESTAMP columns;
        # serialise them as ISO strings rather than raising.
        default=str,
    )
    if ns.output:
        with open(ns.output, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(
            f"Wrote {payload['conversation_count']} "
            f"conversations for user_id={ns.user!r} → "
            f"{ns.output}",
            file=sys.stderr,
        )
    else:
        sys.stdout.write(text)
        sys.stdout.write("\n")
    if problems:
        print(
            f"The export for user_id={ns.user!r} is not complete:",
            file=sys.stderr,
        )
        _report(problems)
        return 1
    return 0


def _delete(ns: argparse.Namespace) -> int:
    paths, problems = find_day_stores(Path())
    found = _over_days(
        paths,
        problems,
        lambda store: len(store.list(user_id=ns.user, limit=-1)),
    )
    memory = MemoryStore(user_id=ns.user)
    memory_count = len(_memories(memory, problems))
    total = sum(found.values())

    if not total and not memory_count and not problems:
        print(
            f"No data found for user_id={ns.user!r}",
            file=sys.stderr,
        )
        return 0
    if not ns.yes:
        print(
            f"Refusing to delete {total} "
            f"conversations and {memory_count} memories for "
            f"user_id={ns.user!r} without --yes",
            file=sys.stderr,
        )
        _report(problems)
        return 1
    removed = _delete_days(
        [path for path, count in found.items() if count],
        problems,
        ns.user,
    )
    forgotten = _forget(memory, problems) if memory_count else 0
    counts = (
        f"{removed} conversations and {forgotten} memories for "
        f"user_id={ns.user!r}"
    )
    if problems:
        print(
            f"Not finished: removed {counts}, but could not "
            "remove or check everything:",
            file=sys.stderr,
        )
        _report(problems)
        return 1
    print(f"Deleted {counts}", file=sys.stderr)
    return 0


def _delete_days(
    paths: list[Path], problems: list[str], user_id: str
) -> int:
    """Delete in each store; return how many conversations went."""
    removed = 0

    def clear(store: ConversationStore) -> None:
        nonlocal removed
        removed += delete_user(store, user_id)
        scrub(store)

    _over_days(paths, problems, clear)
    return removed


def _forget(memory: MemoryStore, problems: list[str]) -> int:
    try:
        return memory.forget_all()
    except MemoryStoreError as exc:
        problems.append(f"long-term memory: {exc}")
        return 0
