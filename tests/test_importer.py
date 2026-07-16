"""Tests for import/export."""

from __future__ import annotations

import json
from pathlib import Path

from quickmark.importer import export_csv, export_html, export_json, import_csv, import_html, import_json


def test_json_roundtrip(tmp_path: Path) -> None:
    items = [
        {"url": "https://a.com", "title": "A", "description": "test", "note": "mynote", "tags": ["x", "y"]},
        {"url": "https://b.com", "title": "B", "description": "", "note": "", "tags": []},
    ]
    path = tmp_path / "export.json"
    export_json(items, path)
    imported = import_json(path)
    assert len(imported) == 2
    assert imported[0]["url"] == "https://a.com"
    assert imported[0]["tags"] == ["x", "y"]
    assert imported[0]["note"] == "mynote"


def test_html_export(tmp_path: Path) -> None:
    items = [
        {"url": "https://a.com", "title": "A", "description": "desc", "tags": ["dev"]},
    ]
    path = tmp_path / "export.html"
    export_html(items, path)
    content = path.read_text()
    assert "https://a.com" in content
    assert "A" in content
    assert "dev" in content


def test_html_import(tmp_path: Path) -> None:
    html = """<!DOCTYPE NETSCAPE-Bookmark-file-1>
<DL><p>
    <DT><A HREF="https://example.com" TAGS="web,dev">Example</A>
    <DD>An example site
</DL><p>"""
    path = tmp_path / "bookmarks.html"
    path.write_text(html)
    imported = import_html(path)
    assert len(imported) == 1
    assert imported[0]["url"] == "https://example.com"
    assert imported[0]["title"] == "Example"
    assert "web" in imported[0]["tags"]


def test_json_with_dict_wrapper(tmp_path: Path) -> None:
    data = {"bookmarks": [{"url": "https://x.com", "title": "X"}]}
    path = tmp_path / "wrapped.json"
    path.write_text(json.dumps(data))
    imported = import_json(path)
    assert len(imported) == 1


def test_csv_roundtrip(tmp_path: Path) -> None:
    items = [
        {"url": "https://a.com", "title": "A", "description": "desc", "note": "note1", "tags": ["dev", "tools"]},
        {"url": "https://b.com", "title": "B", "description": "", "note": "", "tags": []},
    ]
    path = tmp_path / "export.csv"
    export_csv(items, path)
    imported = import_csv(path)
    assert len(imported) == 2
    assert imported[0]["url"] == "https://a.com"
    assert imported[0]["note"] == "note1"
    assert imported[0]["tags"] == ["dev", "tools"]
    assert imported[1]["tags"] == []
