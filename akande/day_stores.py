# Copyright (C) 2026 Sebastien Rousseau.
#
# Licensed under the Apache License, Version 2.0 (the "License").
"""Find and clear what Àkàndé wrote on every day.

Àkàndé writes the conversations of each day to a store of its own,
``YYYY-MM-DD/conversations.db`` below the directory that it runs in.
Export and deletion for a person have to reach all of them. In the
same folder lie the saved answers, ``akande_cache.db``, and the
briefings, audio files and logs. Those name no user.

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
from typing import TypeAlias

from akande.conversation import ConversationStore
from akande.db import CACHE_DB_NAME, CONVERSATIONS_DB_NAME

# The tables of a database, each with columns that it must have.
_Tables: TypeAlias = dict[str, set[str]]

_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

# SQLite opens these beside the store and would follow a link there.
_COMPANIONS = ("-wal", "-shm", "-journal")

_CONVERSATIONS = {
    "conversations": {"id", "user_id", "title", "created_at"},
    "turns": {"id", "conv_id", "role", "content", "ts"},
}
_ANSWERS = {"cache": {"prompt_hash", "response", "timestamp"}}

# The names that ``akande.utils.get_output_filename`` gives.
_OUTPUT = re.compile(
    r"[0-9]{4}(-[0-9]{2}){5}-Akande"
    r"\.(pdf|pdf\.audit\.json|csv|mp3|wav|log)"
)
_LINKED_FOLDER = "the folder is a symbolic link, not followed"


def find_day_stores(root: Path) -> tuple[list[Path], list[str]]:
    """Return the stores below ``root``, newest day first.

    The second list says, one line each, which stores may hold
    conversations but are left alone, and why.
    """
    return _find_databases(root, CONVERSATIONS_DB_NAME, _CONVERSATIONS)


def find_answer_caches(root: Path) -> tuple[list[Path], list[str]]:
    """Return the databases of saved answers, newest day first.

    The second list is like that of :func:`find_day_stores`.
    """
    return _find_databases(root, CACHE_DB_NAME, _ANSWERS)


def find_day_files(root: Path) -> tuple[list[Path], list[str]]:
    """Return the briefings, audio files and logs, newest day first.

    A file counts only with a name that Àkàndé gives. The second list
    says which of them are left alone, and why.
    """
    files: list[Path] = []
    problems: list[str] = []
    for folder in _day_folders(root):
        try:
            outputs = _outputs_in(folder)
            if outputs and folder.is_symlink():
                problems.append(f"{folder}: {_LINKED_FOLDER}")
                continue
            for path in outputs:
                problem = _why_no_file(path)
                if problem:
                    problems.append(f"{path}: {problem}")
                else:
                    files.append(path)
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as exc:
            problems.append(f"{folder}: cannot be read ({exc})")
    return files, problems


def _outputs_in(folder: Path) -> list[Path]:
    return [
        folder / name
        for name in sorted(os.listdir(folder))
        if _OUTPUT.fullmatch(name)
    ]


def _day_folders(root: Path) -> list[Path]:
    names = sorted(os.listdir(root), reverse=True)
    return [root / name for name in names if _is_day(name)]


def _find_databases(
    root: Path, file_name: str, tables: _Tables
) -> tuple[list[Path], list[str]]:
    stores: list[Path] = []
    problems: list[str] = []
    for folder in _day_folders(root):
        store = folder / file_name
        try:
            problem = _why_not(store)
            usable = problem is None and _written_by_akande(
                store, tables
            )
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
    problem = _why_no_file(store)
    if store.parent.is_symlink():
        return _LINKED_FOLDER
    if problem:
        return problem
    for suffix in _COMPANIONS:
        if Path(f"{store}{suffix}").is_symlink():
            return f"{store.name}{suffix} is a symbolic link"
    return None


def _why_no_file(path: Path) -> str | None:
    """Say why ``path`` itself is no plain file, or ``None``."""
    mode = path.lstat().st_mode
    if stat.S_ISLNK(mode):
        return "a symbolic link, not followed"
    if not stat.S_ISREG(mode):
        return "not a regular file"
    return None


def _written_by_akande(store: Path, tables: _Tables) -> bool:
    """Look at the tables without changing the file.

    An empty database holds nothing and gives ``False``. Tables of
    another program raise ``ValueError``.
    """
    uri = f"{store.absolute().as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        found = conn.execute("SELECT name FROM sqlite_master")
        if not found.fetchall():
            return False
        for table, wanted in tables.items():
            info = conn.execute(f"PRAGMA table_info({table})")
            if not wanted <= {row[1] for row in info}:
                raise ValueError("not a store of akande")
    return True


def users_of(store: ConversationStore) -> set[str]:
    """Return everybody who has a conversation in ``store``."""
    with store.db.lock:
        rows = store.db.conn.execute(
            "SELECT DISTINCT user_id FROM conversations"
        ).fetchall()
    return {row[0] for row in rows}


def count_answers(cache: Path) -> int:
    """Count the saved answers without changing the file."""
    uri = f"{cache.absolute().as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        row = conn.execute("SELECT count(*) FROM cache").fetchone()
    return int(row[0])


def clear_answers(cache: Path) -> int:
    """Delete the saved answers of one day; return how many went."""
    uri = f"{cache.absolute().as_uri()}?mode=rw"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        gone = conn.execute("DELETE FROM cache").rowcount
        conn.commit()
        scrub_file(conn)
    return gone


def delete_user(store: ConversationStore, user_id: str) -> int:
    """Delete the conversations of ``user_id`` and their turns."""
    with store.db.lock:
        cursor = store.db.conn.execute(
            "DELETE FROM conversations WHERE user_id = ?",
            (user_id,),
        )
    return cursor.rowcount


def scrub(store: ConversationStore) -> None:
    """Take the deleted text out of the file of ``store`` as well."""
    with store.db.lock:
        scrub_file(store.db.conn)


def scrub_file(conn: sqlite3.Connection) -> None:
    """Take the deleted text out of a database file as well.

    SQLite only marks deleted rows as free: the words stay in the
    file and in its write-ahead log until they are overwritten.
    """
    conn.execute("PRAGMA temp_store = MEMORY")
    conn.execute("VACUUM")
    row = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
    if row[0]:
        raise sqlite3.OperationalError(
            "in use by another program, deleted text may remain"
        )
