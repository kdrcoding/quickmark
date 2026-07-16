"""Click-based CLI for QuickMark."""

from __future__ import annotations

import webbrowser
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn

from . import __version__
from . import db
from .importer import auto_import, export_csv, export_html, export_json

console = Console()


def _get_conn(ctx: click.Context) -> db.sqlite3.Connection:
    """Return a database connection from the Click context."""
    path = db.get_db_path(ctx.obj.get("db_path"))
    conn_ctx = db.connect(path)
    conn = conn_ctx.__enter__()
    db.init_db(conn)
    ctx.obj["conn"] = conn
    return conn


@click.group()
@click.version_option(__version__, prog_name="quickmark")
@click.option("--db", "db_path", default=None, help="Custom database file path.")
@click.pass_context
def main(ctx: click.Context, db_path: str | None) -> None:
    """QuickMark -- Fast CLI bookmark manager with full-text search."""
    ctx.ensure_object(dict)
    ctx.obj["db_path"] = db_path


@main.command()
@click.argument("url")
@click.option("-t", "--title", default="", help="Bookmark title.")
@click.option("-d", "--desc", default="", help="Short description.")
@click.option("-n", "--note", default="", help="Personal note.")
@click.option("-g", "--tag", multiple=True, help="Tag (repeatable).")
@click.pass_context
def add(ctx: click.Context, url: str, title: str, desc: str, note: str, tag: tuple[str, ...]) -> None:
    """Add a new bookmark."""
    conn = _get_conn(ctx)
    existing = db.find_by_url(conn, url)
    if existing:
        console.print(f"[yellow]![/yellow] URL already bookmarked as #{existing[0]['id']}")
        if not click.confirm("Add anyway?"):
            return
    bm_id = db.add_bookmark(conn, url=url, title=title, description=desc, note=note, tags=list(tag))
    console.print(f"[green]+[/green] Added bookmark [bold]#{bm_id}[/bold]: {url}")


@main.command(name="list")
@click.option("-g", "--tag", default=None, help="Filter by tag.")
@click.option("-n", "--limit", default=30, help="Max results.")
@click.pass_context
def list_cmd(ctx: click.Context, tag: str | None, limit: int) -> None:
    """List bookmarks."""
    conn = _get_conn(ctx)
    bookmarks = db.list_bookmarks(conn, tag=tag, limit=limit)
    if not bookmarks:
        console.print("[dim]No bookmarks found.[/dim]")
        return
    total = db.count_bookmarks(conn)
    console.print(f"[dim]Showing {len(bookmarks)} of {total} bookmarks[/dim]\n")
    _render_table(bookmarks)


@main.command()
@click.argument("query")
@click.option("-n", "--limit", default=20, help="Max results.")
@click.pass_context
def search(ctx: click.Context, query: str, limit: int) -> None:
    """Full-text search bookmarks."""
    conn = _get_conn(ctx)
    results = db.search_bookmarks(conn, query, limit=limit)
    if not results:
        console.print(f"[dim]No results for '{query}'.[/dim]")
        return
    console.print(f"[cyan]{len(results)} result(s) for '{query}':[/cyan]\n")
    _render_table(results)


@main.command()
@click.argument("id", type=int)
@click.pass_context
def show(ctx: click.Context, id: int) -> None:
    """Show details for a bookmark."""
    conn = _get_conn(ctx)
    bm = db.get_bookmark(conn, id)
    if not bm:
        console.print(f"[red]Bookmark #{id} not found.[/red]")
        return
    tags = ", ".join(f"[yellow]#{t}[/yellow]" for t in bm["tags"]) or "[dim]none[/dim]"
    note_section = f"\n[bold]Note:[/bold] {bm['note']}" if bm.get("note") else ""
    panel = Panel(
        f"[bold]{bm['title'] or '(no title)'}[/bold]\n"
        f"[blue underline]{bm['url']}[/blue underline]\n\n"
        f"{bm['description'] or '[dim]No description[/dim]'}{note_section}\n\n"
        f"Tags: {tags}\n"
        f"[dim]Created: {bm['created_at']}\nUpdated: {bm['updated_at']}[/dim]",
        title=f"Bookmark #{bm['id']}",
        border_style="cyan",
    )
    console.print(panel)


