"""Settle open paper CALL_UP / CALL_DOWN against Polymarket resolution or BTC candles."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from btcdesk import ledger
from btcdesk.config import merge_config
from btcdesk.fees import paper_pnl
from btcdesk.httputil import HttpClient
from btcdesk.markets import fetch_market_by_slug, summarize_market
from btcdesk.scoreboard import build_scoreboard
from btcdesk.spot import candle_close_at_or_before, fetch_candles_1m


def settle_open_calls(
    data_dir: Path,
    bu: dict[str, Any],
    *,
    http: Optional[HttpClient] = None,
) -> list[dict[str, Any]]:
    bu = merge_config(bu)
    http = http or HttpClient()
    base = bu.get("gamma_base") or "https://gamma-api.polymarket.com"
    calls = ledger.load_calls(data_dir)
    actions: list[dict[str, Any]] = []
    changed = False
    candles_res = fetch_candles_1m(http, limit=200, preferred=(bu.get("model") or {}).get("candle_source_order"))

    for c in calls:
        if c.get("status") != "open" or c.get("decision") not in ("CALL_UP", "CALL_DOWN"):
            continue
        slug = c.get("slug")
        if not slug:
            continue
        outcome = None
        source = None
        mres = fetch_market_by_slug(http, base, slug)
        if mres.ok() and isinstance(mres.data, dict):
            summary = summarize_market(mres.data)
            if summary.get("resolved_outcome"):
                outcome = summary["resolved_outcome"]
                source = "polymarket_gamma"
            elif not summary.get("closed"):
                actions.append({"call_id": c.get("call_id"), "action": "still_open", "slug": slug})
                continue
        if outcome is None and candles_res.ok() and c.get("window_ts") is not None:
            window_seconds = int(bu.get("window_minutes") or 15) * 60
            ts = int(c["window_ts"])
            opens = candles_res.data["open_times"]
            closes = candles_res.data["closes"]
            w_open = c.get("window_open") or candle_close_at_or_before(opens, closes, ts)
            w_end = candle_close_at_or_before(opens, closes, ts + window_seconds)
            if w_open is not None and w_end is not None:
                outcome = "Up" if float(w_end) >= float(w_open) else "Down"
                source = "btc_candles_fallback"
            else:
                c["settle_error"] = "candles_incomplete"
                actions.append({"call_id": c.get("call_id"), "action": "unavailable", "error": "candles_incomplete"})
                changed = True
                continue
        if outcome is None:
            c["settle_error"] = (mres.error or "resolution_unavailable")
            actions.append({"call_id": c.get("call_id"), "action": "unavailable", "error": c["settle_error"]})
            changed = True
            continue

        won = (c["decision"] == "CALL_UP" and outcome == "Up") or (
            c["decision"] == "CALL_DOWN" and outcome == "Down"
        )
        pnl = paper_pnl(
            won=won,
            entry_ask=float(c["entry_ask"]),
            size_usd=float(c.get("position_size_usd") or bu.get("position_size_usd") or 35),
            fee_rate=float(bu.get("fee_rate") or 0.05),
        )
        c["status"] = "resolved"
        c["outcome"] = outcome
        c["outcome_source"] = source
        c["won"] = won
        c["resolved_at"] = ledger.iso()
        c["pnl_usd"] = pnl.get("pnl_usd")
        c["fee_usd"] = pnl.get("fee_usd")
        c["shares"] = pnl.get("shares")
        c["pnl_detail"] = pnl
        changed = True
        actions.append({
            "call_id": c.get("call_id"),
            "action": "resolved",
            "slug": slug,
            "outcome": outcome,
            "won": won,
            "pnl_usd": c["pnl_usd"],
        })

    if changed:
        ledger.save_calls(data_dir, calls)
        board = build_scoreboard(calls, edge_test_cfg=bu.get("edge_test") or {})
        state = ledger.load_state(data_dir)
        if board["edge_test"].get("STOPPED_NO_EDGE"):
            state["STOPPED_NO_EDGE"] = True
        state["edge_test"] = board["edge_test"]
        ledger.save_state(data_dir, state)
    return actions
