"""Tests for the database layer."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from quickmark import db


@pytest.fixture()
def conn(tmp_path: Path) -> sqlite3.Connection:
    """Provide a connection backed by a temp file."""
    db_path = tmp_path / "test.db"
    with db.connect(db_path) as c:
        db.init_db(c)
        yield c


def test_add_and_get(conn: sqlite3.Connection) -> None:
    bm_id = db.add_bookmark(conn, "https://example.com", title="Example", description="A test site", note="my note", tags=["dev", "tools"])
    assert bm_id > 0
    bm = db.get_bookmark(conn, bm_id)
    assert bm is not None
    assert bm["url"] == "https://example.com"
    assert bm["title"] == "Example"
    assert bm["note"] == "my note"
    assert sorted(bm["tags"]) == ["dev", "tools"]


def test_list_bookmarks(conn: sqlite3.Connection) -> None:
    db.add_bookmark(conn, "https://a.com", title="A")
    db.add_bookmark(conn, "https://b.com", title="B", tags=["web"])
    db.add_bookmark(conn, "https://c.com", title="C", tags=["web"])
    all_bm = db.list_bookmarks(conn)
    assert len(all_bm) == 3
    web_bm = db.list_bookmarks(conn, tag="web")
    assert len(web_bm) == 2


def test_search(conn: sqlite3.Connection) -> None:
    db.add_bookmark(conn, "https://python.org", title="Python", description="Programming language")
    db.add_bookmark(conn, "https://rust-lang.org", title="Rust", description="Systems language")
    results = db.search_bookmarks(conn, "programming")
    assert len(results) == 1
    assert results[0]["title"] == "Python"


def test_search_by_note(conn: sqlite3.Connection) -> None:
    db.add_bookmark(conn, "https://a.com", title="A", note="important for work")
    db.add_bookmark(conn, "https://b.com", title="B", note="personal project")
    results = db.search_bookmarks(conn, "work")
    assert len(results) == 1


def test_update(conn: sqlite3.Connection) -> None:
    bm_id = db.add_bookmark(conn, "https://old.com", title="Old", tags=["old"])
    ok = db.update_bookmark(conn, bm_id, url="https://new.com", title="New", tags=["new"])
    assert ok is True
    bm = db.get_bookmark(conn, bm_id)
    assert bm["url"] == "https://new.com"
    assert bm["title"] == "New"
    assert bm["tags"] == ["new"]


def test_delete(conn: sqlite3.Connection) -> None:
    bm_id = db.add_bookmark(conn, "https://delete.me", title="Delete me")
    assert db.delete_bookmark(conn, bm_id) is True
    assert db.get_bookmark(conn, bm_id) is None


def test_tags(conn: sqlite3.Connection) -> None:
    db.add_bookmark(conn, "https://a.com", tags=["python", "tools"])
    db.add_bookmark(conn, "https://b.com", tags=["python", "web"])
    tag_list = db.all_tags(conn)
    names = [t["name"] for t in tag_list]
    assert "python" in names
    assert "tools" in names
    assert "web" in names


def test_count(conn: sqlite3.Connection) -> None:
    assert db.count_bookmarks(conn) == 0
    db.add_bookmark(conn, "https://a.com")
    db.add_bookmark(conn, "https://b.com")
    assert db.count_bookmarks(conn) == 2


def test_recent(conn: sqlite3.Connection) -> None:
    db.add_bookmark(conn, "https://a.com", title="A")
    db.add_bookmark(conn, "https://b.com", title="B")
    db.add_bookmark(conn, "https://c.com", title="C")
    recent = db.recent_bookmarks(conn, limit=2)
    assert len(recent) == 2
    assert recent[0]["title"] == "C"


def test_find_by_url(conn: sqlite3.Connection) -> None:
    db.add_bookmark(conn, "https://dup.com", title="First")
    db.add_bookmark(conn, "https://dup.com", title="Second")
    db.add_bookmark(conn, "https://unique.com", title="Unique")
    results = db.find_by_url(conn, "https://dup.com")
    assert len(results) == 2


def test_duplicates(conn: sqlite3.Connection) -> None:
    db.add_bookmark(conn, "https://a.com", title="A1")
    db.add_bookmark(conn, "https://a.com", title="A2")
    db.add_bookmark(conn, "https://b.com", title="B")
    dupes = db.find_duplicates(conn)
    assert len(dupes) == 1
    assert dupes[0]["url"] == "https://a.com"
    assert dupes[0]["count"] == 2


def test_remove_duplicates(conn: sqlite3.Connection) -> None:
    db.add_bookmark(conn, "https://a.com", title="First")
    db.add_bookmark(conn, "https://a.com", title="Second")
    db.add_bookmark(conn, "https://b.com", title="B")
    removed = db.remove_duplicates(conn)
    assert removed == 1
    assert db.count_bookmarks(conn) == 2


def test_export_import(conn: sqlite3.Connection) -> None:
    db.add_bookmark(conn, "https://a.com", title="A", tags=["x"])
    db.add_bookmark(conn, "https://b.com", title="B", tags=["y"])
    exported = db.export_all(conn)
    assert len(exported) == 2
    count = db.import_bookmarks(conn, exported)
    assert count == 2
    assert db.count_bookmarks(conn) == 4


def test_update_nonexistent(conn: sqlite3.Connection) -> None:
    assert db.update_bookmark(conn, 999, title="Nope") is False


def test_delete_nonexistent(conn: sqlite3.Connection) -> None:
    assert db.delete_bookmark(conn, 999) is False