@main.command()
@click.argument("id", type=int)
@click.option("-u", "--url", default=None)
@click.option("-t", "--title", default=None)
@click.option("-d", "--desc", "description", default=None)
@click.option("-n", "--note", default=None)
@click.option("-g", "--tag", multiple=True, help="Replace all tags (repeatable).")
@click.pass_context
def edit(ctx: click.Context, id: int, url: str | None, title: str | None, description: str | None, note: str | None, tag: tuple[str, ...]) -> None:
    """Edit an existing bookmark."""
    conn = _get_conn(ctx)
    tags = list(tag) if tag else None
    if db.update_bookmark(conn, id, url=url, title=title, description=description, note=note, tags=tags):
        console.print(f"[green]Updated[/green] bookmark [bold]#{id}[/bold]")
    else:
        console.print(f"[red]Bookmark #{id} not found.[/red]")


@main.command()
@click.argument("id", type=int)
@click.option("--yes", "-y", is_flag=True, help="Skip confirmation.")
@click.pass_context
def rm(ctx: click.Context, id: int, yes: bool) -> None:
    """Delete a bookmark."""
    conn = _get_conn(ctx)
    bm = db.get_bookmark(conn, id)
    if not bm:
        console.print(f"[red]Bookmark #{id} not found.[/red]")
        return
    if not yes:
        click.confirm(f"Delete bookmark #{id} ({bm['url']})?", abort=True)
    if db.delete_bookmark(conn, id):
        console.print(f"[red]Deleted[/red] bookmark [bold]#{id}[/bold]")


@main.command()
@click.argument("id", type=int)
@click.pass_context
def open(ctx: click.Context, id: int) -> None:
    """Open a bookmark in your default browser."""
    conn = _get_conn(ctx)
    bm = db.get_bookmark(conn, id)
    if not bm:
        console.print(f"[red]Bookmark #{id} not found.[/red]")
        return
    webbrowser.open(bm["url"])
    console.print(f"[green]Opened[/green] {bm['url']}")


@main.command()
@click.option("--timeout", default=10, help="Request timeout in seconds.")
@click.option("-n", "--limit", default=0, help="Check only first N bookmarks (0 = all).")
@click.pass_context
def check(ctx: click.Context, timeout: int, limit: int) -> None:
    """Check bookmarks for broken links."""
    conn = _get_conn(ctx)
    bookmarks = db.list_bookmarks(conn, limit=limit or 100_000)
    if not bookmarks:
        console.print("[dim]No bookmarks to check.[/dim]")
        return

    console.print(f"[cyan]Checking {len(bookmarks)} bookmark(s)...[/cyan]\n")

    alive, dead, errors = [], [], []

    def _check(bm: dict) -> tuple[str, int | str, dict]:
        try:
            req = urllib.request.Request(bm["url"], method="HEAD")
            req.add_header("User-Agent", "QuickMark/1.0")
            resp = urllib.request.urlopen(req, timeout=timeout)
            return ("ok", resp.status, bm)
        except urllib.error.HTTPError as e:
            return ("http", e.code, bm)
        except Exception as e:
            return ("error", str(e)[:60], bm)

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(_check, bm): bm for bm in bookmarks}
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            task = progress.add_task("Checking...", total=len(futures))
            for future in as_completed(futures):
                status, code, bm = future.result()
                if status == "ok":
                    alive.append(bm)
                elif status == "http":
                    dead.append((bm, code))
                else:
                    errors.append((bm, code))
                progress.advance(task)

    if alive:
        console.print(f"[green]{len(alive)}[/green] links OK")
    if dead:
        console.print(f"\n[red]{len(dead)}[/red] broken links:")
        table = Table(border_style="red")
        table.add_column("#", width=5)
        table.add_column("URL", max_width=60)
        table.add_column("Status", justify="right")
        for bm, code in dead:
            table.add_row(str(bm["id"]), bm["url"], str(code))
        console.print(table)
    if errors:
        console.print(f"\n[yellow]{len(errors)}[/yellow] errors:")
        table = Table(border_style="yellow")
        table.add_column("#", width=5)
        table.add_column("URL", max_width=60)
        table.add_column("Error")
        for bm, err in errors:
            table.add_row(str(bm["id"]), bm["url"], str(err))
        console.print(table)


@main.command()
@click.option("-n", "--limit", default=10, help="How many recent bookmarks.")
@click.pass_context
def recent(ctx: click.Context, limit: int) -> None:
    """Show recently added bookmarks."""
    conn = _get_conn(ctx)
    bookmarks = db.recent_bookmarks(conn, limit=limit)
    if not bookmarks:
        console.print("[dim]No bookmarks yet.[/dim]")
        return
    console.print(f"[cyan]Last {len(bookmarks)} bookmark(s):[/cyan]\n")
    _render_table(bookmarks)


