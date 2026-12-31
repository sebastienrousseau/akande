# Copyright (C) 2026 Sebastien Rousseau.
#
# Licensed under the Apache License, Version 2.0 (the "License").
"""Tests for the GDPR data-subject CLI (v0.0.6 Track E)."""

import argparse
import json
import os
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from akande.cli import data as data_cli
from akande.cli.data import data_command
from akande.conversation import ConversationStore
from akande.db import ConversationDB
from akande.memory import MemoryStore

TODAY = date.today().isoformat()
YESTERDAY = (date.today() - timedelta(days=1)).isoformat()
LONG_AGO = "2025-02-03"
DAYS = (TODAY, YESTERDAY, LONG_AGO)


def _write(store_path, *users):
    """Write one conversation per user, as akande would."""
    store_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(ConversationDB(str(store_path))) as db:
        store = ConversationStore(db=db)
        for user in users:
            conv = store.create(user_id=user, title="briefing")
            store.append_turn(conv.id, "user", f"words of {user}")


def _count(store_path, user):
    with closing(sqlite3.connect(store_path)) as conn:
        return conn.execute(
            "SELECT count(*) FROM conversations WHERE user_id = ?",
            (user,),
        ).fetchone()[0]


def _snapshot(folder):
    return {
        p.relative_to(folder): p.read_bytes()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    """An empty directory to run akande in, apart from any home."""
    monkeypatch.setenv("AKANDE_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("AKANDE_MEMORY", raising=False)
    root = tmp_path / "work"
    root.mkdir()
    monkeypatch.chdir(root)
    return root


@pytest.fixture
def days(workdir):
    """Alice and Bob talked on three days; other things lie beside."""
    for day in DAYS:
        _write(workdir / day / "conversations.db", "alice", "bob")
    (workdir / "2024-01-01").mkdir()
    (workdir / "stray.txt").write_text("not akande's")
    (workdir / "2024-01-02").write_text("a file named like a day")
    _write(workdir / "2024-99-99" / "conversations.db", "alice")
    _write(workdir / "backup" / "conversations.db", "alice")
    return workdir


@pytest.fixture
def memory(monkeypatch):
    """A Mem0 stand-in that really forgets."""
    kept = {"m1": "likes tea", "m2": "lives in Paris"}
    client = MagicMock()
    client.get_all.side_effect = lambda **_: {
        "results": [{"id": k, "memory": v} for k, v in kept.items()]
    }
    client.delete.side_effect = kept.pop
    client.db.connection = sqlite3.connect(":memory:")
    client.db.connection.execute(
        "CREATE TABLE history "
        "(memory_id TEXT, event TEXT, is_deleted INTEGER)"
    )
    monkeypatch.setattr(
        data_cli,
        "MemoryStore",
        lambda user_id: MemoryStore(user_id=user_id, client=client),
    )
    client.kept = kept
    yield client
    client.db.connection.close()


def _ns(**overrides):
    """Build an argparse.Namespace matching the CLI parser."""
    defaults = {
        "data_command": "export",
        "user": "alice",
        "output": None,
        "yes": False,
        "unnamed": False,
    }
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


def _delete(user="alice", yes=True):
    return data_command(_ns(data_command="delete", user=user, yes=yes))


class TestExport:
    def test_covers_every_day(self, days, tmp_path):
        out = tmp_path / "dump.json"
        assert data_command(_ns(output=str(out))) == 0
        body = json.loads(out.read_text())
        assert body["user_id"] == "alice"
        assert body["conversation_count"] == len(DAYS)
        said = [c["turns"][0]["content"] for c in body["conversations"]]
        assert said == ["words of alice"] * len(DAYS)

    def test_writes_to_stdout_when_no_output(self, days, capsys):
        assert data_command(_ns()) == 0
        body = json.loads(capsys.readouterr().out)
        assert body["conversation_count"] == len(DAYS)

    def test_makes_no_folder(self, workdir, capsys):
        assert data_command(_ns()) == 0
        assert list(workdir.iterdir()) == []

    def test_includes_the_memories(self, workdir, memory, capsys):
        assert data_command(_ns()) == 0
        body = json.loads(capsys.readouterr().out)
        texts = [m["text"] for m in body["memories"]]
        assert texts == ["likes tea", "lives in Paris"]

    def test_fails_when_a_day_cannot_be_read(self, days, capsys):
        broken = days / YESTERDAY / "conversations.db"
        broken.write_bytes(b"no database at all" * 100)
        assert data_command(_ns()) == 1
        captured = capsys.readouterr()
        body = json.loads(captured.out)
        assert body["conversation_count"] == len(DAYS) - 1
        assert "not complete" in captured.err
        assert YESTERDAY in captured.err


class TestDelete:
    def test_refuses_without_yes(self, days, capsys):
        before = _snapshot(days)
        assert _delete(yes=False) == 1
        assert _snapshot(days) == before
        assert capsys.readouterr().err == (
            "Refusing to delete 3 conversations, 0 memories, 0 saved "
            "answers and 0 files for user_id='alice' without --yes\n"
        )

    def test_covers_every_day(self, days, capsys):
        assert _delete() == 0
        for day in DAYS:
            store = days / day / "conversations.db"
            assert _count(store, "alice") == 0
            assert _count(store, "bob") == 1
        assert "Deleted 3 conversations" in capsys.readouterr().err

    def test_leaves_no_words_in_the_files(self, days):
        assert _delete() == 0
        for day in DAYS:
            content = b"".join(_snapshot(days / day).values())
            assert b"words of alice" not in content
            assert b"words of bob" in content

    def test_touches_nothing_else(self, days):
        others = ("stray.txt", "2024-01-02")
        folders = ("2024-01-01", "2024-99-99", "backup")
        files = {n: (days / n).read_bytes() for n in others}
        trees = {n: _snapshot(days / n) for n in folders}
        assert _delete() == 0
        assert files == {n: (days / n).read_bytes() for n in others}
        assert trees == {n: _snapshot(days / n) for n in folders}

    def test_no_user_is_noop(self, days, capsys):
        before = _snapshot(days)
        assert _delete(user="ghost") == 0
        assert _snapshot(days) == before
        assert "No data found" in capsys.readouterr().err

    def test_forgets_memories_without_conversations(
        self, workdir, memory, capsys
    ):
        assert _delete() == 0
        assert memory.kept == {}
        assert "0 conversations, 2 mem" in capsys.readouterr().err


class TestDeleteStaysInside:
    """A link out of the data folder is named, never followed."""

    def _refused(self, outside, name, capsys):
        before = _snapshot(outside)
        assert _delete() == 1
        assert _snapshot(outside) == before
        err = capsys.readouterr().err
        assert name in err
        assert "symbolic link" in err
        assert "Deleted" not in err

    def test_linked_folder(self, days, tmp_path, capsys):
        outside = tmp_path / "outside"
        _write(outside / "conversations.db", "alice")
        (days / "2025-05-05").symlink_to(outside)
        self._refused(outside, "2025-05-05", capsys)
        assert _count(days / TODAY / "conversations.db", "alice") == 0

    def test_linked_store(self, days, tmp_path, capsys):
        outside = tmp_path / "outside"
        _write(outside / "conversations.db", "alice")
        (days / "2025-05-05").mkdir()
        (days / "2025-05-05" / "conversations.db").symlink_to(
            outside / "conversations.db"
        )
        self._refused(outside, "2025-05-05", capsys)

    def test_linked_write_ahead_log(self, days, tmp_path, capsys):
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "precious").write_bytes(b"precious")
        Path(f"{days / TODAY / 'conversations.db'}-wal").symlink_to(
            outside / "precious"
        )
        self._refused(outside, TODAY, capsys)

    def test_link_to_a_folder_without_a_store(self, days, tmp_path):
        (tmp_path / "photos").mkdir()
        (days / "2025-05-05").symlink_to(tmp_path / "photos")
        assert _delete() == 0


class TestDeleteFails:
    """What stays is named, and the status says so."""

    def _unfinished(self, capsys, name):
        assert _delete() == 1
        err = capsys.readouterr().err
        assert "Not finished" in err
        assert name in err
        assert "Deleted" not in err

    def test_one_store_refuses(self, days, capsys):
        held = days / YESTERDAY / "conversations.db"
        with closing(sqlite3.connect(held)) as conn:
            conn.execute(
                "CREATE TRIGGER held BEFORE DELETE ON conversations "
                "BEGIN SELECT RAISE(ABORT, 'held'); END"
            )
        self._unfinished(capsys, YESTERDAY)
        assert _count(held, "alice") == 1
        for day in (TODAY, LONG_AGO):
            assert _count(days / day / "conversations.db", "alice") == 0

    def test_a_reader_keeps_the_log(self, days, capsys, monkeypatch):
        connect = sqlite3.connect
        store = days / YESTERDAY / "conversations.db"
        with closing(connect(store)) as reader:
            reader.execute("BEGIN")
            reader.execute("SELECT * FROM turns").fetchall()
            monkeypatch.setattr(
                sqlite3,
                "connect",
                lambda *a, **k: connect(*a, **{**k, "timeout": 0.1}),
            )
            self._unfinished(capsys, YESTERDAY)

    def test_store_of_another_program(self, days, capsys):
        foreign = days / "2025-05-05" / "conversations.db"
        foreign.parent.mkdir()
        with closing(sqlite3.connect(foreign)) as conn:
            conn.execute("CREATE TABLE conversations (user_id TEXT)")
            conn.execute("INSERT INTO conversations VALUES ('alice')")
            conn.commit()
        before = _snapshot(foreign.parent)
        self._unfinished(capsys, "2025-05-05")
        assert _snapshot(foreign.parent) == before

    def test_store_is_a_folder(self, days, capsys):
        (days / "2025-05-05" / "conversations.db").mkdir(parents=True)
        self._unfinished(capsys, "2025-05-05")

    def test_memories_cannot_be_deleted(self, days, memory, capsys):
        memory.delete.side_effect = RuntimeError("upstream")
        self._unfinished(capsys, "long-term memory")

    def test_a_memory_stays(self, days, memory, capsys):
        memory.delete.side_effect = None
        self._unfinished(capsys, "long-term memory")

    def test_a_memory_without_an_id(self, days, memory, capsys):
        memory.get_all.side_effect = lambda **_: [{"memory": "tea"}]
        self._unfinished(capsys, "long-term memory")

    def test_memories_cannot_be_read(self, days, memory, capsys):
        memory.get_all.side_effect = RuntimeError("upstream")
        self._unfinished(capsys, "long-term memory")

    def test_memory_is_on_but_missing(self, days, capsys, monkeypatch):
        monkeypatch.setenv("AKANDE_MEMORY", "1")
        monkeypatch.setattr(
            "akande.memory._mem0_available", lambda: False
        )
        self._unfinished(capsys, "long-term memory")


def test_empty_database_is_no_store(workdir):
    (workdir / TODAY).mkdir()
    (workdir / TODAY / "conversations.db").touch()
    assert _delete() == 0
    assert os.path.getsize(f"{TODAY}/conversations.db") == 0


class TestUnknownSubcommand:
    def test_returns_usage_exit_code(self):
        rc = data_command(_ns(data_command="bogus"))
        assert rc == 2
