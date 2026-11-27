"""One paper pass: snapshot, decide CALL_UP / CALL_DOWN / SKIP / BLOCK, optional settle."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from btcdesk import ledger
from btcdesk.config import merge_config
from btcdesk.fees import pick_side
from btcdesk.gates import entry_allowed, fixed_size_usd
from btcdesk.httputil import HttpClient, HttpResult
from btcdesk.markets import (
    fetch_market_by_slug,
    parse_window_open_time,
    seconds_remaining,
    slug_for_ts,
    summarize_market,
    window_start_ts,
)
from btcdesk.model import monte_carlo_p_up
from btcdesk.rationale import write_daily_summary, write_rationale
from btcdesk.scoreboard import build_scoreboard
from btcdesk.spot import candle_close_at_or_before, fetch_candles_1m, fetch_spot
from shared.xava_llm import XavaLLM, aggregate_usage, usage_record


def run_once(
    data_dir: Path,
    bu: Optional[dict[str, Any]] = None,
    *,
    http: Optional[HttpClient] = None,
    now: Optional[datetime] = None,
    settle_after: bool = True,
    llm: Optional[XavaLLM] = None,
    market_summary: Optional[dict[str, Any]] = None,
    spot_res: Optional[HttpResult] = None,
    candles_res: Optional[HttpResult] = None,
) -> dict[str, Any]:
    """Live or injected-data paper pass. Never places a real bet."""
    bu = merge_config(bu)
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    http = http or HttpClient()
    now = now or datetime.now(timezone.utc)
    now_ts = now.timestamp()

    state = ledger.load_state(data_dir)
    calls = ledger.load_calls(data_dir)
    board = build_scoreboard(calls, edge_test_cfg=bu.get("edge_test") or {})
    if board["edge_test"].get("STOPPED_NO_EDGE"):
        state["STOPPED_NO_EDGE"] = True
        state["edge_test"] = board["edge_test"]
        ledger.save_state(data_dir, state)

    window_seconds = int(bu.get("window_minutes") or 15) * 60
    ts = window_start_ts(now_ts, window_seconds)
    slug = slug_for_ts(ts, bu.get("slug_prefix") or "btc-updown-15m")
    base = bu.get("gamma_base") or "https://gamma-api.polymarket.com"

    if market_summary is None:
        market_res = fetch_market_by_slug(http, base, slug)
        if market_res.ok() and isinstance(market_res.data, dict):
            market_summary = summarize_market(market_res.data)
        else:
            market_summary = {"slug": slug, "status": "unavailable", "error": market_res.error or market_res.status}
    if spot_res is None:
        spot_res = fetch_spot(http)
    if candles_res is None:
        candles_res = fetch_candles_1m(
            http,
            limit=int((bu.get("model") or {}).get("lookback_candles") or 120),
            preferred=(bu.get("model") or {}).get("candle_source_order"),
        )

    snapshot = {
        "snapshot_id": str(uuid.uuid4()),
        "logged_at": ledger.iso(now),
        "slug": slug,
        "window_ts": ts,
        "market": market_summary,
        "spot": spot_res.data if spot_res.ok() else None,
        "candles": {
            "ok": candles_res.ok(),
            "n_closes": len((candles_res.data or {}).get("closes") or []) if candles_res.ok() else 0,
            "venue": (candles_res.data or {}).get("venue") if candles_res.ok() else None,
            "error": candles_res.error,
        },
    }
    ledger.append_snapshot(data_dir, snapshot)

    decision_row = decide(
        bu, state, calls, market_summary, spot_res, candles_res, now=now, slug=slug, window_ts=ts
    )
    rationale = write_rationale(decision_row, llm=llm)
    decision_row["rationale"] = rationale.text
    decision_row["rationale_source"] = rationale.source
    decision_row["rationale_cost_usd"] = rationale.cost_usd
    ledger.append_call(data_dir, decision_row)

    settled = []
    if settle_after:
        from btcdesk.settle import settle_open_calls

        settled = settle_open_calls(data_dir, bu, http=http)

    calls = ledger.load_calls(data_dir)
    board = build_scoreboard(calls, edge_test_cfg=bu.get("edge_test") or {})
    if board["edge_test"].get("STOPPED_NO_EDGE"):
        state["STOPPED_NO_EDGE"] = True
    state["edge_test"] = board["edge_test"]
    state["last_run_at"] = ledger.iso(now)
    ledger.save_state(data_dir, state)
    summary = write_daily_summary(board, llm=llm)
    cap = llm.cap_usd if llm is not None else rationale.cap_usd
    cost_log = aggregate_usage(
        [
            usage_record(rationale, "btc_call_rationale"),
            usage_record(summary, "btc_daily_summary"),
        ],
        cap_usd=cap,
    )
    return {
        "snapshot": snapshot,
        "decision": decision_row,
        "settled": settled,
        "scoreboard": board,
        "state": state,
        "daily_summary": summary.text,
        "daily_summary_source": summary.source,
        "cost_log": cost_log,
    }


def decide(
    bu: dict[str, Any],
    state: dict[str, Any],
    calls: list[dict[str, Any]],
    market_summary: dict[str, Any],
    spot_res: HttpResult,
    candles_res: HttpResult,
    *,
    now: datetime,
    slug: str,
    window_ts: int,
) -> dict[str, Any]:
    size = fixed_size_usd(bu)
    row: dict[str, Any] = {
        "call_id": str(uuid.uuid4()),
        "kind": "live",
        "slug": slug,
        "window_ts": window_ts,
        "decided_at": ledger.iso(now),
        "timezone": bu.get("timezone") or "America/Creston",
        "position_size_usd": size,
        "decision": "SKIP",
        "status": "skipped",
        "model_p_up": None,
        "market_p_up": None,
        "entry_ask": None,
        "reasons": [],
        "model": None,
        "gates": None,
        "paper_only": True,
    }

    if not isinstance(market_summary, dict) or market_summary.get("status") == "unavailable":
        row["reasons"].append("market_unavailable")
        row["market_error"] = (market_summary or {}).get("error")
        return row
    if market_summary.get("closed"):
        row["reasons"].append("market_closed")
        return row

    rem = seconds_remaining(market_summary.get("end_date"), now=now)
    row["seconds_remaining"] = rem
    min_rem = float(bu.get("min_seconds_remaining") or 180)
    if rem is None:
        row["reasons"].append("end_date_unavailable")
        return row
    if rem < min_rem:
        row["reasons"].append(f"too_late:seconds_remaining={rem:.1f}<{min_rem}")
        row["market_p_up"] = market_summary.get("market_p_up")
        return row

    if not spot_res.ok():
        row["reasons"].append("spot_unavailable")
        row["spot_error"] = spot_res.error
        return row
    if not candles_res.ok():
        row["reasons"].append("candles_unavailable")
        row["candles_error"] = candles_res.error
        return row

    spot = float(spot_res.data["price"])
    closes = list(candles_res.data["closes"])
    open_times = list(candles_res.data["open_times"])
    event_start = parse_window_open_time(market_summary.get("event_start_time"))
    if event_start is None:
        window_open = candle_close_at_or_before(open_times, closes, int(window_ts))
        open_src = "candle_at_slug_ts"
    else:
        window_open = candle_close_at_or_before(open_times, closes, int(event_start.timestamp()))
        open_src = "candle_at_event_start"
        if window_open is None:
            window_open = candle_close_at_or_before(open_times, closes, int(window_ts))
            open_src = "candle_at_slug_ts_fallback"
    if window_open is None:
        row["reasons"].append("window_open_unavailable")
        return row

    minutes_remaining = max(0.0, rem / 60.0)
    model_cfg = bu.get("model") or {}
    model = monte_carlo_p_up(
        closes,
        spot=spot,
        window_open=float(window_open),
        minutes_remaining=minutes_remaining,
        n_paths=int(model_cfg.get("n_paths") or 2000),
        seed=int(model_cfg.get("seed") or 42),
    )
    row["model"] = model
    row["spot"] = spot
    row["window_open"] = window_open
    row["window_open_source"] = open_src
    row["market_p_up"] = market_summary.get("market_p_up")
    if model.get("status") != "ok" or model.get("p_up") is None:
        row["reasons"].append(model.get("error") or "model_unavailable")
        return row

    p_up = float(model["p_up"])
    row["model_p_up"] = p_up
    side, detail = pick_side(
        p_up,
        market_summary.get("ask_up"),
        market_summary.get("ask_down"),
        min_edge=float(bu.get("min_edge") or 0.04),
        fee_rate=float(bu.get("fee_rate") or 0.05),
        extra_spread_buffer=float(bu.get("extra_spread_buffer") or 0.01),
    )
    row["side_detail"] = detail
    allowed, gate_reason = entry_allowed(calls, state, bu, now=now)
    row["gates"] = {"allowed": allowed, "reason": gate_reason}

    if side == "SKIP":
        row["decision"] = "SKIP"
        row["reasons"].append(detail.get("reason") or "no_edge")
        return row
    if not allowed:
        row["decision"] = "BLOCK"
        row["status"] = "blocked"
        row["reasons"].append(gate_reason)
        return row

    row["decision"] = side
    row["status"] = "open"
    row["entry_ask"] = market_summary.get("ask_up") if side == "CALL_UP" else market_summary.get("ask_down")
    row["reasons"].append(detail.get("reason") or side)
    return row
