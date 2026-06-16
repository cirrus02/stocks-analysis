from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

import typer
from rich.console import Console
from rich.table import Table

from .aggregator import NewsAggregator
from .sentiment import SentimentResult, analyze_sentiment_batch
from .source import BUILTIN_SOURCES, NewsItem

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


_SENTIMENT_STYLE = {
    "very_bullish":  "bold green",
    "bullish":       "green",
    "neutral":       "dim",
    "bearish":       "red",
    "very_bearish":  "bold red",
}


@app.command("sentiment")
def sentiment(
    symbols: Optional[str] = typer.Option(None, "--symbols", help="Comma-separated symbols, e.g. AAPL,MSFT,PSEI"),
    symbols_file: Optional[Path] = typer.Option(None, "--symbols-file", help="Path to symbols file (text or JSON)"),
    sources: str = typer.Option(
        "yahoo_rss,google_rss",
        "--sources",
        help=f"Comma-separated sources. Available: {','.join(BUILTIN_SOURCES.keys())}",
    ),
    max_items: int = typer.Option(10, "--max-items", help="Max items to analyse per symbol"),
    timeout: int = typer.Option(15, "--timeout", help="HTTP timeout in seconds"),
    model: str = typer.Option("gpt-4o-mini", "--model", help="OpenAI model to use"),
    out_json: Optional[Path] = typer.Option(None, "--out-json", help="Save sentiment results to JSON file"),
) -> None:
    """Fetch news headlines and score reader sentiment via OpenAI."""
    import os

    """
    if not os.environ.get("OPENAI_API_KEY"):
        console.print("[bold red]Error:[/bold red] OPENAI_API_KEY environment variable is not set.")
        raise typer.Exit(code=1)
    """

    from openai import OpenAI
    client = OpenAI(base_url="http://127.0.0.1:1234/v1", api_key="test")

    aggregator = _build_aggregator(
        symbols=symbols,
        symbols_file=symbols_file,
        sources=sources,
        max_items=max_items,
        timeout=timeout,
    )

    with console.status("Fetching news..."):
        result = aggregator.run()

    if not result["items"]:
        console.print("No news items found.")
        raise typer.Exit()

    # Rebuild NewsItem objects from the serialised dicts
    news_items: List[NewsItem] = [
        NewsItem(
            title=d["title"],
            url=d["url"],
            summary=d.get("summary", ""),
            published=d.get("published", ""),
            source_name=d["source"],
            symbol=d["symbol"],
            extra=d.get("extra", {}),
        )
        for d in result["items"]
    ]

    with console.status(f"Analysing sentiment for {len(news_items)} items via {model}..."):
        sentiments: List[SentimentResult] = analyze_sentiment_batch(
            news_items, client=client, model=model
        )

    # Display table
    table = Table(title="Reader Sentiment Analysis", show_lines=True)
    table.add_column("Symbol", style="cyan", no_wrap=True)
    table.add_column("Sentiment", no_wrap=True)
    table.add_column("Conf", justify="right", no_wrap=True)
    table.add_column("Weight", justify="right", no_wrap=True)
    table.add_column("Published", no_wrap=True)
    table.add_column("Title")
    table.add_column("Reasoning")

    for sr in sentiments:
        style = _SENTIMENT_STYLE.get(sr.sentiment, "")
        table.add_row(
            sr.symbol,
            f"[{style}]{sr.sentiment}[/{style}]",
            f"{sr.confidence:.0%}",
            f"{sr.recency_weight:.2f}",
            sr.published or "",
            sr.title,
            sr.reasoning,
        )

    console.print(table)

    # Token usage summary
    total_tokens = sum(sr.usage.get("total_tokens", 0) for sr in sentiments)
    console.print(f"Total tokens used: [bold]{total_tokens}[/bold]")

    if out_json is not None:
        data = [
            {
                "symbol": sr.symbol,
                "title": sr.title,
                "url": sr.url,
                "published": sr.published,
                "sentiment": sr.sentiment,
                "confidence": sr.confidence,
                "recency_weight": sr.recency_weight,
                "reasoning": sr.reasoning,
                "usage": sr.usage,
            }
            for sr in sentiments
        ]
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        console.print(f"Saved to: {out_json}")


if __name__ == "__main__":
    app()
