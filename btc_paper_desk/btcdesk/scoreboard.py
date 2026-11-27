"""Honest scoreboard: Brier, skips, fees, edge test vs market."""

from __future__ import annotations

import math
from typing import Any, Iterable, Optional


def brier_score(pairs: Iterable[tuple[float, int]]) -> Optional[float]:
    items = list(pairs)
    if not items:
        return None
    return sum((p - y) ** 2 for p, y in items) / len(items)


def log_score(pairs: Iterable[tuple[float, int]], eps: float = 1e-6) -> Optional[float]:
    items = list(pairs)
    if not items:
        return None
    total = 0.0
    for p, y in items:
        p = min(1 - eps, max(eps, float(p)))
        total += math.log(p if y == 1 else (1 - p))
    return total / len(items)


def build_scoreboard(calls: list[dict[str, Any]], *, edge_test_cfg: dict[str, Any]) -> dict[str, Any]:
    resolved = [c for c in calls if c.get("status") == "resolved" and c.get("decision") in ("CALL_UP", "CALL_DOWN")]
    open_calls = [c for c in calls if c.get("status") == "open"]
    skips = [c for c in calls if c.get("decision") == "SKIP"]
    blocks = [c for c in calls if c.get("decision") == "BLOCK"]
    wins = [c for c in resolved if c.get("won") is True]
    losses = [c for c in resolved if c.get("won") is False]
    pnl_values = [c.get("pnl_usd") for c in resolved if c.get("pnl_usd") is not None]
    fee_values = [c.get("fee_usd") for c in resolved if c.get("fee_usd") is not None]

    model_pairs: list[tuple[float, int]] = []
    market_pairs: list[tuple[float, int]] = []
    for c in resolved:
        y = 1 if c.get("outcome") == "Up" else 0
        mp = c.get("model_p_up")
        if mp is not None:
            model_pairs.append((float(mp), y))
        mi = c.get("market_p_up")
        if mi is not None:
            market_pairs.append((float(mi), y))

    model_brier = brier_score(model_pairs)
    market_brier = brier_score(market_pairs)
    realized_edges: list[float] = []
    for c in resolved:
        ask = c.get("entry_ask")
        if ask is None:
            continue
        realized_edges.append((1 if c.get("won") else 0) - float(ask))
    avg_realized_edge = (sum(realized_edges) / len(realized_edges)) if realized_edges else None

    min_n = int((edge_test_cfg or {}).get("min_resolved_calls") or 200)
    interim_n = int((edge_test_cfg or {}).get("interim_report_at") or 25)
    require_brier = bool((edge_test_cfg or {}).get("require_brier_better_than_market", True))
    min_avg_edge = float((edge_test_cfg or {}).get("min_avg_realized_edge") or 0.0)

    n = len(resolved)
    stopped = False
    stop_reason = None
    edge_test_status = "insufficient_n"
    if n >= min_n:
        model_beats_market = None
        if model_brier is not None and market_brier is not None:
            model_beats_market = model_brier < market_brier
        edge_ok = avg_realized_edge is not None and avg_realized_edge > min_avg_edge
        brier_ok = (not require_brier) or (model_beats_market is True)
        if edge_ok and brier_ok:
            edge_test_status = "pass"
        else:
            edge_test_status = "fail"
            stopped = True
            stop_reason = "STOPPED_NO_EDGE"
    elif n >= interim_n:
        edge_test_status = "interim"

    return {
        "n_calls_logged": len(calls),
        "n_open": len(open_calls),
        "n_resolved": n,
        "n_wins": len(wins),
        "n_losses": len(losses),
        "n_skips": len(skips),
        "n_blocks": len(blocks),
        "paper_pnl_usd": round(sum(pnl_values), 6) if pnl_values else 0.0,
        "fee_drag_usd": round(sum(fee_values), 6) if fee_values else 0.0,
        "model_brier": model_brier,
        "market_brier": market_brier,
        "model_log_score": log_score(model_pairs),
        "market_log_score": log_score(market_pairs),
        "avg_realized_edge": avg_realized_edge,
        "edge_test": {
            "status": edge_test_status,
            "min_resolved_calls": min_n,
            "interim_report_at": interim_n,
            "n_resolved": n,
            "STOPPED_NO_EDGE": stopped,
            "stop_reason": stop_reason,
            "model_beats_market_brier": (
                (model_brier < market_brier)
                if (model_brier is not None and market_brier is not None)
                else None
            ),
        },
    }
