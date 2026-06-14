from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

import pandas as pd


@dataclass
class SignalRunResult:
    frame: pd.DataFrame
    buy_count: int
    sell_count: int
    hold_count: int
    latest_signal: str
    signal_changes: List[Dict[str, Any]] = field(default_factory=list)
    monte_carlo_events: List[Dict[str, Any]] = field(default_factory=list)


class SignalStrategy:
    """Base strategy class. Subclass and override generate for custom signals."""

    def generate(self, frame: pd.DataFrame, monte_carlo_fn=None, monte_carlo_meta=None) -> SignalRunResult:
        raise NotImplementedError


class SMARsiCrossoverStrategy(SignalStrategy):
    def __init__(
        self,
        short_window: int = 20,
        long_window: int = 50,
        rsi_buy_threshold: float = 35.0,
        rsi_sell_threshold: float = 70.0,
    ) -> None:
        if short_window <= 0 or long_window <= 0:
            raise ValueError("short_window and long_window must be > 0")
        if short_window >= long_window:
            raise ValueError("short_window must be smaller than long_window")

        self.short_window = short_window
        self.long_window = long_window
        self.rsi_buy_threshold = rsi_buy_threshold
        self.rsi_sell_threshold = rsi_sell_threshold

    def generate(
        self,
        frame: pd.DataFrame,
        monte_carlo_fn=None,
        monte_carlo_meta=None,
    ) -> SignalRunResult:
        if "Close" not in frame.columns:
            raise ValueError("Input frame must include Close column")

        output = frame.copy()
        output["sma_short"] = output["Close"].rolling(window=self.short_window).mean()
        output["sma_long"] = output["Close"].rolling(window=self.long_window).mean()

        if "rsi" not in output.columns:
            output["rsi"] = pd.NA

        output["signal"] = "HOLD"

        cross_up = (output["sma_short"] > output["sma_long"]) & (
            output["sma_short"].shift(1) <= output["sma_long"].shift(1)
        )
        cross_down = (output["sma_short"] < output["sma_long"]) & (
            output["sma_short"].shift(1) >= output["sma_long"].shift(1)
        )

        buy_cond = cross_up | (pd.to_numeric(output["rsi"], errors="coerce") <= self.rsi_buy_threshold)
        sell_cond = cross_down | (pd.to_numeric(output["rsi"], errors="coerce") >= self.rsi_sell_threshold)

        output.loc[buy_cond.fillna(False), "signal"] = "BUY"
        output.loc[sell_cond.fillna(False), "signal"] = "SELL"

        buy_count = int((output["signal"] == "BUY").sum())
        sell_count = int((output["signal"] == "SELL").sum())
        hold_count = int((output["signal"] == "HOLD").sum())
        latest_signal = str(output["signal"].iloc[-1]) if not output.empty else "HOLD"

        # Detect rows where signal changed from the previous row.
        signal_changes: List[Dict[str, Any]] = []
        monte_carlo_events: List[Dict[str, Any]] = []

        prev = None
        for row_idx, row in output.iterrows():
            current = row["signal"]
            if prev is not None and current != prev:
                change_entry: Dict[str, Any] = {
                    "date": str(row.get("Date", "")),
                    "from": prev,
                    "to": current,
                    "close": float(row["Close"]),
                }
                signal_changes.append(change_entry)

                if monte_carlo_fn is not None:
                    try:
                        loc = output.index.get_loc(row_idx)
                        history_slice = output.iloc[: loc + 1][["Date", "Close"]].copy()
                        mc_result = monte_carlo_fn(history_slice)
                        mc_meta = monte_carlo_meta or {}
                        monte_carlo_events.append(
                            {
                                **change_entry,
                                "mc_paths": mc_meta.get("mc_paths"),
                                "mc_days": mc_meta.get("mc_days"),
                                "mc_seed": mc_meta.get("mc_seed"),
                                "mc_start_price": mc_result.start_price,
                                "mc_expected_end_price": mc_result.expected_end_price,
                                "mc_p05": mc_result.p05,
                                "mc_p50": mc_result.p50,
                                "mc_p95": mc_result.p95,
                            }
                        )
                    except Exception as exc:
                        monte_carlo_events.append({**change_entry, "mc_error": str(exc)})

            prev = current

        return SignalRunResult(
            frame=output,
            buy_count=buy_count,
            sell_count=sell_count,
            hold_count=hold_count,
            latest_signal=latest_signal,
            signal_changes=signal_changes,
            monte_carlo_events=monte_carlo_events,
        )
