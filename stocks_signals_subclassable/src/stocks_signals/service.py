from __future__ import annotations

from pathlib import Path
from typing import Optional

import pandas as pd

from stocks_cuda.service import ColFinancialStockAnalysisService, StockAnalysisService

from .strategy import SMARsiCrossoverStrategy, SignalRunResult, SignalStrategy


class SignalServiceMixin:
    """Reusable signal orchestration layer to keep services subclassable."""

    def build_strategy(
        self,
        short_window: int,
        long_window: int,
        rsi_buy_threshold: float,
        rsi_sell_threshold: float,
    ) -> SignalStrategy:
        return SMARsiCrossoverStrategy(
            short_window=short_window,
            long_window=long_window,
            rsi_buy_threshold=rsi_buy_threshold,
            rsi_sell_threshold=rsi_sell_threshold,
        )

    def generate_signals(
        self,
        frame: pd.DataFrame,
        short_window: int = 20,
        long_window: int = 50,
        rsi_window: int = 14,
        rsi_buy_threshold: float = 35.0,
        rsi_sell_threshold: float = 70.0,
        run_monte_carlo: bool = True,
        mc_paths: int = 10000,
        mc_days: int = 30,
        mc_seed: int = 42,
    ) -> SignalRunResult:
        analysis = self.analyze(
            frame=frame,
            backend=self.get_backend(prefer_gpu=False),
            window_sma=short_window,
            window_vol=20,
            window_rsi=rsi_window,
        )
        strategy = self.build_strategy(
            short_window=short_window,
            long_window=long_window,
            rsi_buy_threshold=rsi_buy_threshold,
            rsi_sell_threshold=rsi_sell_threshold,
        )

        monte_carlo_fn = None
        monte_carlo_meta = None
        if run_monte_carlo:
            backend = self.get_backend(prefer_gpu=False)
            monte_carlo_meta = {
                "mc_paths": mc_paths,
                "mc_days": mc_days,
                "mc_seed": mc_seed,
            }

            def monte_carlo_fn(history_slice: pd.DataFrame):
                return self.simulate(
                    frame=history_slice,
                    backend=backend,
                    paths=mc_paths,
                    days=mc_days,
                    seed=mc_seed,
                )

        return strategy.generate(
            analysis.frame,
            monte_carlo_fn=monte_carlo_fn,
            monte_carlo_meta=monte_carlo_meta,
        )


class DefaultSignalService(SignalServiceMixin, StockAnalysisService):
    pass


class ColSignalService(SignalServiceMixin, ColFinancialStockAnalysisService):
    def load_data(
        self,
        ticker: str,
        period: str,
        interval: str,
        csv: Optional[Path] = None,
        json: Optional[Path] = None,
    ) -> pd.DataFrame:
        return super().load_data(ticker=ticker, period=period, interval=interval, csv=csv, json=json)
