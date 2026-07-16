"""SQLite database layer with FTS5 full-text search."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator

DB_FILE = "quickmark.db"


def get_db_path(custom: str | None = None) -> Path:
    """Return the database file path."""
    if custom:
        return Path(custom)
    return Path.home() / ".quickmark" / DB_FILE


def _ensure_dir(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


@contextmanager
def connect(db_path: Path | None = None) -> Generator[sqlite3.Connection, None, None]:
    """Context manager for a database connection."""
    path = db_path or get_db_path()
    _ensure_dir(path)
    conn = sqlite3.connect(str(path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
    finally:
        conn.close()


def init_db(conn: sqlite3.Connection) -> None:
    """Create tables and FTS5 virtual table if they don't exist."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS bookmarks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            url         TEXT    NOT NULL,
            title       TEXT    NOT NULL DEFAULT '',
            description TEXT    NOT NULL DEFAULT '',
            note        TEXT    NOT NULL DEFAULT '',
            created_at  TEXT    NOT NULL,
            updated_at  TEXT    NOT NULL
        );

        CREATE TABLE IF NOT EXISTS tags (
            id   INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT    NOT NULL UNIQUE
        );

        CREATE TABLE IF NOT EXISTS bookmark_tags (
            bookmark_id INTEGER NOT NULL REFERENCES bookmarks(id) ON DELETE CASCADE,
            tag_id      INTEGER NOT NULL REFERENCES tags(id)      ON DELETE CASCADE,
            PRIMARY KEY (bookmark_id, tag_id)
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS bookmarks_fts USING fts5(
            title, description, url, note,
            content='bookmarks',
            content_rowid='id'
        );

        CREATE TRIGGER IF NOT EXISTS bookmarks_after_insert AFTER INSERT ON bookmarks BEGIN
            INSERT INTO bookmarks_fts(rowid, title, description, url, note)
            VALUES (new.id, new.title, new.description, new.url, new.note);
        END;

        CREATE TRIGGER IF NOT EXISTS bookmarks_after_delete AFTER DELETE ON bookmarks BEGIN
            INSERT INTO bookmarks_fts(bookmarks_fts, rowid, title, description, url, note)
            VALUES ('delete', old.id, old.title, old.description, old.url, old.note);
        END;

        CREATE TRIGGER IF NOT EXISTS bookmarks_after_update AFTER UPDATE ON bookmarks BEGIN
            INSERT INTO bookmarks_fts(bookmarks_fts, rowid, title, description, url, note)
            VALUES ('delete', old.id, old.title, old.description, old.url, old.note);
            INSERT INTO bookmarks_fts(rowid, title, description, url, note)
            VALUES (new.id, new.title, new.description, new.url, new.note);
        END;
    """)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── CRUD ──────────────────────────────────────────────────────────────────

def add_bookmark(
    conn: sqlite3.Connection,
    url: str,
    title: str = "",
    description: str = "",
    note: str = "",
    tags: list[str] | None = None,
) -> int:
    """Insert a bookmark and return its id."""
    now = _now()
    cur = conn.execute(
        "INSERT INTO bookmarks (url, title, description, note, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
        (url, title, description, note, now, now),
    )
    bm_id = cur.lastrowid
    if tags:
        _link_tags(conn, bm_id, tags)
    return bm_id


def update_bookmark(
    conn: sqlite3.Connection,
    bm_id: int,
    url: str | None = None,
    title: str | None = None,
    description: str | None = None,
    note: str | None = None,
    tags: list[str] | None = None,
) -> bool:
    """Update fields of an existing bookmark. Returns True if found."""
    row = conn.execute("SELECT * FROM bookmarks WHERE id = ?", (bm_id,)).fetchone()
    if not row:
        return False
    updates, params = [], []
    if url is not None:
        updates.append("url = ?")
        params.append(url)
    if title is not None:
        updates.append("title = ?")
        params.append(title)
    if description is not None:
        updates.append("description = ?")
        params.append(description)
    if note is not None:
        updates.append("note = ?")
        params.append(note)
    if updates:
        updates.append("updated_at = ?")
        params.append(_now())
        params.append(bm_id)
        conn.execute(f"UPDATE bookmarks SET {', '.join(updates)} WHERE id = ?", params)
    if tags is not None:
        conn.execute("DELETE FROM bookmark_tags WHERE bookmark_id = ?", (bm_id,))
        _link_tags(conn, bm_id, tags)
    return True


def delete_bookmark(conn: sqlite3.Connection, bm_id: int) -> bool:
    """Delete a bookmark by id. Returns True if deleted."""
    cur = conn.execute("DELETE FROM bookmarks WHERE id = ?", (bm_id,))
    return cur.rowcount > 0


def get_bookmark(conn: sqlite3.Connection, bm_id: int) -> dict | None:
    """Fetch a single bookmark with its tags."""
    row = conn.execute("SELECT * FROM bookmarks WHERE id = ?", (bm_id,)).fetchone()
    if not row:
        return None
    bm = dict(row)
    bm["tags"] = _tags_for(conn, bm_id)
    return bm


def list_bookmarks(
    conn: sqlite3.Connection,
    tag: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    """List bookmarks, optionally filtered by tag."""
    if tag:
        rows = conn.execute(
            """
            SELECT b.* FROM bookmarks b
            JOIN bookmark_tags bt ON b.id = bt.bookmark_id
            JOIN tags t ON bt.tag_id = t.id
            WHERE t.name = ?
            ORDER BY b.created_at DESC LIMIT ? OFFSET ?
            """,
            (tag, limit, offset),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM bookmarks ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    return [_enrich(conn, r) for r in rows]


def recent_bookmarks(conn: sqlite3.Connection, limit: int = 10) -> list[dict]:
    """Get most recently added bookmarks."""
    rows = conn.execute(
        "SELECT * FROM bookmarks ORDER BY created_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [_enrich(conn, r) for r in rows]


def search_bookmarks(conn: sqlite3.Connection, query: str, limit: int = 20) -> list[dict]:
    """Full-text search across title, description, url, and note."""
    rows = conn.execute(
        """
        SELECT b.* FROM bookmarks b
        JOIN bookmarks_fts fts ON b.id = fts.rowid
        WHERE bookmarks_fts MATCH ?
        ORDER BY rank
        LIMIT ?
        """,
        (query, limit),
    ).fetchall()
    return [_enrich(conn, r) for r in rows]


def find_duplicates(conn: sqlite3.Connection) -> list[dict]:
    """Find duplicate URLs in the database."""
    rows = conn.execute(
        """
        SELECT url, GROUP_CONCAT(id) as ids, COUNT(*) as count
        FROM bookmarks
        GROUP BY url
        HAVING count > 1
        ORDER BY count DESC
        """
    ).fetchall()
    results = []
    for r in rows:
        ids = [int(x) for x in r["ids"].split(",")]
        results.append({"url": r["url"], "ids": ids, "count": r["count"]})
    return results


def remove_duplicates(conn: sqlite3.Connection) -> int:
    """Remove duplicate bookmarks, keeping the oldest one. Returns count removed."""
    dupes = find_duplicates(conn)
    removed = 0
    for dupe in dupes:
        keep_id = min(dupe["ids"])
        for bm_id in dupe["ids"]:
            if bm_id != keep_id:
                delete_bookmark(conn, bm_id)
                removed += 1
    return removed


def find_by_url(conn: sqlite3.Connection, url: str) -> list[dict]:
    """Find bookmarks matching an exact URL."""
    rows = conn.execute(
        "SELECT * FROM bookmarks WHERE url = ? ORDER BY created_at",
        (url,),
    ).fetchall()
    return [_enrich(conn, r) for r in rows]


def count_bookmarks(conn: sqlite3.Connection) -> int:
    """Return total bookmark count."""
    return conn.execute("SELECT COUNT(*) FROM bookmarks").fetchone()[0]


def all_tags(conn: sqlite3.Connection) -> list[dict]:
    """Return all tags with their usage count."""
    rows = conn.execute(
        """
        SELECT t.name, COUNT(bt.bookmark_id) as count
        FROM tags t
        LEFT JOIN bookmark_tags bt ON t.id = bt.tag_id
        GROUP BY t.id
        ORDER BY count DESC, t.name
        """
    ).fetchall()
    return [dict(r) for r in rows]


def export_all(conn: sqlite3.Connection) -> list[dict]:
    """Export all bookmarks with tags as a list of dicts."""
    return list_bookmarks(conn, limit=100_000)


def import_bookmarks(conn: sqlite3.Connection, items: list[dict]) -> int:
    """Import a list of bookmark dicts. Returns count imported."""
    count = 0
    for item in items:
        url = item.get("url", "")
        if not url:
            continue
        add_bookmark(
            conn,
            url=url,
            title=item.get("title", ""),
            description=item.get("description", ""),
            note=item.get("note", ""),
            tags=item.get("tags", []),
        )
        count += 1
    return count


# ── helpers ───────────────────────────────────────────────────────────────

def _link_tags(conn: sqlite3.Connection, bm_id: int, tag_names: list[str]) -> None:
    for name in tag_names:
        name = name.strip().lower()
        if not name:
            continue
        conn.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (name,))
        tag_id = conn.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()["id"]
        conn.execute(
            "INSERT OR IGNORE INTO bookmark_tags (bookmark_id, tag_id) VALUES (?, ?)",
            (bm_id, tag_id),
        )


def _tags_for(conn: sqlite3.Connection, bm_id: int) -> list[str]:
    rows = conn.execute(
        """
        SELECT t.name FROM tags t
        JOIN bookmark_tags bt ON t.id = bt.tag_id
        WHERE bt.bookmark_id = ?
        ORDER BY t.name
        """,
        (bm_id,),
    ).fetchall()
    return [r["name"] for r in rows]


def _enrich(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    """Convert a row to dict and attach tags."""
    bm = dict(row)
    bm["tags"] = _tags_for(conn, bm["id"])
    return bm
