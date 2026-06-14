from __future__ import annotations

from pathlib import Path
from typing import Optional

import pandas as pd

from .analysis import AnalysisResult, SimulationResult, run_indicator_analysis, run_monte_carlo
from .colfinancial import ColFinancialClient
from .data import load_from_csv, load_from_json, load_from_yfinance
from .gpu import Backend, get_backend


class StockAnalysisService:
    """
    Default stock analysis service.

    Subclass this service in another project to override data loading,
    validation, feature engineering, or analysis behavior.
    """

    def get_backend(self, prefer_gpu: bool = True) -> Backend:
        return get_backend(prefer_gpu=prefer_gpu)

    def normalize_frame(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Ensure required columns exist and data is sorted/typed."""
        if "Date" not in frame.columns or "Close" not in frame.columns:
            raise ValueError("Input data must include Date and Close columns")

        out = frame[["Date", "Close"]].copy()
        out["Date"] = pd.to_datetime(out["Date"], utc=False)
        out["Close"] = pd.to_numeric(out["Close"], errors="coerce")
        out = out.dropna().sort_values("Date").reset_index(drop=True)
        if out.empty:
            raise ValueError("No valid rows found after normalization")
        return out

    def load_data(
        self,
        ticker: str,
        period: str,
        interval: str,
        csv: Optional[Path] = None,
        json: Optional[Path] = None,
    ) -> pd.DataFrame:
        if json is not None:
            frame = load_from_json(str(json))
        elif csv is not None:
            frame = load_from_csv(str(csv))
        else:
            frame = load_from_yfinance(ticker=ticker, period=period, interval=interval)
        return self.normalize_frame(frame)

    def analyze(
        self,
        frame: pd.DataFrame,
        backend: Backend,
        window_sma: int = 20,
        window_vol: int = 20,
        window_rsi: int = 14,
    ) -> AnalysisResult:
        return run_indicator_analysis(
            frame=frame,
            backend=backend,
            window_sma=window_sma,
            window_vol=window_vol,
            window_rsi=window_rsi,
        )

    def simulate(
        self,
        frame: pd.DataFrame,
        backend: Backend,
        paths: int = 20000,
        days: int = 30,
        seed: int = 42,
    ) -> SimulationResult:
        return run_monte_carlo(frame=frame, backend=backend, paths=paths, days=days, seed=seed)


class ColFinancialStockAnalysisService(StockAnalysisService):
    """Service implementation backed by COL Financial endpoints."""

    def __init__(self, client: Optional[ColFinancialClient] = None) -> None:
        self.client = client or ColFinancialClient()

    def get_indices(self):
        return self.client.get_indices()

    def get_quotes(self, limit: int = 500, offset: int = 0):
        return self.client.get_quotes(limit=limit, offset=offset)

    def get_market_data(self, limit: int = 500, offset: int = 0):
        return self.client.get_market_data(limit=limit, offset=offset)

    def get_historical_data(
        self,
        ticker: str,
        interval: str = "1d",
        period: str = "2y",
        countback: Optional[int] = None,
    ) -> dict:
        resolution = self._to_col_resolution(interval)
        bars_count = countback if countback is not None else self._period_to_countback(period)
        return self.client.get_historical_data_by_code(
            code=ticker,
            resolution=resolution,
            countback=bars_count,
            first_data_request=False,
        )

    def load_data(
        self,
        ticker: str,
        period: str,
        interval: str,
        csv: Optional[Path] = None,
        json: Optional[Path] = None,
    ) -> pd.DataFrame:
        if json is not None or csv is not None:
            return super().load_data(ticker=ticker, period=period, interval=interval, csv=csv, json=json)

        history = self.get_historical_data(ticker=ticker, interval=interval, period=period)
        bars = history.get("bars", [])
        if not bars:
            raise ValueError(f"No historical bars returned for ticker={ticker}")

        frame = pd.DataFrame(bars)
        if "time" not in frame.columns or "close" not in frame.columns:
            raise ValueError("Unexpected COL Financial bar format: expected time and close fields")

        normalized = pd.DataFrame(
            {
                "Date": pd.to_datetime(frame["time"], unit="ms", utc=True).dt.tz_localize(None),
                "Close": pd.to_numeric(frame["close"], errors="coerce"),
            }
        )
        return self.normalize_frame(normalized)

    def _to_col_resolution(self, interval: str) -> str:
        value = interval.strip().lower()
        mapping = {
            "1m": "1",
            "3m": "3",
            "5m": "5",
            "15m": "15",
            "30m": "30",
            "45m": "45",
            "60m": "60",
            "2h": "120",
            "3h": "180",
            "4h": "240",
            "1d": "1D",
            "1w": "1W",
            "1mo": "1M",
            "1mth": "1M",
            "1month": "1M",
        }
        return mapping.get(value, "1D")

    def _period_to_countback(self, period: str) -> int:
        value = period.strip().lower()
        if value.endswith("y"):
            years = int(value[:-1]) if value[:-1].isdigit() else 2
            return max(252 * years, 60)
        if value.endswith("mo"):
            months = int(value[:-2]) if value[:-2].isdigit() else 6
            return max(21 * months, 30)
        if value.endswith("m") and value[:-1].isdigit():
            months = int(value[:-1])
            return max(21 * months, 30)
        if value.endswith("d"):
            days = int(value[:-1]) if value[:-1].isdigit() else 90
            return max(days, 30)
        return 300
