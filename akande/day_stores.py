# Copyright (C) 2026 Sebastien Rousseau.
#
# Licensed under the Apache License, Version 2.0 (the "License").
"""Find and clear the conversation stores of every day.

Àkàndé writes the conversations of each day to a store of its own,
``YYYY-MM-DD/conversations.db`` below the directory that it runs in.
Export and deletion for a person have to reach all of them.

Nothing here follows a symbolic link, creates a folder, or opens a
store for writing before its tables show that Àkàndé wrote it.
"""

from __future__ import annotations

import datetime
import os
import re
import sqlite3
import stat
from contextlib import closing
from pathlib import Path

from akande.conversation import ConversationStore
from akande.db import CONVERSATIONS_DB_NAME

_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

# SQLite opens these beside the store and would follow a link there.
_COMPANIONS = ("-wal", "-shm", "-journal")

_COLUMNS = {
    "conversations": {"id", "user_id", "title", "created_at"},
    "turns": {"id", "conv_id", "role", "content", "ts"},
}


def find_day_stores(root: Path) -> tuple[list[Path], list[str]]:
    """Return the stores below ``root``, newest day first.

    The second list says, one line each, which stores may hold
    conversations but are left alone, and why.
    """
    stores: list[Path] = []
    problems: list[str] = []
    for name in sorted(os.listdir(root), reverse=True):
        if not _is_day(name):
            continue
        store = root / name / CONVERSATIONS_DB_NAME
        try:
            problem = _why_not(store)
            usable = problem is None and _written_by_akande(store)
        except (FileNotFoundError, NotADirectoryError):
            continue
        except (OSError, sqlite3.Error, ValueError) as exc:
            problem, usable = f"cannot be read ({exc})", False
        if problem:
            problems.append(f"{store}: {problem}")
        elif usable:
            stores.append(store)
    return stores, problems


def _is_day(name: str) -> bool:
    if not _DAY.fullmatch(name):
        return False
    try:
        datetime.date.fromisoformat(name)
    except ValueError:
        return False
    return True


def _why_not(store: Path) -> str | None:
    """Say why ``store`` must not be opened, or ``None``.

    Raises ``FileNotFoundError`` when the day has no store.
    """
    mode = store.lstat().st_mode
    if store.parent.is_symlink():
        return "the folder is a symbolic link, not followed"
    if stat.S_ISLNK(mode):
        return "a symbolic link, not followed"
    if not stat.S_ISREG(mode):
        return "not a regular file"
    for suffix in _COMPANIONS:
        if Path(f"{store}{suffix}").is_symlink():
            return f"{store.name}{suffix} is a symbolic link"
    return None


def _written_by_akande(store: Path) -> bool:
    """Look at the tables without changing the file.

    An empty database holds nothing and gives ``False``. Tables of
    another program raise ``ValueError``.
    """
    uri = f"{store.absolute().as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        tables = conn.execute("SELECT name FROM sqlite_master")
        if not tables.fetchall():
            return False
        for table, wanted in _COLUMNS.items():
            info = conn.execute(f"PRAGMA table_info({table})")
            if not wanted <= {row[1] for row in info}:
                raise ValueError("not a store of akande")
    return True


def delete_user(store: ConversationStore, user_id: str) -> int:
    """Delete the conversations of ``user_id`` and their turns."""
    with store.db.lock:
        cursor = store.db.conn.execute(
            "DELETE FROM conversations WHERE user_id = ?",
            (user_id,),
        )
    return cursor.rowcount


def scrub(store: ConversationStore) -> None:
    """Take the deleted text out of the file as well.

    SQLite only marks deleted rows as free: the words stay in the
    file and in its write-ahead log until they are overwritten.
    """
    with store.db.lock:
        conn = store.db.conn
        conn.execute("PRAGMA temp_store = MEMORY")
        conn.execute("VACUUM")
        row = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
    if row[0]:
        raise sqlite3.OperationalError(
            "in use by another program, deleted text may remain"
        )
