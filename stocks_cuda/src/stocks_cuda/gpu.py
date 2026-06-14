from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class Backend:
    xp: Any
    name: str
    is_gpu: bool


def get_backend(prefer_gpu: bool = True) -> Backend:
    """Return CuPy backend when available and requested, else NumPy backend."""
    if prefer_gpu:
        try:
            import cupy as cp  # type: ignore

            device_count = cp.cuda.runtime.getDeviceCount()
            if device_count > 0:
                return Backend(xp=cp, name=f"cupy (CUDA devices: {device_count})", is_gpu=True)
        except Exception:
            pass
    return Backend(xp=np, name="numpy (CPU)", is_gpu=False)


def to_numpy(array: Any) -> np.ndarray:
    """Safely convert CuPy/NumPy array to NumPy array."""
    try:
        import cupy as cp  # type: ignore

        if isinstance(array, cp.ndarray):
            return cp.asnumpy(array)
    except Exception:
        pass
    return np.asarray(array)


def rolling_mean(values: Any, window: int, xp: Any) -> Any:
    if window <= 0:
        raise ValueError("window must be > 0")
    if values.shape[0] < window:
        return xp.full(values.shape[0], xp.nan)

    csum = xp.cumsum(values, dtype=xp.float64)
    out = xp.full(values.shape[0], xp.nan, dtype=xp.float64)
    out[window - 1] = csum[window - 1] / window
    if values.shape[0] > window:
        out[window:] = (csum[window:] - csum[:-window]) / window
    return out


def rolling_std(values: Any, window: int, xp: Any) -> Any:
    if window <= 0:
        raise ValueError("window must be > 0")
    mean = rolling_mean(values, window, xp)
    mean_sq = rolling_mean(values * values, window, xp)
    variance = mean_sq - mean * mean
    variance = xp.maximum(variance, 0.0)
    return xp.sqrt(variance)


def compute_rsi(close: Any, window: int, xp: Any) -> Any:
    if window <= 0:
        raise ValueError("window must be > 0")
    if close.shape[0] < 2:
        return xp.full(close.shape[0], xp.nan)

    delta = close[1:] - close[:-1]
    gain = xp.maximum(delta, 0.0)
    loss = xp.maximum(-delta, 0.0)

    avg_gain = rolling_mean(gain, window, xp)
    avg_loss = rolling_mean(loss, window, xp)

    rs = avg_gain / (avg_loss + 1e-12)
    rsi_core = 100.0 - (100.0 / (1.0 + rs))

    rsi = xp.full(close.shape[0], xp.nan)
    rsi[1:] = rsi_core
    return rsi
