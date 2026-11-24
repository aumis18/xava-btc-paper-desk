"""Offline $0 demo: fixture markets, template rationales, honest scoreboard."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from btcdesk import ledger
from btcdesk.config import merge_config
from btcdesk.fees import paper_pnl
from btcdesk.httputil import HttpResult
from btcdesk.rationale import write_daily_summary, write_rationale
from btcdesk.report import write_report
from btcdesk.runner import decide
from btcdesk.scoreboard import build_scoreboard
from shared.xava_llm import XavaLLM


def _call(
    *,
    call_id: str,
    decided_at: datetime,
    decision: str,
    p_up: float,
    market_p_up: float,
    entry_ask: float,
    won: bool | None,
    outcome: str | None,
    status: str,
    size: float = 35.0,
    reasons: list[str] | None = None,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "call_id": call_id,
        "kind": "demo_fixture",
        "slug": f"btc-updown-15m-{int(decided_at.timestamp()) // 900 * 900}",
        "decided_at": ledger.iso(decided_at),
        "timezone": "America/Creston",
        "position_size_usd": size,
        "decision": decision,
        "status": status,
        "model_p_up": p_up,
        "market_p_up": market_p_up,
        "entry_ask": entry_ask if decision in ("CALL_UP", "CALL_DOWN") else None,
        "reasons": reasons or [],
        "paper_only": True,
    }
    if status == "resolved" and won is not None and outcome and entry_ask:
        pnl = paper_pnl(won=won, entry_ask=entry_ask, size_usd=size, fee_rate=0.05)
        row.update({
            "won": won,
            "outcome": outcome,
            "resolved_at": ledger.iso(decided_at + timedelta(minutes=15)),
            "pnl_usd": pnl["pnl_usd"],
            "fee_usd": pnl["fee_usd"],
            "shares": pnl["shares"],
            "outcome_source": "demo_fixture",
        })
    return row


def build_fixture_calls(start: datetime) -> list[dict[str, Any]]:
    """A small, honest sample: 8 resolved, mixed results, plus skips. Not a claim of edge."""
    rows = []
    # Wins and losses chosen so the model is close to, not clearly better than, the market.
    specs = [
        ("c01", 0, "CALL_DOWN", 0.22, 0.40, 0.59, True, "Down"),
        ("c02", 2, "CALL_DOWN", 0.20, 0.41, 0.65, True, "Down"),
        ("c03", 4, "SKIP", 0.48, 0.50, 0.50, None, None),
        ("c04", 5, "CALL_DOWN", 0.20, 0.75, 0.26, False, "Up"),
        ("c05", 8, "CALL_UP", 0.61, 0.70, 0.54, False, "Down"),
        ("c06", 10, "CALL_UP", 0.72, 0.45, 0.44, True, "Up"),
        ("c07", 12, "SKIP", 0.51, 0.52, 0.52, None, None),
        ("c08", 13, "CALL_DOWN", 0.28, 0.55, 0.48, True, "Down"),
        ("c09", 16, "CALL_UP", 0.66, 0.58, 0.57, False, "Down"),
        ("c10", 18, "CALL_DOWN", 0.30, 0.62, 0.40, True, "Down"),
        ("c11", 20, "SKIP", 0.49, 0.51, 0.51, None, None),
        ("c12", 21, "CALL_UP", 0.80, 0.42, 0.41, True, "Up"),
    ]
    for cid, hours, decision, p_up, m_up, ask, won, outcome in specs:
        status = "resolved" if decision in ("CALL_UP", "CALL_DOWN") else "skipped"
        rows.append(
            _call(
                call_id=cid,
                decided_at=start + timedelta(hours=hours),
                decision=decision,
                p_up=p_up,
                market_p_up=m_up,
                entry_ask=ask,
                won=won,
                outcome=outcome,
                status=status,
                reasons=["edge_down"] if decision == "CALL_DOWN" else (["edge_up"] if decision == "CALL_UP" else ["no_edge"]),
            )
        )
    return rows


def _rising_closes(n: int = 60, start: float = 60000.0) -> tuple[list[float], list[int]]:
    closes = [start]
    for i in range(n - 1):
        # mostly down ticks so a CALL_DOWN can clear the edge gate in the live decide step
        closes.append(closes[-1] * (0.9997 if i % 3 else 1.00005))
    times = [1_700_000_000 + 60 * i for i in range(n)]
    return closes, times


def run_demo(out_dir: Path, *, llm: XavaLLM | None = None) -> dict[str, Any]:
    """Write demo ledgers, rationales, and a scoreboard. Uses templates unless a test injects an LLM."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    data_dir = out_dir / "ledger"
    if data_dir.exists():
        for p in data_dir.glob("*"):
            if p.is_file():
                p.unlink()
    data_dir.mkdir(parents=True, exist_ok=True)

    bu = merge_config()
    start = datetime(2026, 11, 23, 10, 0, tzinfo=timezone.utc)
    calls = build_fixture_calls(start)
    client = llm or XavaLLM(api_key="")  # force free-mode templates for the committed demo
    for c in calls:
        r = write_rationale(c, llm=client)
        c["rationale"] = r.text
        c["rationale_source"] = r.source
    ledger.save_calls(data_dir, calls)

    # One additional decide() on a fixture window to show the live path, still offline.
    now = start + timedelta(hours=22)
    window_ts = int(now.timestamp()) // 900 * 900
    end = datetime.fromtimestamp(window_ts + 900, tz=timezone.utc)
    closes, times = _rising_closes()
    # Spot below window open, several minutes remaining, cheap Down ask.
    window_open = 60100.0
    spot = 59850.0
    market = {
        "slug": f"btc-updown-15m-{window_ts}",
        "closed": False,
        "end_date": end.isoformat(),
        "event_start_time": datetime.fromtimestamp(window_ts, tz=timezone.utc).isoformat(),
        "market_p_up": 0.72,
        "ask_up": 0.72,
        "ask_down": 0.30,
    }
    # Seed candles so window_open is recovered: last candle before window_ts close ~= window_open
    # times start at 1_700_000_000, which may not include window_ts. Inject matching times.
    lookback = 80
    open_times = [window_ts - 60 * (lookback - i) for i in range(lookback)]
    candle_closes = [window_open]
    for i in range(lookback - 1):
        candle_closes.append(candle_closes[-1] * (0.9996 if i % 2 == 0 else 0.9999))
    # last close should be near spot
    candle_closes[-1] = spot
    spot_res = HttpResult(source="demo", status="ok", data={"price": spot, "venue": "fixture"})
    candles_res = HttpResult(
        source="demo",
        status="ok",
        data={"closes": candle_closes, "open_times": open_times, "venue": "fixture"},
    )
    live = decide(
        bu,
        ledger.load_state(data_dir),
        calls,
        market,
        spot_res,
        candles_res,
        now=now,
        slug=market["slug"],
        window_ts=window_ts,
    )
    r = write_rationale(live, llm=client)
    live["rationale"] = r.text
    live["rationale_source"] = r.source
    # Keep the demo scoreboard on resolved fixtures only: mark this live row skipped-for-demo if still open.
    # We still include it so the decide path is visible.
    ledger.append_call(data_dir, live)
    calls = ledger.load_calls(data_dir)
    board = build_scoreboard(calls, edge_test_cfg=bu.get("edge_test") or {})
    summary = write_daily_summary(board, llm=client)
    md, js = write_report(data_dir, out_dir, edge_test_cfg=bu.get("edge_test") or {}, summary=summary.text, run={"decision": live})
    summary_path = out_dir / "daily_summary.md"
    summary_path.write_text(
        "# Daily summary (template, $0)\n\n"
        + summary.text
        + "\n\n"
        + f"Rationale/summary source: {summary.source}. XAVA_API_KEY was not used.\n",
        encoding="utf-8",
    )
    # Also dump the live decision for inspection.
    (out_dir / "live_decision.json").write_text(json.dumps(live, indent=2, default=str) + "\n", encoding="utf-8")
    ledger.save_state(data_dir, {"STOPPED_NO_EDGE": False, "edge_test": board["edge_test"], "demo": True})
    return {
        "scoreboard": board,
        "daily_summary": summary.text,
        "live_decision": live,
        "summary_path": str(summary_path),
        "scoreboard_path": str(md),
        "json_path": str(js),
        "n_calls": len(calls),
    }