@main.command()
@click.option("--yes", "-y", is_flag=True, help="Skip confirmation.")
@click.pass_context
def dedup(ctx: click.Context, yes: bool) -> None:
    """Find and remove duplicate bookmarks."""
    conn = _get_conn(ctx)
    dupes = db.find_duplicates(conn)
    if not dupes:
        console.print("[green]No duplicates found.[/green]")
        return
    total_extra = sum(d["count"] - 1 for d in dupes)
    console.print(f"[yellow]{len(dupes)}[/yellow] duplicate URL(s) found ({total_extra} extra entries):\n")
    for d in dupes:
        console.print(f"  [dim]{d['url']}[/dim] ({d['count']} copies, ids: {d['ids']})")
    if not yes:
        click.confirm(f"\nRemove {total_extra} duplicate(s), keeping the oldest?", abort=True)
    removed = db.remove_duplicates(conn)
    console.print(f"[green]Removed {removed} duplicate(s).[/green]")


@main.command()
@click.argument("url_query")
@click.pass_context
def find(ctx: click.Context, url_query: str) -> None:
    """Find bookmarks by exact URL."""
    conn = _get_conn(ctx)
    results = db.find_by_url(conn, url_query)
    if not results:
        console.print(f"[dim]No bookmarks with URL: {url_query}[/dim]")
        return
    _render_table(results)


@main.command()
@click.pass_context
def tags(ctx: click.Context) -> None:
    """List all tags with counts."""
    conn = _get_conn(ctx)
    tag_list = db.all_tags(conn)
    if not tag_list:
        console.print("[dim]No tags yet.[/dim]")
        return
    table = Table(title="Tags", border_style="cyan")
    table.add_column("Tag", style="yellow")
    table.add_column("Count", justify="right", style="green")
    for t in tag_list:
        table.add_row(f"#{t['name']}", str(t["count"]))
    console.print(table)


@main.command()
@click.pass_context
def stats(ctx: click.Context) -> None:
    """Show quick stats."""
    conn = _get_conn(ctx)
    total = db.count_bookmarks(conn)
    tag_list = db.all_tags(conn)
    dupes = db.find_duplicates(conn)
    dupe_text = f"\n[yellow]{len(dupes)}[/yellow] duplicate URL(s)" if dupes else ""
    console.print(
        Panel(
            f"[bold green]{total}[/bold green] bookmarks\n"
            f"[bold yellow]{len(tag_list)}[/bold yellow] tags"
            f"{dupe_text}",
            title="QuickMark Stats",
            border_style="cyan",
        )
    )


@main.command()
@click.argument("file", type=click.Path(exists=True))
@click.pass_context
def import_cmd(ctx: click.Context, file: str) -> None:
    """Import bookmarks from JSON, HTML, or CSV file."""
    conn = _get_conn(ctx)
    items = auto_import(file)
    count = db.import_bookmarks(conn, items)
    console.print(f"[green]Imported {count} bookmark(s)[/green]")


@main.command()
@click.argument("file", type=click.Path())
@click.option("--format", "fmt", type=click.Choice(["json", "html", "csv"]), default="json", help="Export format.")
@click.pass_context
def export(ctx: click.Context, file: str, fmt: str) -> None:
    """Export all bookmarks to JSON, HTML, or CSV."""
    conn = _get_conn(ctx)
    items = db.export_all(conn)
    if fmt == "json":
        export_json(items, file)
    elif fmt == "csv":
        export_csv(items, file)
    else:
        export_html(items, file)
    console.print(f"[green]Exported {len(items)} bookmark(s) to {file}[/green]")


@main.command()
@click.pass_context
def init(ctx: click.Context) -> None:
    """Initialize the database."""
    conn = _get_conn(ctx)
    path = db.get_db_path(ctx.obj.get("db_path"))
    console.print(f"[green]Database ready[/green] at [dim]{path}[/dim]")


# ── Render helper ─────────────────────────────────────────────────────────

def _render_table(bookmarks: list[dict]) -> None:
    table = Table(border_style="bright_black", show_lines=False, padding=(0, 1))
    table.add_column("#", style="dim", width=5)
    table.add_column("Title", max_width=40)
    table.add_column("URL", style="blue underline", max_width=50)
    table.add_column("Tags", max_width=25)

    for bm in bookmarks:
        title = bm["title"] or "[dim](no title)[/dim]"
        url = bm["url"]
        if len(url) > 48:
            url = url[:45] + "..."
        tags = ", ".join(f"[yellow]#{t}[/yellow]" for t in bm.get("tags", [])) or "[dim]--[/dim]"
        table.add_row(str(bm["id"]), title, url, tags)

    console.print(table)


if __name__ == "__main__":
    main()
