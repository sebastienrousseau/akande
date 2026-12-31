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

Deletion also covers what lies beside the conversations: the saved
answers, the briefings, audio files and logs, and the history of
Mem0. None of those says whose it is.  Saved answers always go, for
akande only has to ask again.  akande writes the files for whoever
gave no name, which is the user ``default``: they go with that user
when nobody else has a conversation on that day.  The rest stays
unless ``--unnamed`` is given.

What cannot be read or removed is named, and the command fails.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sqlite3
import sys
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any, TypeVar

from akande.conversation import DEFAULT_USER_ID, ConversationStore
from akande.day_stores import (
    clear_answers,
    count_answers,
    delete_user,
    find_answer_caches,
    find_day_files,
    find_day_stores,
    scrub,
    users_of,
)
from akande.db import CONVERSATIONS_DB_NAME, ConversationDB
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


@dataclasses.dataclass
class _Found:
    """What there is to delete, and what stays."""

    conversations: dict[Path, int]
    answers: dict[Path, int]
    files: list[Path]
    memories: int
    gone_memories: int
    kept: list[str]
    problems: list[str]

    def counts(self) -> str:
        return _counts(
            sum(self.conversations.values()),
            self.memories,
            sum(self.answers.values()),
            len(self.files),
        )

    def nothing(self) -> bool:
        return not (
            self.conversations
            or self.answers
            or self.files
            or self.memories
            or self.gone_memories
            or self.kept
            or self.problems
        )


@dataclasses.dataclass
class _Removed:
    """What went, counted and named."""

    conversations: int = 0
    memories: int = 0
    answers: int = 0
    files: int = 0
    names: list[str] = dataclasses.field(default_factory=list)

    def counts(self) -> str:
        return _counts(
            self.conversations, self.memories, self.answers, self.files
        )


def _counts(
    conversations: int, memories: int, answers: int, files: int
) -> str:
    return (
        f"{conversations} conversations, {memories} memories, "
        f"{answers} saved answers and {files} files"
    )


def _look(memory: MemoryStore, user_id: str, unnamed: bool) -> _Found:
    """Find everything of ``user_id``; change nothing."""
    stores, problems = find_day_stores(Path())
    days = _over_days(
        stores,
        problems,
        lambda store: (
            len(store.list(user_id=user_id, limit=-1)),
            users_of(store),
        ),
    )
    files, file_problems = find_day_files(Path())
    users_of_day = {path: users for path, (_, users) in days.items()}
    mine = [
        path
        for path in files
        if unnamed or _is_of(user_id, path, users_of_day)
    ]
    problems += file_problems
    memories = len(_memories(memory, problems))
    gone = _gone_memories(memory, problems)
    kept = [str(path) for path in files if path not in set(mine)]
    if gone and not unnamed:
        kept.append(f"the history of {gone} memories that are gone")
    return _Found(
        conversations={p: n for p, (n, _) in days.items() if n},
        answers=_answers(problems),
        files=mine,
        memories=memories,
        gone_memories=gone if unnamed else 0,
        kept=kept,
        problems=problems,
    )


def _is_of(
    user_id: str, file: Path, users_of_day: dict[Path, set[str]]
) -> bool:
    """Say whether ``file`` can only be of ``user_id``.

    akande writes a file only for the user without a name. A store
    that could not be read may hold somebody else's conversation.
    """
    store = file.parent / CONVERSATIONS_DB_NAME
    if user_id != DEFAULT_USER_ID:
        return False
    if store not in users_of_day:
        return not os.path.lexists(store)
    return users_of_day[store] <= {user_id}


def _answers(problems: list[str]) -> dict[Path, int]:
    """Count the saved answers of each day that has any."""
    caches, cache_problems = find_answer_caches(Path())
    problems += cache_problems
    counted = {}
    for path in caches:
        try:
            counted[path] = count_answers(path)
        except sqlite3.Error as exc:
            problems.append(f"{path}: {exc}")
    return {path: count for path, count in counted.items() if count}


def _gone_memories(memory: MemoryStore, problems: list[str]) -> int:
    try:
        return memory.count_gone()
    except MemoryStoreError as exc:
        problems.append(f"long-term memory: {exc}")
        return 0


def _delete(ns: argparse.Namespace) -> int:
    memory = MemoryStore(user_id=ns.user)
    found = _look(memory, ns.user, ns.unnamed)
    whose = f"user_id={ns.user!r}"
    if found.nothing():
        print(f"No data found for {whose}", file=sys.stderr)
        return 0
    if not ns.yes:
        print(
            f"Refusing to delete {found.counts()} for {whose} "
            "without --yes",
            file=sys.stderr,
        )
        _report([str(path) for path in found.files])
        _report_rest(found)
        return 1
    removed = _remove(found, memory, ns.user)
    if found.problems or found.kept:
        print(
            f"Not finished: removed {removed.counts()} for {whose}",
            file=sys.stderr,
        )
    else:
        print(
            f"Deleted {removed.counts()} for {whose}", file=sys.stderr
        )
    _report(removed.names)
    _report_rest(found)
    return 1 if found.problems or found.kept else 0


def _report_rest(found: _Found) -> None:
    """Name what is not deleted, and why."""
    if found.problems:
        print("Could not remove or check:", file=sys.stderr)
        _report(found.problems)
    if found.kept:
        print(
            "Kept, because it names no user and may be somebody "
            "else's (--unnamed deletes it too):",
            file=sys.stderr,
        )
        _report(found.kept)


def _remove(
    found: _Found, memory: MemoryStore, user_id: str
) -> _Removed:
    """Delete what was found; add to its problems what stays.

    The files go first: the conversations tell whose they are, so a
    second run still knows it when the first one is cut short.
    """
    removed = _Removed()
    for path in found.files:
        try:
            path.unlink()
        except OSError as exc:
            found.problems.append(f"{path}: {exc.strerror}")
            continue
        removed.files += 1
        removed.names.append(str(path))
    for path in found.answers:
        try:
            count = clear_answers(path)
        except sqlite3.Error as exc:
            found.problems.append(f"{path}: {exc}")
            continue
        removed.answers += count
        removed.names.append(f"{path}: {count} saved answers")
    _delete_days(found, removed, user_id)
    _forget(found, removed, memory)
    return removed


def _delete_days(
    found: _Found, removed: _Removed, user_id: str
) -> None:
    """Delete the conversations in the store of each day."""
    for path in found.conversations:

        def clear(store: ConversationStore, path: Path = path) -> None:
            count = delete_user(store, user_id)
            removed.conversations += count
            removed.names.append(f"{path}: {count} conversations")
            scrub(store)

        _over_days([path], found.problems, clear)


def _forget(
    found: _Found, removed: _Removed, memory: MemoryStore
) -> None:
    try:
        if found.memories:
            removed.memories = memory.forget_all()
        if found.gone_memories:
            memory.forget_gone()
            removed.names.append(
                f"the history of {found.gone_memories} memories "
                "that are gone"
            )
    except MemoryStoreError as exc:
        removed.memories = removed.memories or exc.removed
        found.problems.append(f"long-term memory: {exc}")
