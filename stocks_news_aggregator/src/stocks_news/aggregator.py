from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .source import BUILTIN_SOURCES, NewsItem, NewsSource, YahooFinanceRssSource


class NewsAggregator:
    """
    Subclassable news aggregator for stock symbols and indices.

    Override any hook method to customize behavior:
    - build_sources()     : return the list of NewsSource instances to use
    - load_symbols()      : return a list of symbols to fetch for
    - fetch_for_symbol()  : custom fetch logic per symbol
    - filter_items()      : filter items after fetching
    - deduplicate()       : dedup logic across all sources and symbols
    - rank_items()        : sort/rank the final item list
    - run()               : full orchestration
    """

    def __init__(
        self,
        symbols: Optional[List[str]] = None,
        source_names: Optional[List[str]] = None,
        symbols_file: Optional[str | Path] = None,
        max_items_per_symbol: int = 30,
        timeout_seconds: int = 15,
        fetch_bodies: bool = False,
    ) -> None:
        self._init_symbols = symbols or []
        self._symbols_file = symbols_file
        self._source_names = source_names or ["yahoo_rss", "google_rss"]
        self.max_items_per_symbol = max_items_per_symbol
        self.timeout_seconds = timeout_seconds
        self.fetch_bodies = fetch_bodies

    # ------------------------------------------------------------------
    # Override hooks
    # ------------------------------------------------------------------

    def build_sources(self) -> List[NewsSource]:
        """Return list of NewsSource instances to use. Override to add custom sources."""
        sources: List[NewsSource] = []
        for name in self._source_names:
            cls = BUILTIN_SOURCES.get(name)
            if cls is None:
                raise ValueError(
                    f"Unknown source '{name}'. Available: {list(BUILTIN_SOURCES.keys())}"
                )
            instance = cls(fetch_bodies=self.fetch_bodies)
            instance.timeout_seconds = self.timeout_seconds
            sources.append(instance)
        return sources

    def load_symbols(self) -> List[str]:
        """Return merged, deduplicated symbol list from constructor args and file."""
        symbols = list(self._init_symbols)
        if self._symbols_file is not None:
            symbols.extend(self._load_symbols_from_file(self._symbols_file))
        return list(dict.fromkeys(s.upper().strip() for s in symbols if s.strip()))

    def fetch_for_symbol(self, symbol: str, sources: List[NewsSource]) -> List[NewsItem]:
        """Fetch from all sources for a single symbol. Override for custom fetch logic."""
        items: List[NewsItem] = []
        for source in sources:
            try:
                fetched = source.fetch(symbol)
                items.extend(fetched)
            except Exception:
                pass
        return items

    def filter_items(self, items: List[NewsItem], symbol: str) -> List[NewsItem]:
        """Filter items after fetching. Override to apply keyword/date filters."""
        return items[: self.max_items_per_symbol]

    def deduplicate(self, items: Iterable[NewsItem]) -> List[NewsItem]:
        """Deduplicate across symbols and sources by URL+title key."""
        seen: Dict[str, bool] = {}
        out: List[NewsItem] = []
        for item in items:
            key = item.unique_key()
            if key not in seen:
                seen[key] = True
                out.append(item)
        return out

    def rank_items(self, items: List[NewsItem]) -> List[NewsItem]:
        """Sort items. Override to apply custom ranking/scoring."""
        return items

    # ------------------------------------------------------------------
    # Orchestration
    # ------------------------------------------------------------------

    def run(self) -> Dict[str, Any]:
        """
        Fetch, filter, deduplicate, and rank news for all symbols.

        Returns a dict with:
        - generated_at_utc
        - symbols
        - sources
        - total_items
        - items: list of serialized NewsItem dicts
        """
        sources = self.build_sources()
        symbols = self.load_symbols()

        if not symbols:
            raise ValueError("No symbols provided. Use --symbols or --symbols-file.")

        all_items: List[NewsItem] = []
        per_symbol: Dict[str, int] = {}

        for symbol in symbols:
            fetched = self.fetch_for_symbol(symbol=symbol, sources=sources)
            filtered = self.filter_items(fetched, symbol=symbol)
            per_symbol[symbol] = len(filtered)
            all_items.extend(filtered)

        deduped = self.deduplicate(all_items)
        ranked = self.rank_items(deduped)

        return {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "symbols": symbols,
            "sources": [s.name for s in sources],
            "total_items": len(ranked),
            "per_symbol_raw_counts": per_symbol,
            "items": [self._item_to_dict(item) for item in ranked],
        }

    def save(self, result: Dict[str, Any], path: str | Path) -> None:
        """Serialize the run result to a JSON file."""
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(
            json.dumps(result, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _item_to_dict(self, item: NewsItem) -> Dict[str, Any]:
        return {
            "symbol": item.symbol,
            "source": item.source_name,
            "title": item.title,
            "url": item.url,
            "summary": item.summary,
            "published": item.published,
            "extra": item.extra,
        }

    def _load_symbols_from_file(self, path: str | Path) -> List[str]:
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"Symbols file not found: {path}")

        content = p.read_text(encoding="utf-8").strip()
        if not content:
            return []

        # JSON array or {"symbols": [...]} / {"tickers": [...]}
        is_json = p.suffix.lower() == ".json" or content.startswith("[") or content.startswith("{")
        if is_json:
            try:
                parsed = json.loads(content)
                if isinstance(parsed, list):
                    return [str(x).strip().upper() for x in parsed if str(x).strip()]
                if isinstance(parsed, dict):
                    for key in ("symbols", "tickers", "codes"):
                        value = parsed.get(key)
                        if isinstance(value, list):
                            return [str(x).strip().upper() for x in value if str(x).strip()]
                raise ValueError("JSON file must be a list or object with 'symbols', 'tickers', or 'codes' key")
            except json.JSONDecodeError:
                pass

        # Plain text: one per line or comma-separated; # = comment
        out: List[str] = []
        for line in content.splitlines():
            raw = line.strip()
            if not raw or raw.startswith("#"):
                continue
            for piece in raw.split(","):
                sym = piece.strip().upper()
                if sym:
                    out.append(sym)
        return out
