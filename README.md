# QuickMark

Fast CLI bookmark manager with full-text search, tags, and link checking.

Stop losing links in browser bookmark hell. QuickMark stores your bookmarks in a local SQLite database with full-text search, tags, and a gorgeous terminal UI -- all from your command line.

> Built by [kdrcoding](https://github.com/kdrcoding)

## Features

- **Add, search, edit, delete** bookmarks from the terminal
- **Full-text search** (FTS5) across titles, descriptions, URLs, and notes
- **Tags** -- organize bookmarks with multiple tags, filter by tag
- **Notes** -- add personal notes to any bookmark
- **Open in browser** -- launch any bookmark directly from the CLI
- **Broken link checker** -- scan all bookmarks for dead URLs (parallel HTTP checks)
- **Duplicate detection** -- find and remove duplicate URLs
- **Import/Export** -- JSON, Netscape HTML (Chrome/Firefox), and CSV
- **Duplicate warning** -- warns when adding a URL that already exists
- **Beautiful output** -- powered by [Rich](https://github.com/Textualize/rich)
- **Fast** -- SQLite with WAL mode, instant search even with thousands of bookmarks
- **Zero config** -- works out of the box, database at `~/.quickmark/quickmark.db`

## Project Structure

```
quickmark/
├── quickmark/
│   ├── __init__.py      # Package metadata and version
│   ├── cli.py           # Click-based CLI (15 commands)
│   ├── db.py            # SQLite database layer with FTS5 full-text search
│   └── importer.py      # Import/export engine (JSON, HTML, CSV)
├── tests/
│   ├── test_db.py       # Database tests (16 tests)
│   └── test_importer.py # Import/export tests (5 tests)
├── pyproject.toml       # Python packaging config
├── README.md
├── LICENSE              # MIT License
└── .gitignore
```

### File Details

| File | What It Does |
|------|-------------|
| `quickmark/__init__.py` | Package entry point, exports version string |
| `quickmark/cli.py` | CLI interface -- 15 commands using Click: `add`, `list`, `search`, `show`, `edit`, `rm`, `open`, `check`, `recent`, `dedup`, `find`, `tags`, `stats`, `import`, `export`, `init`. Renders output with Rich tables and panels |
| `quickmark/db.py` | Database engine -- SQLite with WAL mode, FTS5 virtual table with auto-sync triggers (after insert/update/delete), all CRUD operations, tag management, duplicate detection, URL lookup, recent bookmarks, bulk export/import |
| `quickmark/importer.py` | Format converters -- reads/writes JSON, Netscape Bookmark HTML (Chrome/Firefox standard), and CSV. Auto-detects format on import |
| `tests/test_db.py` | 16 pytest tests: CRUD, search (including notes), list/filter by tag, recent, find by URL, duplicates, remove duplicates, count, export/import, edge cases |
| `tests/test_importer.py` | 5 pytest tests: JSON roundtrip, HTML export, HTML import, JSON dict wrapper, CSV roundtrip |

## Installation

```bash
# From source
git clone https://github.com/kdrcoding/quickmark.git
cd quickmark
pip install -e .
```

## Quick Start

```bash
# Add a bookmark
quickmark add "https://docs.python.org" -t "Python Docs" -g python -g reference

# Add with a personal note
quickmark add "https://flask.palletsprojects.com" -t "Flask" -g python -n "Use for the API project"

# List all bookmarks
quickmark list

# Search (searches title, description, URL, and notes)
quickmark search "python async"

# Filter by tag
quickmark list -g python

# Show full details
quickmark show 1

# Edit
quickmark edit 1 -t "Python 3 Docs" -d "Official documentation"

# Open in browser
quickmark open 1

# Delete
quickmark rm 1
```

## Link Checking

Scan your bookmarks for broken links:

```bash
# Check all bookmarks
quickmark check

# Check first 50 only
quickmark check --limit 50

# Set timeout (default 10s)
quickmark check --timeout 5
```

Runs 8 parallel HTTP HEAD requests and reports broken links with their status codes.

## Duplicate Management

```bash
# See how many duplicates exist
quickmark stats

# Find and remove duplicates (keeps the oldest entry)
quickmark dedup

# Skip confirmation
quickmark dedup -y
```

## Import / Export

```bash
# Import from browser export (Chrome/Firefox HTML, JSON, or CSV)
quickmark import bookmarks.html
quickmark import bookmarks.json
quickmark import bookmarks.csv

# Export
quickmark export backup.json --format json
quickmark export backup.html --format html
quickmark export backup.csv --format csv
```

## Search Syntax

QuickMark uses SQLite FTS5 for powerful search:

```bash
quickmark search "python"              # Simple term
quickmark search "python OR rust"      # Boolean OR
quickmark search "web AND api"         # Boolean AND
quickmark search '"machine learning"'  # Exact phrase
```

## Other Commands

```bash
quickmark recent          # Last 10 bookmarks added
quickmark recent -n 20    # Last 20
quickmark find URL        # Find by exact URL
quickmark tags            # List all tags with counts
quickmark stats           # Bookmark count, tag count, duplicate count
quickmark init            # Initialize database manually
```

## Database

Default location: `~/.quickmark/quickmark.db`

Use `--db` for a custom path:

```bash
quickmark --db ~/my-bookmarks.db add "https://example.com"
```

## Development

```bash
git clone https://github.com/kdrcoding/quickmark.git
cd quickmark
pip install -e ".[dev]"
pytest
```

## Full Command Reference

| Command | Description |
|---------|-------------|
| `quickmark add URL` | Add a bookmark (with -t, -d, -n, -g flags) |
| `quickmark list` | List bookmarks (-g filter by tag) |
| `quickmark search QUERY` | Full-text search |
| `quickmark show ID` | Show bookmark details |
| `quickmark edit ID` | Edit a bookmark |
| `quickmark rm ID` | Delete a bookmark |
| `quickmark open ID` | Open in default browser |
| `quickmark check` | Scan for broken links |
| `quickmark recent` | Show recently added |
| `quickmark dedup` | Remove duplicate URLs |
| `quickmark find URL` | Find by exact URL |
| `quickmark tags` | List all tags |
| `quickmark stats` | Show statistics |
| `quickmark import FILE` | Import bookmarks |
| `quickmark export FILE` | Export bookmarks |
| `quickmark init` | Initialize database |

## License

MIT
