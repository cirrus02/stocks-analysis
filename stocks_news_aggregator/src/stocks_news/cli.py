from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

import typer
from rich.console import Console
from rich.table import Table

from .aggregator import NewsAggregator
from .source import BUILTIN_SOURCES

app = typer.Typer(help="Subclassable news aggregator for stock indices and symbols")
console = Console()


def _build_aggregator(
    symbols: Optional[str],
    symbols_file: Optional[Path],
    sources: str,
    max_items: int,
    timeout: int,
    fetch_bodies: bool = False,
) -> NewsAggregator:
    symbol_list = [s.strip().upper() for s in symbols.split(",") if s.strip()] if symbols else []
    source_list = [s.strip() for s in sources.split(",") if s.strip()]

    invalid = [s for s in source_list if s not in BUILTIN_SOURCES]
    if invalid:
        raise typer.BadParameter(
            f"Unknown sources: {invalid}. Available: {list(BUILTIN_SOURCES.keys())}"
        )

    return NewsAggregator(
        symbols=symbol_list,
        source_names=source_list,
        symbols_file=symbols_file,
        max_items_per_symbol=max_items,
        timeout_seconds=timeout,
        fetch_bodies=fetch_bodies,
    )


@app.command("fetch")
def fetch(
    symbols: Optional[str] = typer.Option(None, "--symbols", help="Comma-separated symbols, e.g. AAPL,MSFT,PSEI"),
    symbols_file: Optional[Path] = typer.Option(None, "--symbols-file", help="Path to symbols file (text or JSON)"),
    sources: str = typer.Option(
        "yahoo_rss,google_rss",
        "--sources",
        help=f"Comma-separated sources. Available: {','.join(BUILTIN_SOURCES.keys())}",
    ),
    max_items: int = typer.Option(20, "--max-items", help="Max items to keep per symbol"),
    timeout: int = typer.Option(15, "--timeout", help="HTTP timeout in seconds"),
    out_json: Optional[Path] = typer.Option(None, "--out-json", help="Save full result to JSON file"),
    show_summaries: bool = typer.Option(False, "--show-summaries/--no-summaries", help="Show article summaries"),
    fetch_bodies: bool = typer.Option(False, "--fetch-bodies/--no-fetch-bodies", help="Fetch full article body from linked URL"),
) -> None:
    """Fetch news headlines for specified symbols from configured sources."""
    aggregator = _build_aggregator(
        symbols=symbols,
        symbols_file=symbols_file,
        sources=sources,
        max_items=max_items,
        timeout=timeout,
        fetch_bodies=fetch_bodies,
    )

    result = aggregator.run()

    # Summary table
    table = Table(title="News Aggregator Summary")
    table.add_column("Metric")
    table.add_column("Value", justify="right")
    table.add_row("Symbols", ", ".join(result["symbols"]))
    table.add_row("Sources", ", ".join(result["sources"]))
    table.add_row("Total Items", str(result["total_items"]))
    for sym, count in result["per_symbol_raw_counts"].items():
        table.add_row(f"  {sym} raw", str(count))
    console.print(table)

    # Items table
    if result["items"]:
        items_table = Table(title="Headlines", show_lines=True)
        items_table.add_column("Symbol", style="cyan", no_wrap=True)
        items_table.add_column("Source", style="dim", no_wrap=True)
        items_table.add_column("Title")
        items_table.add_column("Published", no_wrap=True)
        if show_summaries:
            items_table.add_column("Summary")
        if fetch_bodies:
            items_table.add_column("Body")

        for item in result["items"]:
            row = [
                item["symbol"],
                item["source"],
                item["title"],
                item["published"],
            ]
            if show_summaries:
                row.append(item["summary"][:120] + "..." if len(item["summary"]) > 120 else item["summary"])
            if fetch_bodies:
                body = item.get("extra", {}).get("body", "")
                row.append(body[:200] + "..." if len(body) > 200 else body)
            items_table.add_row(*row)

        console.print(items_table)

    if out_json is not None:
        aggregator.save(result, out_json)
        console.print(f"Saved to: {out_json}")


@app.command("sources")
def list_sources() -> None:
    """List all available built-in news sources."""
    table = Table(title="Available News Sources")
    table.add_column("Name")
    table.add_column("Class")
    for name, cls in BUILTIN_SOURCES.items():
        table.add_column
        table.add_row(name, cls.__name__)
    console.print(table)


if __name__ == "__main__":
    app()
