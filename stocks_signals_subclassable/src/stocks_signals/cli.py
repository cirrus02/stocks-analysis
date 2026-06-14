from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from .service import ColSignalService, DefaultSignalService

app = typer.Typer(help="Generate buy/sell signals using subclassable services")
console = Console()


def _service_factory(data_source: str):
    value = data_source.strip().lower()
    if value in ("default", "yfinance"):
        return DefaultSignalService()
    if value == "col":
        return ColSignalService()
    raise typer.BadParameter("data-source must be one of: default, yfinance, col")


@app.command("signals")
def signals(
    ticker: str = typer.Option("AAPL", help="Ticker symbol or code"),
    period: str = typer.Option("2y", help="History range, e.g. 6mo, 1y, 2y"),
    interval: str = typer.Option("1d", help="Data interval"),
    data_source: str = typer.Option("default", "--data-source", help="Data source: default|yfinance|col"),
    csv: Optional[Path] = typer.Option(None, help="Optional CSV input with Date/Close"),
    json: Optional[Path] = typer.Option(None, help="Optional JSON input with Date/Close"),
    short_window: int = typer.Option(20, help="Short SMA window"),
    long_window: int = typer.Option(50, help="Long SMA window"),
    rsi_window: int = typer.Option(14, help="RSI window"),
    rsi_buy_threshold: float = typer.Option(35.0, help="RSI buy threshold"),
    rsi_sell_threshold: float = typer.Option(70.0, help="RSI sell threshold"),
    run_monte_carlo: bool = typer.Option(True, "--monte-carlo/--no-monte-carlo", help="Run MC on signal changes"),
    mc_paths: int = typer.Option(10000, help="Monte Carlo path count per signal change"),
    mc_days: int = typer.Option(30, help="Monte Carlo forecast horizon in trading days"),
    out_csv: Optional[Path] = typer.Option(None, help="Optional path to save signal frame"),
    out_mc_json: Optional[Path] = typer.Option(None, help="Optional path to save MC events JSON"),
) -> None:
    """Generate buy/sell signals from loaded price data."""
    service = _service_factory(data_source)
    frame = service.load_data(ticker=ticker, period=period, interval=interval, csv=csv, json=json)

    result = service.generate_signals(
        frame=frame,
        short_window=short_window,
        long_window=long_window,
        rsi_window=rsi_window,
        rsi_buy_threshold=rsi_buy_threshold,
        rsi_sell_threshold=rsi_sell_threshold,
        run_monte_carlo=run_monte_carlo,
        mc_paths=mc_paths,
        mc_days=mc_days,
    )

    table = Table(title="Signal Summary")
    table.add_column("Metric")
    table.add_column("Value", justify="right")
    table.add_row("Data Source", data_source)
    table.add_row("Ticker", ticker)
    table.add_row("Rows", str(len(result.frame)))
    table.add_row("BUY Count", str(result.buy_count))
    table.add_row("SELL Count", str(result.sell_count))
    table.add_row("HOLD Count", str(result.hold_count))
    table.add_row("Signal Changes", str(len(result.signal_changes)))
    table.add_row("MC Events", str(len(result.monte_carlo_events)))
    table.add_row("Latest Signal", result.latest_signal)
    console.print(table)

    tail = result.frame[["Date", "Close", "sma_short", "sma_long", "rsi", "signal"]].tail(10)
    console.print(tail.to_string(index=False))

    if out_csv is not None:
        result.frame.to_csv(out_csv, index=False)
        console.print(f"Saved signal output to: {out_csv}")

    if out_mc_json is not None:
        import json as _json
        out_mc_json.write_text(
            _json.dumps(result.monte_carlo_events, indent=2, default=str), encoding="utf-8"
        )
        console.print(f"Saved Monte Carlo events to: {out_mc_json}")
    elif result.monte_carlo_events:
        console.print("\n[bold]Monte Carlo on Signal Changes[/bold]")
        mc_table = Table()
        mc_table.add_column("Date")
        mc_table.add_column("From")
        mc_table.add_column("To")
        mc_table.add_column("Close", justify="right")
        mc_table.add_column("E[End]", justify="right")
        mc_table.add_column("P05", justify="right")
        mc_table.add_column("P95", justify="right")
        for ev in result.monte_carlo_events:
            if "mc_error" in ev:
                mc_table.add_row(ev["date"], ev["from"], ev["to"], f"{ev['close']:.2f}", "ERR", "ERR", ev["mc_error"])
            else:
                mc_table.add_row(
                    ev["date"], ev["from"], ev["to"],
                    f"{ev['close']:.2f}",
                    f"{ev['mc_expected_end_price']:.2f}",
                    f"{ev['mc_p05']:.2f}",
                    f"{ev['mc_p95']:.2f}",
                )
        console.print(mc_table)


if __name__ == "__main__":
    app()
