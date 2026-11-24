"""Read-only Polymarket Gamma helpers for BTC up/down 15m markets."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any, Optional

from btcdesk.httputil import HttpClient, HttpResult


def window_start_ts(now: Optional[float] = None, window_seconds: int = 900) -> int:
    t = int(now if now is not None else time.time())
    return (t // window_seconds) * window_seconds


def slug_for_ts(ts: int, prefix: str = "btc-updown-15m") -> str:
    return f"{prefix}-{int(ts)}"


def parse_outcome_prices(market: dict[str, Any]) -> dict[str, Any]:
    """Extract Up/Down asks and implied probs. Missing -> None, never invented."""
    outcomes_raw = market.get("outcomes")
    prices_raw = market.get("outcomePrices")
    outcomes: list[str] = []
    prices: list[Optional[float]] = []
    try:
        if isinstance(outcomes_raw, str):
            outcomes = json.loads(outcomes_raw)
        elif isinstance(outcomes_raw, list):
            outcomes = [str(x) for x in outcomes_raw]
    except (TypeError, ValueError, json.JSONDecodeError):
        outcomes = []
    try:
        if isinstance(prices_raw, str):
            prices = [float(x) for x in json.loads(prices_raw)]
        elif isinstance(prices_raw, list):
            prices = [float(x) for x in prices_raw]
    except (TypeError, ValueError, json.JSONDecodeError):
        prices = []

    p_up = p_down = None
    if len(outcomes) == len(prices) and len(outcomes) >= 2:
        for name, px in zip(outcomes, prices):
            if name.lower() == "up":
                p_up = px
            elif name.lower() == "down":
                p_down = px

    def _f(v: Any) -> Optional[float]:
        try:
            return float(v) if v is not None else None
        except (TypeError, ValueError):
            return None

    best_ask_f = _f(market.get("bestAsk"))
    best_bid_f = _f(market.get("bestBid"))
    ask_up = best_ask_f if best_ask_f is not None else p_up
    ask_down = (1.0 - best_bid_f) if best_bid_f is not None else p_down

    resolved = None
    if market.get("umaResolutionStatus") == "resolved" or market.get("closed"):
        if p_up == 1.0 or (p_up is not None and p_up > 0.99 and (p_down is None or p_down < 0.01)):
            resolved = "Up"
        elif p_down == 1.0 or (p_down is not None and p_down > 0.99 and (p_up is None or p_up < 0.01)):
            resolved = "Down"

    return {
        "outcomes": outcomes,
        "outcome_prices": prices,
        "market_p_up": p_up,
        "market_p_down": p_down,
        "ask_up": ask_up,
        "ask_down": ask_down,
        "best_ask": best_ask_f,
        "best_bid": best_bid_f,
        "resolved_outcome": resolved,
        "ask_source": "gamma_bestAsk_bid_or_outcomePrices_proxy",
    }


def fetch_market_by_slug(http: HttpClient, base: str, slug: str) -> HttpResult:
    url = f"{base.rstrip('/')}/markets/slug/{slug}"
    return http.get(url, source=f"polymarket.gamma.market:{slug}")


def summarize_market(raw: dict[str, Any]) -> dict[str, Any]:
    parsed = parse_outcome_prices(raw)
    return {
        "slug": raw.get("slug"),
        "question": raw.get("question"),
        "condition_id": raw.get("conditionId"),
        "active": raw.get("active"),
        "closed": raw.get("closed"),
        "uma_resolution_status": raw.get("umaResolutionStatus"),
        "end_date": raw.get("endDate") or raw.get("end_date"),
        "event_start_time": raw.get("eventStartTime") or raw.get("startDate"),
        "liquidity": raw.get("liquidityNum") or raw.get("liquidity"),
        "volume": raw.get("volumeNum") or raw.get("volume"),
        **parsed,
    }


def seconds_remaining(end_date_iso: Optional[str], now: Optional[datetime] = None) -> Optional[float]:
    if not end_date_iso:
        return None
    try:
        end = datetime.fromisoformat(end_date_iso.replace("Z", "+00:00"))
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    n = now or datetime.now(timezone.utc)
    return (end - n).total_seconds()


def parse_window_open_time(event_start_iso: Optional[str]) -> Optional[datetime]:
    if not event_start_iso:
        return None
    try:
        dt = datetime.fromisoformat(event_start_iso.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None
