# SPDX-FileCopyrightText: 2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT
"""``akande data delete`` and what names no user.

Alice and Bob are invented. Nothing here reaches a provider or Mem0.
"""

import argparse
import sqlite3
from contextlib import closing
from datetime import timedelta

import pytest

from akande.cache import SQLiteCache
from akande.cli import data as data_cli
from akande.cli.data import data_command
from akande.conversation import ConversationStore
from akande.db import CACHE_DB_NAME, ConversationDB
from akande.memory import MemoryStore

ALONE = "2025-02-03"
SHARED = "2025-02-04"
NOBODY = "2025-02-05"
ENDINGS = ("pdf", "pdf.audit.json", "csv", "mp3", "wav", "log")


def _outputs(day):
    return [f"{day}-09-30-00-Akande.{end}" for end in ENDINGS]


def _fill(folder, *users):
    """Write into ``folder`` what akande leaves there in a day."""
    folder.mkdir()
    with closing(ConversationDB(str(folder / "conversations.db"))) as d:
        for user in users:
            ConversationStore(db=d).create(user_id=user, title="tea")
    for name in _outputs(folder.name):
        (folder / name).write_text("words of somebody")
    cache = SQLiteCache(
        str(folder / CACHE_DB_NAME), expiration=timedelta(days=7)
    )
    cache.set("hash", "answer for somebody")
    cache.close()


def _names(folder):
    return {path.name for path in folder.iterdir()}


