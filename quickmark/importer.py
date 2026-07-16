"""Import / export bookmarks in JSON, HTML, and CSV formats."""

from __future__ import annotations

import csv
import io
import json
import re
from html.parser import HTMLParser
from pathlib import Path


def export_json(bookmarks: list[dict], path: str | Path) -> None:
    """Export bookmarks to a JSON file."""
    Path(path).write_text(json.dumps(bookmarks, indent=2, ensure_ascii=False), encoding="utf-8")


def import_json(path: str | Path) -> list[dict]:
    """Import bookmarks from a JSON file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("bookmarks", [])
    return data


def export_html(bookmarks: list[dict], path: str | Path) -> None:
    """Export bookmarks in Netscape Bookmark HTML format (Chrome/Firefox compatible)."""
    lines = [
        "<!DOCTYPE NETSCAPE-Bookmark-file-1>",
        '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">',
        "<TITLE>QuickMark Export</TITLE>",
        "<H1>QuickMark Bookmarks</H1>",
        "<DL><p>",
    ]
    for bm in bookmarks:
        tags = ",".join(bm.get("tags", []))
        add_date = bm.get("created_at", "")
        title = bm.get("title", bm.get("url", ""))
        url = bm.get("url", "")
        tag_attr = f' TAGS="{tags}"' if tags else ""
        lines.append(f'    <DT><A HREF="{url}" ADD_DATE="{add_date}"{tag_attr}>{title}</A>')
        desc = bm.get("description", "")
        if desc:
            lines.append(f"    <DD>{desc}")
    lines.append("</DL><p>")
    Path(path).write_text("\n".join(lines), encoding="utf-8")


class _BookmarkHTMLParser(HTMLParser):
    """Parse Netscape bookmark HTML files."""

    def __init__(self) -> None:
        super().__init__()
        self.bookmarks: list[dict] = []
        self._current: dict | None = None
        self._in_a = False
        self._capture_dd = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            attr_dict = dict(attrs)
            url = attr_dict.get("href", "")
            if url:
                self._current = {
                    "url": url,
                    "title": "",
                    "description": "",
                    "tags": [],
                }
                raw_tags = attr_dict.get("tags", "")
                if raw_tags:
                    self._current["tags"] = [t.strip().lower() for t in raw_tags.split(",") if t.strip()]
                self._in_a = True
        elif tag.lower() == "dd":
            self._capture_dd = True

    def handle_data(self, data: str) -> None:
        if self._in_a and self._current is not None:
            self._current["title"] += data
        elif self._capture_dd and self._current is not None:
            self._current["description"] += data

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._current is not None:
            self._current["title"] = self._current["title"].strip()
            self.bookmarks.append(self._current)
            self._current = None
            self._in_a = False
        if tag.lower() == "dd":
            if self._current is not None:
                self._current["description"] = self._current["description"].strip()
            self._capture_dd = False


def import_html(path: str | Path) -> list[dict]:
    """Import bookmarks from a Netscape HTML bookmark file."""
    parser = _BookmarkHTMLParser()
    parser.feed(Path(path).read_text(encoding="utf-8"))
    return parser.bookmarks


def export_csv(bookmarks: list[dict], path: str | Path) -> None:
    """Export bookmarks to a CSV file."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["url", "title", "description", "note", "tags", "created_at"])
    for bm in bookmarks:
        writer.writerow([
            bm.get("url", ""),
            bm.get("title", ""),
            bm.get("description", ""),
            bm.get("note", ""),
            "|".join(bm.get("tags", [])),
            bm.get("created_at", ""),
        ])
    Path(path).write_text(output.getvalue(), encoding="utf-8")


def import_csv(path: str | Path) -> list[dict]:
    """Import bookmarks from a CSV file."""
    reader = csv.DictReader(Path(path).read_text(encoding="utf-8").splitlines())
    results = []
    for row in reader:
        url = row.get("url", "").strip()
        if not url:
            continue
        tags_raw = row.get("tags", "")
        tags = [t.strip().lower() for t in tags_raw.split("|") if t.strip()] if tags_raw else []
        results.append({
            "url": url,
            "title": row.get("title", "").strip(),
            "description": row.get("description", "").strip(),
            "note": row.get("note", "").strip(),
            "tags": tags,
        })
    return results


def auto_import(path: str | Path) -> list[dict]:
    """Detect format and import bookmarks."""
    p = Path(path)
    content = p.read_text(encoding="utf-8")
    if p.suffix.lower() == ".json" or content.strip().startswith(("{", "[")):
        return import_json(p)
    if p.suffix.lower() == ".csv":
        return import_csv(p)
    if "<a " in content.lower() or "<dt>" in content.lower():
        return import_html(p)
    raise ValueError(f"Unrecognized file format: {p.suffix}")
