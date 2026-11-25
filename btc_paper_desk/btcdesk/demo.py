"""Official BTC paper-desk demo: Xava is the entry path; templates are a labeled fallback."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from btcdesk import ledger
from btcdesk.config import merge_config
from btcdesk.fees import paper_pnl
from btcdesk.httputil import HttpResult
from btcdesk.rationale import (
    findings_to_board,
    load_findings_snapshot,
    mode_banner,
    mode_name,
    template_rationale,
    write_daily_summary,
    write_findings_brief,
    write_rationale,
)
from btcdesk.report import format_scoreboard_md, write_report
from btcdesk.runner import decide
from btcdesk.scoreboard import build_scoreboard
from shared.xava_llm import XavaLLM, aggregate_usage, format_cost_log, usage_record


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


def _demo_client(out_dir: Path, *, offline: bool, llm: XavaLLM | None) -> XavaLLM:
    if llm is not None:
        return llm
    spend_path = Path(out_dir) / "xava_spend.json"
    if offline:
        return XavaLLM(api_key="", spend_path=spend_path)
    return XavaLLM(spend_path=spend_path)


def run_demo(
    out_dir: Path,
    *,
    llm: XavaLLM | None = None,
    offline: bool = False,
    findings_path: Path | None = None,
) -> dict[str, Any]:
    """Run the official demo.

    When XAVA_API_KEY is set (and offline is False), Xava writes the live-call
    rationale, the frozen 21-call scoreboard summary, and the findings brief.
    That is the challenge entry. Fixture-ledger rationales stay templated so a
    demo does not spend 12 extra calls repeating the same form.

    Without a key, or with offline=True, the same artifacts are filled from
    templates and clearly labeled as NOT the challenge entry.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    data_dir = out_dir / "ledger"
    if data_dir.exists():
        for p in data_dir.glob("*"):
            if p.is_file():
                p.unlink()
    data_dir.mkdir(parents=True, exist_ok=True)

    client = _demo_client(out_dir, offline=offline, llm=llm)
    # If the caller passed an LLM but also asked for offline, still honor the label
    # based on whether that client would actually call Xava.
    forced_offline = offline or not client.enabled
    banner = mode_banner(client, offline=forced_offline)
    mode = mode_name(client, offline=forced_offline)

    bu = merge_config()
    start = datetime(2026, 11, 23, 10, 0, tzinfo=timezone.utc)
    calls = build_fixture_calls(start)
    # Historical fixture rows: always templated (not the entry's Xava work).
    for c in calls:
        c["rationale"] = template_rationale(c)
        c["rationale_source"] = "template_fixture"
    ledger.save_calls(data_dir, calls)

    # One additional decide() on a fixture window to show the live path, still offline.
    now = start + timedelta(hours=22)
    window_ts = int(now.timestamp()) // 900 * 900
    end = datetime.fromtimestamp(window_ts + 900, tz=timezone.utc)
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
    lookback = 80
    open_times = [window_ts - 60 * (lookback - i) for i in range(lookback)]
    candle_closes = [window_open]
    for i in range(lookback - 1):
        candle_closes.append(candle_closes[-1] * (0.9996 if i % 2 == 0 else 0.9999))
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
    usage_rows: list[dict[str, Any]] = []
    r = write_rationale(live, llm=client)
    live["rationale"] = r.text
    live["rationale_source"] = r.source
    live["rationale_cost_usd"] = r.cost_usd
    usage_rows.append(usage_record(r, "btc_call_rationale"))
    ledger.append_call(data_dir, live)
    fixture_calls = ledger.load_calls(data_dir)
    fixture_board = build_scoreboard(fixture_calls, edge_test_cfg=bu.get("edge_test") or {})

    snapshot = load_findings_snapshot(findings_path)
    paper_board = findings_to_board(snapshot)
    summary = write_daily_summary(paper_board, llm=client)
    usage_rows.append(usage_record(summary, "btc_daily_summary"))
    findings = write_findings_brief(snapshot, llm=client)
    usage_rows.append(usage_record(findings, "btc_findings_brief"))
    cost_log = aggregate_usage(usage_rows, cap_usd=client.cap_usd)

    # Headline scoreboard is the frozen 21-call paper desk (the entry result).
    md_path = out_dir / "scoreboard.md"
    json_path = out_dir / "scoreboard.json"
    headline_md = (
        banner
        + "\n\n"
        + format_scoreboard_md(paper_board, summary=summary.text)
        + "\n## Findings brief\n\n"
        + findings.text
        + "\n"
    )
    md_path.write_text(headline_md, encoding="utf-8")
    json_path.write_text(
        json.dumps(
            {
                "mode": mode,
                "banner": banner,
                "as_of": snapshot.get("as_of"),
                "scoreboard": paper_board,
                "daily_summary": summary.text,
                "daily_summary_source": summary.source,
                "findings_brief": findings.text,
                "findings_source": findings.source,
                "live_decision": live,
                "cost_log": cost_log,
                "findings_snapshot": snapshot,
            },
            indent=2,
            default=str,
        )
        + "\n",
        encoding="utf-8",
    )

    # Keep the fixture decide-path inspectable, separately labeled.
    write_report(
        data_dir,
        out_dir,
        edge_test_cfg=bu.get("edge_test") or {},
        summary=f"{banner}\n\nFixture decide-path only (not the published 21-call paper scoreboard).\n",
        run={"decision": live},
    )
    # write_report overwrites scoreboard.md / scoreboard.json — so write fixture
    # copies, then restore the headline files.
    fixture_md = out_dir / "fixture_scoreboard.md"
    fixture_js = out_dir / "fixture_scoreboard.json"
    (out_dir / "scoreboard.md").replace(fixture_md)
    (out_dir / "scoreboard.json").replace(fixture_js)
    md_path.write_text(headline_md, encoding="utf-8")
    json_path.write_text(
        json.dumps(
            {
                "mode": mode,
                "banner": banner,
                "as_of": snapshot.get("as_of"),
                "scoreboard": paper_board,
                "daily_summary": summary.text,
                "daily_summary_source": summary.source,
                "findings_brief": findings.text,
                "findings_source": findings.source,
                "live_decision": live,
                "cost_log": cost_log,
                "findings_snapshot": snapshot,
                "fixture_scoreboard_path": str(fixture_md),
            },
            indent=2,
            default=str,
        )
        + "\n",
        encoding="utf-8",
    )

    summary_path = out_dir / "daily_summary.md"
    summary_path.write_text(
        f"# Daily summary\n\n{banner}\n\n"
        + summary.text
        + "\n\n"
        + f"Source: {summary.source}. Cost ${summary.cost_usd:.8f}.\n",
        encoding="utf-8",
    )
    findings_path_out = out_dir / "findings.md"
    findings_path_out.write_text(
        f"# Findings brief\n\n{banner}\n\n"
        + findings.text
        + "\n\n"
        + f"Source: {findings.source}. Cost ${findings.cost_usd:.8f}.\n",
        encoding="utf-8",
    )
    (out_dir / "live_decision.json").write_text(json.dumps(live, indent=2, default=str) + "\n", encoding="utf-8")
    (out_dir / "cost_log.json").write_text(json.dumps(cost_log, indent=2) + "\n", encoding="utf-8")
    (out_dir / "cost_log.txt").write_text(format_cost_log(cost_log), encoding="utf-8")
    ledger.save_state(data_dir, {"STOPPED_NO_EDGE": False, "edge_test": paper_board["edge_test"], "demo": True, "mode": mode})
    return {
        "mode": mode,
        "banner": banner,
        "scoreboard": paper_board,
        "fixture_scoreboard": fixture_board,
        "daily_summary": summary.text,
        "findings_brief": findings.text,
        "live_decision": live,
        "cost_log": cost_log,
        "summary_path": str(summary_path),
        "findings_path": str(findings_path_out),
        "scoreboard_path": str(md_path),
        "json_path": str(json_path),
        "n_calls": len(fixture_calls),
    }
