from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class ColFinancialClient:
    """
    Subclassable client for COL Financial charting endpoints.

    Endpoint behavior is based on the JS implementation in col_financial_study.
    Override hook methods to customize auth headers, parsing, and response shape.
    """

    def __init__(
        self,
        base_url: str = "https://pro.colfinancial.com/test/charting",
        app_key: str = "cGKGGnqpv8pmCqHRuEDAXUna9lxImsgc",
        timeout_seconds: int = 30,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.app_key = app_key
        self.timeout_seconds = timeout_seconds

    def build_headers(self) -> Dict[str, str]:
        """Override this to provide custom auth/session headers."""
        return {
            "Accept": "application/json",
            "col-app-key": self.app_key,
        }

    def request_json(self, path: str, params: Optional[Dict[str, Any]] = None) -> Any:
        query = f"?{urlencode(params)}" if params else ""
        url = f"{self.base_url}/{path.lstrip('/')}{query}"
        request = Request(url, headers=self.build_headers(), method="GET")

        with urlopen(request, timeout=self.timeout_seconds) as response:
            payload = response.read().decode("utf-8")
            return json.loads(payload)

    def transform_quote(self, quote: Dict[str, Any]) -> Dict[str, Any]:
        """Override to map/normalize quote fields."""
        return quote

    def transform_index(self, index_row: Dict[str, Any]) -> Dict[str, Any]:
        """Override to map/normalize index fields."""
        row = dict(index_row)
        row.setdefault("fluctuation", 1)
        return row

    def transform_bar(self, row: Dict[str, Any], resolution: str) -> Dict[str, Any]:
        """Override to map provider bar payload to canonical OHLC shape."""
        timestamp_raw = int(row["timestamp"])
        output = {
            "time": self._bar_time_ms(timestamp_raw, resolution),
            "open": float(row["open"]),
            "high": float(row["high"]),
            "low": float(row["low"]),
            "close": float(row["close"]),
        }
        if "volume" in row and row["volume"] is not None:
            output["volume"] = float(row["volume"])
        return output

    def get_quotes(self, limit: int = 500, offset: int = 0) -> List[Dict[str, Any]]:
        payload = self.request_json("quotes", params={"limit": limit, "offset": offset})
        return [self.transform_quote(item) for item in payload]

    def get_indices(self) -> List[Dict[str, Any]]:
        payload = self.request_json("indices")
        return [self.transform_index(item) for item in payload]

    def get_market_data(self, limit: int = 500, offset: int = 0) -> List[Dict[str, Any]]:
        quotes = self.get_quotes(limit=limit, offset=offset)
        indices = self.get_indices()
        return [*quotes, *indices]

    def resolve_symbol_id(self, code: str, market_data: Optional[Iterable[Dict[str, Any]]] = None) -> int:
        """
        Resolve symbol id from quote/index code.

        Override if your downstream project uses a different lookup strategy.
        """
        source = list(market_data) if market_data is not None else self.get_market_data()
        matched = next((item for item in source if item.get("code") == code), None)
        if matched is None or matched.get("id") is None:
            raise ValueError(f"Symbol code not found or missing id: {code}")
        return int(matched["id"])

    def get_historical_data(
        self,
        symbol_id: int,
        resolution: str = "1D",
        from_unix: Optional[int] = None,
        to_unix: Optional[int] = None,
        countback: int = 300,
        first_data_request: bool = False,
    ) -> Dict[str, Any]:
        """
        Fetch historical bars and return {'bars': [...], 'meta': {...}}.

        from_unix/to_unix may be in seconds or milliseconds.
        """
        to_ms = self._format_timestamp(to_unix if to_unix is not None else int(datetime.now().timestamp()))
        from_ms = self._format_timestamp(
            from_unix if from_unix is not None else int(datetime(1970, 1, 1, tzinfo=timezone.utc).timestamp())
        )

        from_param = from_ms - (86400000 * 7)
        if resolution != "1D":
            from_param = from_ms - (86400000 * 3)

        params = {
            "resolution": resolution,
            "from": int(datetime(1970, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
            if first_data_request
            else from_param,
            "to": to_ms,
            "countback": countback,
        }

        payload = self.request_json(f"quotes/{symbol_id}/chart", params=params)
        bars = [self.transform_bar(row, resolution=resolution) for row in payload]
        bars.sort(key=lambda x: x["time"])

        filtered = self.filter_bars(bars, from_ms=from_ms, to_ms=to_ms, first_data_request=first_data_request)
        return {
            "bars": filtered["bars"],
            "meta": filtered["meta"],
        }

    def get_historical_data_by_code(
        self,
        code: str,
        resolution: str = "1D",
        from_unix: Optional[int] = None,
        to_unix: Optional[int] = None,
        countback: int = 300,
        first_data_request: bool = False,
    ) -> Dict[str, Any]:
        symbol_id = self.resolve_symbol_id(code)
        return self.get_historical_data(
            symbol_id=symbol_id,
            resolution=resolution,
            from_unix=from_unix,
            to_unix=to_unix,
            countback=countback,
            first_data_request=first_data_request,
        )

    def _format_timestamp(self, value: int) -> int:
        # Mirror JS behavior: if value looks like seconds, convert to ms.
        minimum_timestamp_ms = 10000000000
        return int(value) * 1000 if int(value) < minimum_timestamp_ms else int(value)

    def _bar_time_ms(self, timestamp_raw: int, resolution: str) -> int:
        if resolution == "1D":
            return self._get_timeless_timestamp(timestamp_raw)
        return timestamp_raw * 1000

    def _get_timeless_timestamp(self, timestamp_raw: int) -> int:
        ms = self._format_timestamp(timestamp_raw)
        date = datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
        timeless = datetime(date.year, date.month, date.day, tzinfo=timezone.utc)
        return int(timeless.timestamp() * 1000)

    def filter_bars(
        self,
        bars: List[Dict[str, Any]],
        from_ms: int,
        to_ms: int,
        first_data_request: bool = False,
    ) -> Dict[str, Any]:
        lower_bound = int(datetime(1970, 1, 1, tzinfo=timezone.utc).timestamp() * 1000) if first_data_request else from_ms
        in_range = [bar for bar in bars if lower_bound <= int(bar["time"]) <= to_ms]

        # De-duplicate by time and preserve order.
        dedup: Dict[int, Dict[str, Any]] = {}
        for bar in in_range:
            dedup[int(bar["time"])] = bar
        cleaned = [bar for _, bar in sorted(dedup.items(), key=lambda x: x[0])]

        if not cleaned:
            older = [bar for bar in bars if int(bar["time"]) < from_ms]
            if older:
                return {
                    "bars": [],
                    "meta": {
                        "noData": True,
                        "nextTime": int(older[-1]["time"]),
                    },
                }
            return {"bars": [], "meta": {"noData": True}}

        non_zero_close = [bar for bar in cleaned if float(bar.get("close", 0)) != 0.0]
        return {
            "bars": non_zero_close,
            "meta": {"noData": False},
        }
