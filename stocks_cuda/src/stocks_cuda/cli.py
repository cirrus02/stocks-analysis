from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import pandas as pd
import typer
from rich.console import Console
from rich.table import Table

from .service import ColFinancialStockAnalysisService, StockAnalysisService

app = typer.Typer(help="Stock analysis with optional CUDA acceleration")
console = Console()


def _build_service(data_source: str) -> StockAnalysisService:
    source = data_source.strip().lower()
    if source == "col":
        return ColFinancialStockAnalysisService()
    if source in ("default", "yfinance"):
        return StockAnalysisService()
    raise typer.BadParameter("data-source must be one of: default, yfinance, col")


def _build_col_service() -> ColFinancialStockAnalysisService:
    return ColFinancialStockAnalysisService()


def _load_data(
    service: StockAnalysisService,
    ticker: str,
    period: str,
    interval: str,
    csv: Optional[Path],
    json: Optional[Path],
) -> pd.DataFrame:
    return service.load_data(ticker=ticker, period=period, interval=interval, csv=csv, json=json)


@app.command()
def analyze(
    ticker: str = typer.Option("AAPL", help="Ticker symbol (ignored if --csv is used)"),
    period: str = typer.Option("2y", help="History range, e.g. 1y, 2y, 5y"),
    interval: str = typer.Option("1d", help="Data interval, e.g. 1d, 1h"),
    csv: Optional[Path] = typer.Option(None, help="Path to CSV with Date and Close columns"),
    json: Optional[Path] = typer.Option(None, help="Path to JSON file with Date and Close fields"),
    data_source: str = typer.Option("default", "--data-source", help="Data source: default|yfinance|col"),
    window_sma: int = typer.Option(20, help="SMA rolling window"),
    window_vol: int = typer.Option(20, help="Volatility rolling window"),
    window_rsi: int = typer.Option(14, help="RSI rolling window"),
    prefer_gpu: bool = typer.Option(True, "--prefer-gpu/--cpu", help="Prefer CUDA when available"),
    out_csv: Optional[Path] = typer.Option(None, help="Optional output CSV path for enriched dataset"),
) -> None:
    """Run indicator analysis and print latest metrics."""
    service = _build_service(data_source)
    frame = _load_data(service=service, ticker=ticker, period=period, interval=interval, csv=csv, json=json)
    backend = service.get_backend(prefer_gpu=prefer_gpu)
    result = service.analyze(
        frame,
        backend=backend,
        window_sma=window_sma,
        window_vol=window_vol,
        window_rsi=window_rsi,
    )

    table = Table(title="Stock Indicator Summary")
    table.add_column("Metric")
    table.add_column("Value", justify="right")
    table.add_row("Data Source", data_source)
    table.add_row("Backend", backend.name)
    table.add_row("Last Close", f"{result.latest_close:.4f}")
    table.add_row("Last SMA", f"{result.latest_sma:.4f}")
    table.add_row("Last Rolling Vol", f"{result.latest_volatility:.6f}")
    table.add_row("Last RSI", f"{result.latest_rsi:.2f}")
    table.add_row("Annualized Return", f"{result.annualized_return:.4f}")
    table.add_row("Annualized Volatility", f"{result.annualized_volatility:.4f}")
    console.print(table)

    if out_csv is not None:
        result.frame.to_csv(out_csv, index=False)
        console.print(f"Saved enriched analysis dataset to: {out_csv}")


@app.command()
def simulate(
    ticker: str = typer.Option("AAPL", help="Ticker symbol (ignored if --csv is used)"),
    period: str = typer.Option("3y", help="History range to estimate drift/volatility"),
    interval: str = typer.Option("1d", help="Data interval"),
    csv: Optional[Path] = typer.Option(None, help="Path to CSV with Date and Close columns"),
    json: Optional[Path] = typer.Option(None, help="Path to JSON file with Date and Close fields"),
    data_source: str = typer.Option("default", "--data-source", help="Data source: default|yfinance|col"),
    paths: int = typer.Option(20000, help="Number of Monte Carlo paths"),
    days: int = typer.Option(30, help="Forecast horizon in trading days"),
    prefer_gpu: bool = typer.Option(True, "--prefer-gpu/--cpu", help="Prefer CUDA when available"),
) -> None:
    """Run Monte Carlo simulation and print terminal price distribution stats."""
    service = _build_service(data_source)
    frame = _load_data(service=service, ticker=ticker, period=period, interval=interval, csv=csv, json=json)
    backend = service.get_backend(prefer_gpu=prefer_gpu)
    sim = service.simulate(frame, backend=backend, paths=paths, days=days)

    table = Table(title="Monte Carlo Terminal Price Summary")
    table.add_column("Metric")
    table.add_column("Value", justify="right")
    table.add_row("Data Source", data_source)
    table.add_row("Backend", sim.backend)
    table.add_row("Start Price", f"{sim.start_price:.4f}")
    table.add_row("Expected End Price", f"{sim.expected_end_price:.4f}")
    table.add_row("P05", f"{sim.p05:.4f}")
    table.add_row("P50", f"{sim.p50:.4f}")
    table.add_row("P95", f"{sim.p95:.4f}")
    console.print(table)


@app.command("col-indices")
def col_indices(
    pretty: bool = typer.Option(True, "--pretty/--compact", help="Pretty-print JSON output"),
) -> None:
    """Fetch COL indices payload."""
    service = _build_col_service()
    payload = service.get_indices()
    if pretty:
        typer.echo(json.dumps(payload, indent=2, ensure_ascii=True, default=str))
    else:
        typer.echo(json.dumps(payload, separators=(",", ":"), ensure_ascii=True, default=str))


@app.command("col-quotes")
def col_quotes(
    limit: int = typer.Option(500, help="Quotes page size"),
    offset: int = typer.Option(0, help="Quotes page offset"),
    pretty: bool = typer.Option(True, "--pretty/--compact", help="Pretty-print JSON output"),
) -> None:
    """Fetch COL quotes payload."""
    service = _build_col_service()
    payload = service.get_quotes(limit=limit, offset=offset)
    if pretty:
        typer.echo(json.dumps(payload, indent=2, ensure_ascii=True, default=str))
    else:
        typer.echo(json.dumps(payload, separators=(",", ":"), ensure_ascii=True, default=str))


@app.command("col-history")
def col_history(
    ticker: str = typer.Option(..., help="Ticker symbol/code, e.g. PSEI"),
    interval: str = typer.Option("1d", help="Data interval, e.g. 1d, 1w, 1m"),
    period: str = typer.Option("2y", help="History range to infer countback, e.g. 6mo, 1y, 2y"),
    countback: Optional[int] = typer.Option(None, help="Optional explicit bar count override"),
    pretty: bool = typer.Option(True, "--pretty/--compact", help="Pretty-print JSON output"),
) -> None:
    """Fetch COL historical bars payload."""
    service = _build_col_service()
    payload = service.get_historical_data(ticker=ticker, interval=interval, period=period, countback=countback)
    if pretty:
        typer.echo(json.dumps(payload, indent=2, ensure_ascii=True, default=str))
    else:
        typer.echo(json.dumps(payload, separators=(",", ":"), ensure_ascii=True, default=str))


if __name__ == "__main__":
    app()
