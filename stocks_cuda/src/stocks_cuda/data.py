from __future__ import annotations

from pathlib import Path

import pandas as pd
import yfinance as yf


REQUIRED_COLS = ("Date", "Close")


def load_from_yfinance(ticker: str, period: str = "2y", interval: str = "1d") -> pd.DataFrame:
    data = yf.download(
        tickers=ticker,
        period=period,
        interval=interval,
        auto_adjust=True,
        progress=False,
    )
    if data.empty:
        raise ValueError(f"No data returned for ticker={ticker}, period={period}, interval={interval}")

    frame = data.reset_index()
    frame = frame[["Date", "Close"]].dropna().copy()
    frame["Date"] = pd.to_datetime(frame["Date"], utc=False)
    return frame


def load_from_json(json_path: str, date_col: str = "Date", close_col: str = "Close") -> pd.DataFrame:
    """
    Load price data from a JSON file.

    Supported shapes:
    - Records array: [{"Date": "2024-01-01", "Close": 100.0}, ...]
    - Columnar dict: {"Date": [...], "Close": [...]}
    """
    path = Path(json_path)
    if not path.exists():
        raise FileNotFoundError(f"JSON not found: {json_path}")

    frame = pd.read_json(path)
    missing = [col for col in (date_col, close_col) if col not in frame.columns]
    if missing:
        raise ValueError(f"Missing required columns in JSON: {missing}")

    out = frame[[date_col, close_col]].copy()
    out.columns = ["Date", "Close"]
    out["Date"] = pd.to_datetime(out["Date"], utc=False)
    out["Close"] = pd.to_numeric(out["Close"], errors="coerce")
    out = out.dropna().sort_values("Date").reset_index(drop=True)
    if out.empty:
        raise ValueError("No valid rows found after parsing JSON")
    return out


def load_from_csv(csv_path: str, date_col: str = "Date", close_col: str = "Close") -> pd.DataFrame:
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV not found: {csv_path}")

    frame = pd.read_csv(path)
    missing = [col for col in (date_col, close_col) if col not in frame.columns]
    if missing:
        raise ValueError(f"Missing required columns in CSV: {missing}")

    out = frame[[date_col, close_col]].copy()
    out.columns = ["Date", "Close"]
    out["Date"] = pd.to_datetime(out["Date"], utc=False)
    out["Close"] = pd.to_numeric(out["Close"], errors="coerce")
    out = out.dropna().sort_values("Date").reset_index(drop=True)
    if out.empty:
        raise ValueError("No valid rows found after parsing CSV")
    return out
