"""Public BTC spot and 1-minute candles. Read-only, no keys."""

from __future__ import annotations

from typing import Any, Optional

from btcdesk.httputil import HttpClient, HttpResult


def fetch_spot(http: HttpClient) -> HttpResult:
    sources = [
        ("coinbase", "https://api.coinbase.com/v2/prices/BTC-USD/spot", _parse_coinbase_spot),
        ("binance", "https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT", _parse_binance_spot),
        ("kraken", "https://api.kraken.com/0/public/Ticker?pair=XBTUSD", _parse_kraken_spot),
    ]
    errors: list[str] = []
    for name, url, parser in sources:
        res = http.get(url, source=f"btc.spot.{name}")
        if not res.ok():
            errors.append(f"{name}:{res.error or res.status}")
            continue
        try:
            price = parser(res.data)
        except (TypeError, ValueError, KeyError) as exc:
            errors.append(f"{name}:parse:{exc}")
            continue
        if price is None or price <= 0:
            errors.append(f"{name}:bad_price")
            continue
        return HttpResult(
            source=res.source,
            status="ok",
            http_status=res.http_status,
            data={"price": price, "venue": name},
        )
    return HttpResult(source="btc.spot", status="unavailable", error="all_spot_venues_failed:" + ",".join(errors))


def _parse_coinbase_spot(data: Any) -> float:
    return float(data["data"]["amount"])


def _parse_binance_spot(data: Any) -> float:
    return float(data["price"])


def _parse_kraken_spot(data: Any) -> float:
    result = data["result"]
    key = next(iter(result))
    return float(result[key]["c"][0])


def fetch_candles_1m(http: HttpClient, *, limit: int = 120, preferred: Optional[list[str]] = None) -> HttpResult:
    order = preferred or ["binance", "coinbase", "kraken"]
    errors: list[str] = []
    for name in order:
        if name == "binance":
            url = f"https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1m&limit={int(limit)}"
            res = http.get(url, source="btc.candles.binance")
            if not res.ok():
                errors.append(f"binance:{res.error or res.status}")
                continue
            closes, opens_ts = _binance_closes(res.data)
        elif name == "coinbase":
            url = "https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=60"
            res = http.get(url, source="btc.candles.coinbase")
            if not res.ok():
                errors.append(f"coinbase:{res.error or res.status}")
                continue
            closes, opens_ts = _coinbase_closes(res.data, limit=limit)
        elif name == "kraken":
            url = "https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1"
            res = http.get(url, source="btc.candles.kraken")
            if not res.ok():
                errors.append(f"kraken:{res.error or res.status}")
                continue
            closes, opens_ts = _kraken_closes(res.data, limit=limit)
        else:
            continue
        if len(closes) < 10:
            errors.append(f"{name}:too_few")
            continue
        return HttpResult(
            source=res.source,
            status="ok",
            http_status=res.http_status,
            data={"closes": closes, "open_times": opens_ts, "venue": name},
        )
    return HttpResult(source="btc.candles", status="unavailable", error="all_candle_venues_failed:" + ",".join(errors))


def _binance_closes(data: Any) -> tuple[list[float], list[int]]:
    closes = [float(row[4]) for row in data]
    times = [int(row[0]) // 1000 for row in data]
    return closes, times


def _coinbase_closes(data: Any, *, limit: int) -> tuple[list[float], list[int]]:
    rows = sorted(data, key=lambda r: r[0])[-limit:]
    closes = [float(r[4]) for r in rows]
    times = [int(r[0]) for r in rows]
    return closes, times


def _kraken_closes(data: Any, *, limit: int) -> tuple[list[float], list[int]]:
    result = data["result"]
    key = next(k for k in result if k != "last")
    rows = result[key][-limit:]
    closes = [float(r[4]) for r in rows]
    times = [int(r[0]) for r in rows]
    return closes, times


def candle_close_at_or_before(open_times: list[int], closes: list[float], ts: int) -> Optional[float]:
    best = None
    for t, c in zip(open_times, closes):
        if t <= ts:
            best = c
        else:
            break
    return best
