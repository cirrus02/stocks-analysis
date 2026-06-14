from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from .gpu import Backend, compute_rsi, rolling_mean, rolling_std, to_numpy


@dataclass
class AnalysisResult:
    frame: pd.DataFrame
    latest_close: float
    latest_sma: float
    latest_volatility: float
    latest_rsi: float
    annualized_return: float
    annualized_volatility: float


@dataclass
class SimulationResult:
    backend: str
    start_price: float
    expected_end_price: float
    p05: float
    p50: float
    p95: float


def run_indicator_analysis(
    frame: pd.DataFrame,
    backend: Backend,
    window_sma: int = 20,
    window_vol: int = 20,
    window_rsi: int = 14,
) -> AnalysisResult:
    close_np = frame["Close"].to_numpy(dtype=np.float64)
    xp = backend.xp
    close = xp.asarray(close_np, dtype=xp.float64)

    log_returns = xp.full(close.shape[0], xp.nan, dtype=xp.float64)
    log_returns[1:] = xp.log(close[1:] / close[:-1])

    sma = rolling_mean(close, window_sma, xp)
    rolling_vol = rolling_std(log_returns[1:], window_vol, xp)
    vol = xp.full(close.shape[0], xp.nan, dtype=xp.float64)
    vol[1:] = rolling_vol
    rsi = compute_rsi(close, window_rsi, xp)

    result = frame.copy()
    result["log_return"] = to_numpy(log_returns)
    result["sma"] = to_numpy(sma)
    result["volatility"] = to_numpy(vol)
    result["rsi"] = to_numpy(rsi)

    valid_returns = result["log_return"].dropna()
    ann_return = float(valid_returns.mean() * 252) if not valid_returns.empty else float("nan")
    ann_vol = float(valid_returns.std(ddof=0) * np.sqrt(252)) if not valid_returns.empty else float("nan")

    return AnalysisResult(
        frame=result,
        latest_close=float(result["Close"].iloc[-1]),
        latest_sma=float(result["sma"].iloc[-1]),
        latest_volatility=float(result["volatility"].iloc[-1]),
        latest_rsi=float(result["rsi"].iloc[-1]),
        annualized_return=ann_return,
        annualized_volatility=ann_vol,
    )


def run_monte_carlo(
    frame: pd.DataFrame,
    backend: Backend,
    paths: int = 20000,
    days: int = 30,
    seed: int = 42,
) -> SimulationResult:
    if paths <= 0 or days <= 0:
        raise ValueError("paths and days must be > 0")

    close_np = frame["Close"].to_numpy(dtype=np.float64)
    returns_np = np.diff(np.log(close_np))
    if returns_np.size == 0:
        raise ValueError("Not enough price points to estimate returns")

    mu = float(np.mean(returns_np))
    sigma = float(np.std(returns_np))
    start_price = float(close_np[-1])

    xp = backend.xp
    if backend.is_gpu:
        xp.random.seed(seed)
    else:
        np.random.seed(seed)

    dt = 1.0 / 252.0
    drift = (mu - 0.5 * sigma * sigma) * dt
    shock_scale = sigma * np.sqrt(dt)

    shocks = xp.random.normal(loc=0.0, scale=1.0, size=(paths, days)).astype(xp.float64)
    increments = drift + shock_scale * shocks
    log_path = xp.cumsum(increments, axis=1)
    terminal = start_price * xp.exp(log_path[:, -1])

    terminal_np = to_numpy(terminal)
    return SimulationResult(
        backend=backend.name,
        start_price=start_price,
        expected_end_price=float(np.mean(terminal_np)),
        p05=float(np.percentile(terminal_np, 5)),
        p50=float(np.percentile(terminal_np, 50)),
        p95=float(np.percentile(terminal_np, 95)),
    )