@pytest.fixture
def work(tmp_path, monkeypatch):
    monkeypatch.setenv("AKANDE_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("AKANDE_MEMORY", raising=False)
    root = tmp_path / "work"
    root.mkdir()
    monkeypatch.chdir(root)
    return root


@pytest.fixture
def days(work):
    _fill(work / ALONE, "alice")
    _fill(work / SHARED, "alice", "bob")
    _fill(work / NOBODY)
    (work / ALONE / "my-notes.pdf").write_text("not akande's")
    return work


class _Mem0:
    """A stand-in that keeps a history the way Mem0 0.1 does."""

    def __init__(self, path, memories):
        self.db = self
        self.connection = sqlite3.connect(path)
        self.connection.execute(
            "CREATE TABLE history (memory_id TEXT, old_memory TEXT, "
            "new_memory TEXT, event TEXT, is_deleted INTEGER)"
        )
        self.memories = {}
        for ident, (user, text) in memories.items():
            self.memories[ident] = (user, text)
            self._note(ident, None, text, "ADD", 0)

    def _note(self, *row):
        with self.connection:
            self.connection.execute(
                "INSERT INTO history VALUES (?, ?, ?, ?, ?)", row
            )

    def get_all(self, user_id, limit):
        return {
            "results": [
                {"id": ident, "memory": text}
                for ident, (user, text) in self.memories.items()
                if user == user_id
            ][:limit]
        }

    def delete(self, ident):
        _, text = self.memories.pop(ident)
        self._note(ident, text, None, "DELETE", 1)


@pytest.fixture
def mem0(work, monkeypatch, tmp_path):
    client = _Mem0(
        tmp_path / "history.db",
        {
            "m1": ("alice", "alice likes green tea"),
            "m2": ("bob", "bob likes black coffee"),
        },
    )
    monkeypatch.setattr(
        data_cli,
        "MemoryStore",
        lambda user_id: MemoryStore(user_id=user_id, client=client),
    )
    yield client
    client.connection.close()


def _delete(user="alice", yes=True, unnamed=False):
    return data_command(
        argparse.Namespace(
            data_command="delete", user=user, yes=yes, unnamed=unnamed
        )
    )


class TestFiles:
    def test_day_of_one_person_loses_its_files(self, days, capsys):
        _delete()
        assert _names(days / ALONE) == {
            "conversations.db",
            CACHE_DB_NAME,
            "my-notes.pdf",
        }
        said = capsys.readouterr().err
        for name in _outputs(ALONE):
            assert f"  {ALONE}/{name}\n" in said

    @pytest.mark.parametrize("day", [SHARED, NOBODY])
    def test_files_of_an_unclear_day_stay_and_are_named(
        self, day, days, capsys
    ):
        before = _names(days / day)
        assert _delete() == 1
        assert _names(days / day) == before
        kept = capsys.readouterr().err.split("Kept, because")[1]
        for name in _outputs(day):
            assert f"  {day}/{name}\n" in kept
        assert ALONE not in kept
        assert "--unnamed" in kept

    def test_unnamed_deletes_the_files_of_every_day(self, days, capsys):
        assert _delete(unnamed=True) == 0
        for day in (ALONE, SHARED, NOBODY):
            assert not _names(days / day) & set(_outputs(day))
        assert (days / ALONE / "my-notes.pdf").exists()
        assert "and 18 files" in capsys.readouterr().err

    def test_without_yes_nothing_changes(self, days, capsys):
        before = {day: _names(days / day) for day in (ALONE, SHARED)}
        assert _delete(yes=False, unnamed=True) == 1
        for day, names in before.items():
            assert _names(days / day) == names
        said = capsys.readouterr().err
        assert "Refusing to delete 2 conversations, 0 mem" in said
        assert "3 saved answers and 18 files" in said

    def test_file_that_cannot_go_is_named(
        self, days, capsys, monkeypatch
    ):
        stuck = _outputs(ALONE)[0]
        unlink = type(days).unlink

        def refuse(path, *args, **kwargs):
            if path.name == stuck:
                raise PermissionError(13, "Permission denied")
            unlink(path, *args, **kwargs)

        monkeypatch.setattr(type(days), "unlink", refuse)
        assert _delete(unnamed=True) == 1
        said = capsys.readouterr().err
        assert "Not finished: removed 2 conversations" in said
        assert f"  {ALONE}/{stuck}: Permission denied\n" in said
        assert "and 17 files" in said


class TestLinksAreNotFollowed:
    def test_linked_day_folder_stays_whole(
        self, work, tmp_path, capsys
    ):
        outside = tmp_path / ALONE
        _fill(outside, "alice")
        before = _names(outside)
        (work / ALONE).symlink_to(outside)
        assert _delete(unnamed=True) == 1
        assert _names(outside) == before
        said = capsys.readouterr().err
        assert f"{ALONE}: the folder is a symbolic link" in said
        assert "Not finished: removed 0 conversations" in said

    def test_linked_file_stays_whole(self, days, tmp_path, capsys):
        target = tmp_path / "precious.pdf"
        target.write_text("precious")
        link = days / ALONE / f"{ALONE}-10-00-00-Akande.pdf"
        link.symlink_to(target)
        assert _delete(unnamed=True) == 1
        assert target.read_text() == "precious"
        assert link.is_symlink()
        assert (
            f"{link.name}: a symbolic link" in capsys.readouterr().err
        )

    def test_linked_cache_stays_whole(self, days, tmp_path, capsys):
        cache = days / ALONE / CACHE_DB_NAME
        outside = tmp_path / "outside.db"
        cache.rename(outside)
        cache.symlink_to(outside)
        before = outside.read_bytes()
        assert _delete(unnamed=True) == 1
        assert outside.read_bytes() == before
        assert "a symbolic link" in capsys.readouterr().err

    def test_folder_with_the_name_of_a_file_stays(self, days, capsys):
        odd = days / ALONE / f"{ALONE}-10-00-00-Akande.pdf"
        odd.mkdir()
        assert _delete(unnamed=True) == 1
        assert odd.is_dir()
        assert "not a regular file" in capsys.readouterr().err

    def test_dangling_link_holds_nothing(self, work, tmp_path):
        (work / ALONE).symlink_to(tmp_path / "gone")
        assert _delete() == 0


class TestSavedAnswers:
    def test_answers_of_every_day_go(self, days, capsys):
        _delete()
        for day in (ALONE, SHARED, NOBODY):
            content = (days / day / CACHE_DB_NAME).read_bytes()
            assert b"answer for somebody" not in content
        assert "3 saved answers" in capsys.readouterr().err

    def test_akande_can_save_answers_afterwards(self, days):
        _delete()
        cache = SQLiteCache(str(days / ALONE / CACHE_DB_NAME))
        cache.set("hash", "new answer")
        assert cache.get("hash") == "new answer"
        cache.close()

    def test_database_of_another_program_stays(self, days, capsys):
        foreign = days / ALONE / CACHE_DB_NAME
        foreign.unlink()
        with closing(sqlite3.connect(foreign)) as conn:
            conn.execute("CREATE TABLE cache (recipe TEXT)")
        before = foreign.read_bytes()
        assert _delete(unnamed=True) == 1
        assert foreign.read_bytes() == before
        assert "not a store of akande" in capsys.readouterr().err

    def test_answers_that_cannot_go_are_named(self, days, capsys):
        with closing(
            sqlite3.connect(days / ALONE / CACHE_DB_NAME)
        ) as conn:
            conn.execute(
                "CREATE TRIGGER held BEFORE DELETE ON cache "
                "BEGIN SELECT RAISE(ABORT, 'held'); END"
            )
        assert _delete(unnamed=True) == 1
        said = capsys.readouterr().err
        assert f"{ALONE}/{CACHE_DB_NAME}: held" in said
        assert "2 saved answers" in said


class TestHistoryOfMem0:
    def test_words_of_the_person_leave_the_history(
        self, mem0, tmp_path, capsys
    ):
        assert _delete() == 0
        content = (tmp_path / "history.db").read_bytes()
        assert b"alice likes green tea" not in content
        assert b"bob likes black coffee" in content
        assert set(mem0.memories) == {"m2"}
        assert "1 memories" in capsys.readouterr().err

    def test_memories_deleted_earlier_are_named(self, mem0, capsys):
        mem0.delete("m2")
        assert _delete() == 1
        said = capsys.readouterr().err
        assert "the history of 1 memories deleted earlier" in said
        assert "1 memories, 0 saved" in said

    def test_unnamed_clears_the_memories_deleted_earlier(
        self, mem0, tmp_path
    ):
        mem0.delete("m2")
        assert _delete(unnamed=True) == 0
        content = (tmp_path / "history.db").read_bytes()
        assert b"bob likes black coffee" not in content

    def test_history_out_of_reach_is_named(self, mem0, capsys):
        history, mem0.connection = mem0.connection, None
        mem0.delete = mem0.memories.pop
        assert _delete() == 1
        mem0.connection = history
        said = capsys.readouterr().err
        assert "the history of deleted memories stays" in said
        assert "Not finished: removed 0 conversations, 1 mem" in said

    @pytest.mark.parametrize("unnamed", [False, True])
    def test_history_that_refuses_is_named(self, unnamed, mem0, capsys):
        mem0.delete("m2")
        mem0.connection.execute(
            "CREATE TRIGGER held BEFORE DELETE ON history "
            "BEGIN SELECT RAISE(ABORT, 'held'); END"
        )
        assert _delete(user="carol", unnamed=unnamed) == 1
        said = capsys.readouterr().err
        assert ("cannot be cleared (held)" in said) is unnamed

    def test_history_without_a_table_is_named(self, mem0, capsys):
        mem0.connection.execute("DROP TABLE history")
        assert _delete(user="carol") == 1
        assert "history cannot be read" in capsys.readouterr().err
