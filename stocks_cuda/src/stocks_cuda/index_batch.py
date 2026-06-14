from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from .analysis import AnalysisResult
from .service import ColFinancialStockAnalysisService


class IndexBatchAnalyzer:
    """Subclassable batch runner for index analysis and Monte Carlo simulation."""

    def __init__(
        self,
        service: Optional[ColFinancialStockAnalysisService] = None,
        out_dir: str | Path = "_workdata",
        period: str = "2y",
        interval: str = "1d",
        prefer_gpu: bool = True,
        require_gpu: bool = True,
        window_sma: int = 20,
        window_vol: int = 20,
        window_rsi: int = 14,
    ) -> None:
        self.service = service or ColFinancialStockAnalysisService()
        self.out_dir = Path(out_dir)
        self.period = period
        self.interval = interval
        self.window_sma = window_sma
        self.window_vol = window_vol
        self.window_rsi = window_rsi

        self.backend = self.service.get_backend(prefer_gpu=prefer_gpu)
        if require_gpu and not self.backend.is_gpu:
            raise RuntimeError(
                "GPU backend required but unavailable. Install CuPy and ensure a CUDA device is available."
            )

    def get_indices(self) -> List[Dict[str, Any]]:
        return self.service.get_indices()

    def get_symbols(self, limit: int = 1000) -> List[Dict[str, Any]]:
        """Return all available symbols: both quotes and indices combined."""
        return self.service.get_market_data(limit=limit, offset=0)

    def get_index_code(self, index_row: Dict[str, Any]) -> str:
        for key in ("code", "symbol", "index"):
            value = index_row.get(key)
            if value:
                return str(value)
        raise ValueError(f"Unable to determine index code from row: {index_row}")

    def get_index_name(self, index_row: Dict[str, Any], fallback_code: str) -> str:
        name = index_row.get("name") or index_row.get("description") or fallback_code
        return str(name)

    def sanitize_name(self, value: str) -> str:
        return re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("_") or "unknown"

    def load_history(self, code: str) -> pd.DataFrame:
        return self.service.load_data(
            ticker=code,
            period=self.period,
            interval=self.interval,
            csv=None,
            json=None,
        )

    def run_analysis(self, frame: pd.DataFrame) -> AnalysisResult:
        return self.service.analyze(
            frame=frame,
            backend=self.backend,
            window_sma=self.window_sma,
            window_vol=self.window_vol,
            window_rsi=self.window_rsi,
        )

    def process_index(self, index_row: Dict[str, Any]) -> Dict[str, Any]:
        code = self.get_index_code(index_row)
        name = self.get_index_name(index_row, fallback_code=code)
        safe_code = self.sanitize_name(code)

        frame = self.load_history(code=code)
        analysis = self.run_analysis(frame=frame)

        index_dir = self.out_dir / "indices" / safe_code
        index_dir.mkdir(parents=True, exist_ok=True)

        analysis_path = index_dir / "analysis.csv"
        analysis.frame.to_csv(analysis_path, index=False)

        summary = {
            "code": code,
            "name": name,
            "rows": int(len(analysis.frame)),
            "latest_close": analysis.latest_close,
            "latest_sma": analysis.latest_sma,
            "latest_volatility": analysis.latest_volatility,
            "latest_rsi": analysis.latest_rsi,
            "annualized_return": analysis.annualized_return,
            "annualized_volatility": analysis.annualized_volatility,
            "analysis_path": str(analysis_path),
        }
        return summary

    def run(self, limit: Optional[int] = None) -> Dict[str, Any]:
        self.out_dir.mkdir(parents=True, exist_ok=True)

        indices = self.get_indices()
        if limit is not None:
            indices = indices[:limit]

        summaries: List[Dict[str, Any]] = []
        failures: List[Dict[str, Any]] = []

        for row in indices:
            code = str(row.get("code", row.get("symbol", row.get("index", "unknown"))))
            try:
                result = self.process_index(row)
                summaries.append(result)
            except Exception as exc:
                failures.append({"code": code, "error": str(exc)})

        summary_csv = self.out_dir / "index_analysis_montecarlo_summary.csv"
        pd.DataFrame(summaries).to_csv(summary_csv, index=False)

        failures_json = self.out_dir / "index_failures.json"
        failures_json.write_text(json.dumps(failures, indent=2), encoding="utf-8")

        run_meta = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "backend": self.backend.name,
            "is_gpu": self.backend.is_gpu,
            "period": self.period,
            "interval": self.interval,
            "processed": len(summaries),
            "failed": len(failures),
            "summary_csv": str(summary_csv),
            "failures_json": str(failures_json),
        }

        run_meta_path = self.out_dir / "run_meta.json"
        run_meta_path.write_text(json.dumps(run_meta, indent=2), encoding="utf-8")

        return run_meta

    def parse_ticker_list(self, ticker_list: Optional[str]) -> List[str]:
        if not ticker_list:
            return []
        return [item.strip().upper() for item in ticker_list.split(",") if item.strip()]

    def load_tickers_from_file(self, tickers_file: str | Path) -> List[str]:
        path = Path(tickers_file)
        if not path.exists():
            raise FileNotFoundError(f"Ticker list file not found: {tickers_file}")

        content = path.read_text(encoding="utf-8").strip()
        if not content:
            return []

        # JSON file support:
        # 1) ["PSEI", "FIN"]
        # 2) {"tickers": ["PSEI", "FIN"]}
        is_json_candidate = path.suffix.lower() == ".json" or content.startswith("[") or content.startswith("{")
        if is_json_candidate:
            try:
                parsed = json.loads(content)
                if isinstance(parsed, list):
                    return [str(item).strip().upper() for item in parsed if str(item).strip()]
                if isinstance(parsed, dict):
                    tickers_value = parsed.get("tickers", [])
                    if not isinstance(tickers_value, list):
                        raise ValueError("JSON key 'tickers' must be a list")
                    return [str(item).strip().upper() for item in tickers_value if str(item).strip()]
                raise ValueError("JSON ticker file must be a list or an object with key 'tickers'")
            except json.JSONDecodeError:
                # Fall back to plain text parsing when content is not valid JSON.
                pass

        lines = content.splitlines()
        tickers: List[str] = []
        for line in lines:
            raw = line.strip()
            if not raw or raw.startswith("#"):
                continue
            # Support one ticker per line or comma-separated values per line.
            for piece in raw.split(","):
                symbol = piece.strip().upper()
                if symbol:
                    tickers.append(symbol)
        return tickers

    def merge_ticker_targets(
        self,
        ticker_list: Optional[str] = None,
        tickers_file: Optional[str | Path] = None,
    ) -> List[str]:
        symbols = self.parse_ticker_list(ticker_list)
        if tickers_file is not None:
            symbols.extend(self.load_tickers_from_file(tickers_file))

        # De-duplicate while preserving order.
        deduped: List[str] = []
        seen = set()
        for symbol in symbols:
            if symbol not in seen:
                seen.add(symbol)
                deduped.append(symbol)
        return deduped

    def filter_indices_by_tickers(
        self,
        indices: List[Dict[str, Any]],
        target_tickers: List[str],
    ) -> List[Dict[str, Any]]:
        if not target_tickers:
            return indices

        target_set = {item.upper() for item in target_tickers}
        filtered: List[Dict[str, Any]] = []
        for row in indices:
            code = str(row.get("code", row.get("symbol", row.get("index", "")))).upper()
            if code in target_set:
                filtered.append(row)
        return filtered

    def run_for_tickers(
        self,
        ticker_list: Optional[str] = None,
        tickers_file: Optional[str | Path] = None,
        limit: Optional[int] = None,
    ) -> Dict[str, Any]:
        self.out_dir.mkdir(parents=True, exist_ok=True)

        target_tickers = self.merge_ticker_targets(ticker_list=ticker_list, tickers_file=tickers_file)
        # Use full symbol pool (quotes + indices) so stock codes work alongside index codes.
        source = self.get_symbols() if target_tickers else self.get_indices()
        indices = self.filter_indices_by_tickers(indices=source, target_tickers=target_tickers)
        if limit is not None:
            indices = indices[:limit]

        summaries: List[Dict[str, Any]] = []
        failures: List[Dict[str, Any]] = []

        for row in indices:
            code = str(row.get("code", row.get("symbol", row.get("index", "unknown"))))
            try:
                result = self.process_index(row)
                summaries.append(result)
            except Exception as exc:
                failures.append({"code": code, "error": str(exc)})

        summary_csv = self.out_dir / "index_analysis_montecarlo_summary.csv"
        pd.DataFrame(summaries).to_csv(summary_csv, index=False)

        failures_json = self.out_dir / "index_failures.json"
        failures_json.write_text(json.dumps(failures, indent=2), encoding="utf-8")

        run_meta = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "backend": self.backend.name,
            "is_gpu": self.backend.is_gpu,
            "period": self.period,
            "interval": self.interval,
            "processed": len(summaries),
            "failed": len(failures),
            "requested_tickers": target_tickers,
            "summary_csv": str(summary_csv),
            "failures_json": str(failures_json),
        }

        run_meta_path = self.out_dir / "run_meta.json"
        run_meta_path.write_text(json.dumps(run_meta, indent=2), encoding="utf-8")

        return run_meta


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run GPU analysis and Monte Carlo for all available COL indices.",
    )
    parser.add_argument("--out-dir", default="_workdata", help="Output directory for generated files.")
    parser.add_argument("--period", default="2y", help="History period used for index data loading.")
    parser.add_argument("--interval", default="1d", help="Data interval, e.g. 1d, 1w, 1m.")
    parser.add_argument("--window-sma", type=int, default=20, help="SMA rolling window.")
    parser.add_argument("--window-vol", type=int, default=20, help="Volatility rolling window.")
    parser.add_argument("--window-rsi", type=int, default=14, help="RSI rolling window.")
    parser.add_argument("--limit", type=int, default=None, help="Optional limit for number of indices.")
    parser.add_argument(
        "--tickers",
        default=None,
        help="Optional comma-separated ticker list to process, e.g. PSEI,FIN,IND.",
    )
    parser.add_argument(
        "--tickers-file",
        default=None,
        help="Optional path to ticker list file (one ticker per line, comma-separated, or JSON list).",
    )
    parser.add_argument(
        "--quotes-limit",
        type=int,
        default=1000,
        help="Max quotes to fetch when searching across all symbols (default 1000).",
    )
    parser.add_argument(
        "--allow-cpu",
        action="store_true",
        help="Allow CPU fallback if GPU is unavailable.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    analyzer = IndexBatchAnalyzer(
        out_dir=args.out_dir,
        period=args.period,
        interval=args.interval,
        prefer_gpu=True,
        require_gpu=not args.allow_cpu,
        window_sma=args.window_sma,
        window_vol=args.window_vol,
        window_rsi=args.window_rsi,
    )
    result = analyzer.run_for_tickers(
        ticker_list=args.tickers,
        tickers_file=args.tickers_file,
        limit=args.limit,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
