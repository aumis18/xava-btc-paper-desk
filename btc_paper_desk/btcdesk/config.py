"""Defaults for the cut-down BTC paper desk."""

from __future__ import annotations

import copy
from typing import Any

DEFAULTS: dict[str, Any] = {
    "timezone": "America/Creston",
    "window_minutes": 15,
    "slug_prefix": "btc-updown-15m",
    "gamma_base": "https://gamma-api.polymarket.com",
    "position_size_usd": 35.0,
    "position_size_usd_min": 25.0,
    "position_size_usd_max": 50.0,
    "min_edge": 0.04,
    # Polymarket documented crypto taker fee: shares * 0.05 * p * (1-p).
    "fee_rate": 0.05,
    "extra_spread_buffer": 0.01,
    "min_seconds_remaining": 180,
    "loss_pause_hours": 2.0,
    "max_paper_calls_per_day": 10,
    "max_daily_loss_usd": 105.0,
    "model": {
        "candle_source_order": ["binance", "coinbase", "kraken"],
        "lookback_candles": 120,
        "n_paths": 2000,
        "seed": 42,
        "assumption": (
            "Approximate Polymarket TWAP resolution with end_spot >= window_open_spot; "
            "paths are bootstrap resamples of recent 1-minute log returns. Not a claim "
            "of edge until the scoreboard edge test passes."
        ),
    },
    "edge_test": {
        "min_resolved_calls": 200,
        "interim_report_at": 25,
        "require_brier_better_than_market": True,
        "min_avg_realized_edge": 0.0,
    },
}


def merge_config(user: dict[str, Any] | None = None) -> dict[str, Any]:
    out = copy.deepcopy(DEFAULTS)
    for k, v in (user or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            merged = dict(out[k])
            merged.update(v)
            out[k] = merged
        else:
            out[k] = v
    return out
