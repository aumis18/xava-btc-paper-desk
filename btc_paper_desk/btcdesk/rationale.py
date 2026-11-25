"""Plain-English rationales, daily summaries, and a findings brief.

Xava inference is the official challenge path. Templates are used only when
XAVA_API_KEY is unset, the $1 spend cap would be exceeded, or a request
fails — and that fallback is not the entry.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from shared.xava_llm import (
    DEFAULT_MODEL,
    DEFAULT_SPEND_CAP_USD,
    MAX_SPEND_CAP_USD,
    LLMResult,
    XavaLLM,
    estimate_call_cost,
    estimate_cost,
    model_prices,
)


SYSTEM_RATIONALE = (
    "You write short, factual rationales for a paper-only Bitcoin up/down desk. "
    "Do not overclaim. Do not give financial advice. Never invent numbers that are "
    "not in the user message. Mention fees and that this is paper only. Keep it under 80 words."
)

SYSTEM_SUMMARY = (
    "You write a short daily scoreboard summary for a paper-only Bitcoin up/down desk. "
    "You MUST state the resolved sample size. You MUST compare model Brier vs market Brier "
    "when both are present, or say the comparison is unavailable. Do not claim an edge "
    "unless the edge-test status is pass. Do not give financial advice. Under 120 words."
)

SYSTEM_FINDINGS = (
    "You write a short, honest briefing for a paper-only Bitcoin prediction-market desk. "
    "Do not overclaim. Do not give financial advice. Never invent numbers that are not "
    "in the user message. You MUST state sample sizes. If the market Brier is lower than "
    "the model Brier, you MUST say the market is better calibrated (lower is better). "
    "If the 5-minute longshot hit rate does not beat break-even after fees, you MUST "
    "report that as no edge found. Mention that positive paper P&L is not the same as "
    "an edge when the sample is small or a single cheap-ask win dominates. Under 180 words."
)

DEFAULT_FINDINGS_PATH = Path(__file__).resolve().parents[1] / "demo" / "paper_findings.json"

OFFLINE_BANNER = (
    "MODE: offline template fallback. This is NOT the Xava Builders Challenge entry. "
    "The official entry uses Xava inference (model openai/gpt-5-nano at "
    "https://xavainf.com/v1) when XAVA_API_KEY is set."
)


def entry_banner(llm: XavaLLM) -> str:
    return (
        f"MODE: Xava Builders Challenge entry. Inference via {llm.model} at {llm.base_url}. "
        f"Spend cap ${llm.cap_usd:.2f} (hard max ${MAX_SPEND_CAP_USD:.2f}). "
        "Paper only; no keys, wallets, or live bets."
    )


def mode_banner(llm: XavaLLM, *, offline: bool = False) -> str:
    """Preview only (key present or not). Prefer mode_from_sources after calls."""
    if offline or not llm.enabled:
        return OFFLINE_BANNER
    return entry_banner(llm)


def mode_name(llm: XavaLLM, *, offline: bool = False) -> str:
    if offline or not llm.enabled:
        return "offline_fallback"
    return "xava_entry"


OFFICIAL_PURPOSES = ("btc_call_rationale", "btc_daily_summary", "btc_findings_brief")


def mode_from_sources(
    records: list[dict[str, Any]] | None,
    *,
    llm: XavaLLM | None = None,
    offline: bool = False,
) -> tuple[str, str]:
    """Choose the MODE banner from actual call sources, not from key presence."""
    if offline:
        return "offline_fallback", OFFLINE_BANNER
    rows = [r for r in (records or []) if r.get("purpose") in OFFICIAL_PURPOSES]
    if not rows:
        if llm is None or not llm.enabled:
            return "offline_fallback", OFFLINE_BANNER
        return "offline_fallback", OFFLINE_BANNER
    n_xava = sum(1 for r in rows if r.get("source") == "xava")
    errors = [str(r.get("error")) for r in rows if r.get("error")]
    err_bit = (" Last errors: " + "; ".join(errors[:3]) + ".") if errors else ""
    if n_xava == len(rows) and n_xava > 0:
        banner = entry_banner(llm) if llm is not None else (
            "MODE: Xava Builders Challenge entry. Paper only; no keys, wallets, or live bets."
        )
        return "xava_entry", banner
    if n_xava == 0:
        return "offline_fallback", OFFLINE_BANNER + err_bit
    mixed = (
        f"MODE: incomplete Xava run ({n_xava}/{len(rows)} official calls used Xava). "
        "This is NOT a complete Xava Builders Challenge entry until all official "
        f"calls use Xava inference.{err_bit}"
    )
    return "mixed_fallback", mixed


def load_findings_snapshot(path: Path | None = None) -> dict[str, Any]:
    p = Path(path) if path is not None else DEFAULT_FINDINGS_PATH
    return json.loads(p.read_text(encoding="utf-8"))


def findings_to_board(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Scoreboard-shaped dict from the frozen 15-minute paper snapshot."""
    t = snapshot["fifteen_minute"]
    et = dict(t.get("edge_test") or {})
    return {
        "n_resolved": t["n_resolved"],
        "n_wins": t["n_wins"],
        "n_losses": t["n_losses"],
        "n_open": t.get("n_open") or 0,
        "n_skips": t.get("n_skips") or 0,
        "n_blocks": t.get("n_blocks") or 0,
        "paper_pnl_usd": t["paper_pnl_usd"],
        "fee_drag_usd": t["fee_drag_usd"],
        "model_brier": t.get("model_brier"),
        "market_brier": t.get("market_brier"),
        "edge_test": et,
        "source": "frozen_paper_findings",
        "as_of": snapshot.get("as_of"),
    }


def template_rationale(call: dict[str, Any]) -> str:
    decision = call.get("decision") or "SKIP"
    reasons = call.get("reasons") or []
    p_up = call.get("model_p_up")
    m_up = call.get("market_p_up")
    ask = call.get("entry_ask")
    edge = (call.get("side_detail") or {}).get("chosen_edge")
    size = call.get("position_size_usd")
    parts = [
        f"Paper-only decision: {decision}.",
    ]
    if p_up is not None:
        parts.append(f"Bootstrap model P(Up)={float(p_up):.1%}.")
    if m_up is not None:
        parts.append(f"Market implied P(Up)={float(m_up):.1%}.")
    if ask is not None and decision in ("CALL_UP", "CALL_DOWN"):
        parts.append(f"Entry ask {float(ask)*100:.1f}¢ on a ${float(size or 35):.0f} paper ticket.")
    if edge is not None and decision in ("CALL_UP", "CALL_DOWN"):
        parts.append(f"Estimated edge after the documented taker fee (shares × 0.05 × p × (1-p)) and a 1¢ buffer: {float(edge)*100:.1f}¢.")
    if reasons:
        parts.append("Reasons: " + ", ".join(str(r) for r in reasons) + ".")
    parts.append("This is not a live order and not a claim of edge.")
    return " ".join(parts)


def template_daily_summary(board: dict[str, Any]) -> str:
    n = board.get("n_resolved") or 0
    wins = board.get("n_wins") or 0
    losses = board.get("n_losses") or 0
    skips = board.get("n_skips") or 0
    pnl = board.get("paper_pnl_usd") or 0.0
    fees = board.get("fee_drag_usd") or 0.0
    model_b = board.get("model_brier")
    market_b = board.get("market_brier")
    status = (board.get("edge_test") or {}).get("status")
    min_n = (board.get("edge_test") or {}).get("min_resolved_calls") or 200
    brier_line = "Brier comparison is unavailable (missing model or market probabilities)."
    if model_b is not None and market_b is not None:
        better = "better than" if model_b < market_b else ("worse than" if model_b > market_b else "tied with")
        brier_line = (
            f"Model Brier {model_b:.3f} is {better} the market's {market_b:.3f} "
            f"(lower is better) on these {n} resolved calls."
        )
    edge_line = (
        f"Edge-test status: {status} ({n} of {min_n} resolved calls required). "
        "This is not evidence of an edge."
        if status != "pass"
        else f"Edge-test status: pass on {n} resolved calls. Still paper only."
    )
    as_of = board.get("as_of")
    as_of_bit = f" As of {as_of}." if as_of else ""
    return (
        f"Paper scoreboard, n={n} resolved calls ({wins} wins, {losses} losses), "
        f"{skips} skips, paper P&L ${pnl:.2f} after ${fees:.2f} in documented taker fees. "
        f"{brier_line} {edge_line} No live bets were placed.{as_of_bit}"
    )


def template_findings_brief(snapshot: dict[str, Any]) -> str:
    t = snapshot["fifteen_minute"]
    longshot = snapshot["five_minute_longshot"]
    n = t["n_resolved"]
    wins = t["n_wins"]
    losses = t["n_losses"]
    pnl = float(t["paper_pnl_usd"])
    fees = float(t["fee_drag_usd"])
    model_b = float(t["model_brier"])
    market_b = float(t["market_brier"])
    min_n = (t.get("edge_test") or {}).get("min_resolved_calls") or 200
    status = (t.get("edge_test") or {}).get("status")
    examples = t.get("examples") or []
    cheap = next((e for e in examples if e.get("label") == "cheap_ask_win"), None)
    miss = next((e for e in examples if e.get("label") == "overconfident_loss"), None)
    extra = []
    if cheap:
        extra.append(
            f"A {cheap['decided_at']} {cheap['decision']} at {float(cheap['entry_ask'])*100:.0f}¢ "
            f"paid ${float(cheap['pnl_usd']):.2f} and accounts for most of that P&L."
        )
    if miss:
        extra.append(
            f"On {miss['decided_at']} the model put P(Up) at {float(miss['model_p_up']):.1%} "
            f"against a {float(miss['market_p_up'])*100:.1f}¢ Up market and lost "
            f"${abs(float(miss['pnl_usd'])):.2f} when the outcome was {miss['outcome']}."
        )
    extra_txt = (" " + " ".join(extra)) if extra else ""
    return (
        f"Honest paper briefing as of {snapshot.get('as_of')}. "
        f"15-minute desk: {n} resolved calls ({wins} wins, {losses} losses), "
        f"paper P&L ${pnl:.2f} after ${fees:.2f} in logged fees. "
        f"Model Brier {model_b:.3f} is worse than the market's {market_b:.3f} "
        f"(lower is better), so the market is better calibrated on this sample. "
        f"Edge-test status: {status} ({n} of {min_n} resolved calls required). "
        f"Positive paper P&L is not evidence of an edge.{extra_txt} "
        f"Five-minute longshot ({longshot.get('variant')}, {longshot['n_markets']} markets): "
        f"hit rate {float(longshot['hit_rate'])*100:.1f}% versus {float(longshot['avg_implied'])*100:.1f}¢ "
        f"implied and a {float(longshot['break_even'])*100:.1f}¢ break-even, "
        f"paper P&L ${float(longshot['paper_pnl_usd']):.2f} after ${float(longshot['fees_usd']):.2f} in fees. "
        f"Verdict: {longshot['verdict']}. No live bets were placed."
    )


def _brief_call(call: dict[str, Any]) -> str:
    keys = [
        "decision", "status", "slug", "model_p_up", "market_p_up", "entry_ask",
        "position_size_usd", "reasons", "seconds_remaining", "spot", "window_open",
        "side_detail",
    ]
    return ", ".join(f"{k}={call.get(k)}" for k in keys)


def rationale_prompt(call: dict[str, Any]) -> tuple[str, str]:
    user = (
        "Write a rationale for this paper call. Use only these fields:\n"
        f"{_brief_call(call)}"
    )
    return SYSTEM_RATIONALE, user


def summary_prompt(board: dict[str, Any]) -> tuple[str, str]:
    user = (
        "Write a daily summary. Use only these scoreboard fields and do not overclaim:\n"
        f"n_resolved={board.get('n_resolved')} n_wins={board.get('n_wins')} "
        f"n_losses={board.get('n_losses')} n_skips={board.get('n_skips')} "
        f"n_blocks={board.get('n_blocks')} paper_pnl_usd={board.get('paper_pnl_usd')} "
        f"fee_drag_usd={board.get('fee_drag_usd')} model_brier={board.get('model_brier')} "
        f"market_brier={board.get('market_brier')} edge_test={board.get('edge_test')} "
        f"as_of={board.get('as_of')}"
    )
    return SYSTEM_SUMMARY, user


def findings_prompt(snapshot: dict[str, Any]) -> tuple[str, str]:
    user = (
        "Write the honest findings brief. Use only this frozen paper snapshot and "
        "do not invent numbers:\n"
        + json.dumps(snapshot, default=str)
    )
    return SYSTEM_FINDINGS, user


def write_rationale(call: dict[str, Any], llm: Optional[XavaLLM] = None) -> LLMResult:
    fallback = template_rationale(call)
    client = llm or XavaLLM()
    system, user = rationale_prompt(call)
    return client.complete(
        system=system,
        user=user,
        fallback=fallback,
        purpose="btc_call_rationale",
        expected_output_tokens=160,
    )


def write_daily_summary(board: dict[str, Any], llm: Optional[XavaLLM] = None) -> LLMResult:
    fallback = template_daily_summary(board)
    client = llm or XavaLLM()
    system, user = summary_prompt(board)
    return client.complete(
        system=system,
        user=user,
        fallback=fallback,
        purpose="btc_daily_summary",
        expected_output_tokens=220,
    )


def write_findings_brief(snapshot: dict[str, Any] | None = None, llm: Optional[XavaLLM] = None) -> LLMResult:
    snap = snapshot if snapshot is not None else load_findings_snapshot()
    fallback = template_findings_brief(snap)
    client = llm or XavaLLM()
    system, user = findings_prompt(snap)
    return client.complete(
        system=system,
        user=user,
        fallback=fallback,
        purpose="btc_findings_brief",
        expected_output_tokens=280,
    )


def demo_live_fixture_call() -> dict[str, Any]:
    """Representative live decide-path row used to size the demo rationale prompt.

    Token estimates use this fixed paper call so the dry-run does not depend on
    a live network snapshot. The demo's actual live row is produced by decide().
    """
    return {
        "decision": "CALL_DOWN",
        "status": "open",
        "slug": "btc-updown-15m-demo",
        "model_p_up": 0.22,
        "market_p_up": 0.72,
        "entry_ask": 0.30,
        "position_size_usd": 35,
        "reasons": ["edge_down"],
        "seconds_remaining": 420,
        "spot": 59850.0,
        "window_open": 60100.0,
        "side_detail": {"chosen_edge": 0.44, "reason": "edge_down"},
    }


def estimate_demo_cost(snapshot: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dry-run token and USD estimate for one official demo run. Does not call Xava."""
    snap = snapshot if snapshot is not None else load_findings_snapshot()
    board = findings_to_board(snap)
    prices = model_prices(DEFAULT_MODEL)
    planned = [
        ("btc_call_rationale", *rationale_prompt(demo_live_fixture_call()), 160),
        ("btc_daily_summary", *summary_prompt(board), 220),
        ("btc_findings_brief", *findings_prompt(snap), 280),
    ]
    calls = []
    input_tokens = 0
    output_tokens = 0
    usd = 0.0
    for purpose, system, user, expected_out in planned:
        row = estimate_call_cost(
            system,
            user,
            expected_output_tokens=expected_out,
            input_usd_per_1m=prices["input_usd_per_1m"],
            output_usd_per_1m=prices["output_usd_per_1m"],
        )
        row = {
            "purpose": purpose,
            "input_tokens": row["input_tokens"],
            "output_tokens": row["output_tokens"],
            "usd": round(row["usd"], 8),
        }
        calls.append(row)
        input_tokens += row["input_tokens"]
        output_tokens += row["output_tokens"]
        usd += row["usd"]
    return {
        "scenario": (
            "Official demo run: 1 live-decision rationale + 1 scoreboard summary "
            "of the frozen 21-call paper desk + 1 findings brief (15-minute "
            "scoreboard and 5-minute longshot). Dry-run only; no Xava request is sent."
        ),
        "model": prices["model"],
        "input_usd_per_1m": prices["input_usd_per_1m"],
        "output_usd_per_1m": prices["output_usd_per_1m"],
        "price_as_of": prices["as_of"],
        "price_source": prices["source"],
        "n_calls": len(calls),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "usd": round(usd, 8),
        "spend_cap_usd": DEFAULT_SPEND_CAP_USD,
        "max_spend_cap_usd": MAX_SPEND_CAP_USD,
        "calls": calls,
        "note": (
            "List price only. No request is sent by this estimate. "
            "The official entry calls Xava only when XAVA_API_KEY is set, "
            "under a default $1 cap (hard max $10)."
        ),
    }


def cost_estimate() -> dict[str, Any]:
    """Demo dry-run (primary) plus a daily-ops estimate at list price. No API call."""
    demo = estimate_demo_cost()
    rationale = estimate_cost(
        calls_per_run=10,
        input_tokens_per_call=350,
        output_tokens_per_call=160,
        runs_per_day=1,
    )
    summary = estimate_cost(
        calls_per_run=1,
        input_tokens_per_call=400,
        output_tokens_per_call=220,
        runs_per_day=1,
    )
    usd_day = rationale["usd_per_day"] + summary["usd_per_day"]
    return {
        "model": demo["model"],
        "input_usd_per_1m": demo["input_usd_per_1m"],
        "output_usd_per_1m": demo["output_usd_per_1m"],
        "price_as_of": demo["price_as_of"],
        "price_source": demo["price_source"],
        "spend_cap_usd": DEFAULT_SPEND_CAP_USD,
        "max_spend_cap_usd": MAX_SPEND_CAP_USD,
        "demo_run": demo,
        "usd_per_run": demo["usd"],
        "daily_ops": {
            "scenario": "10 paper-call rationales + 1 daily summary per day",
            "usd_per_run": round(rationale["usd_per_run"] + summary["usd_per_run"], 8),
            "usd_per_day": round(usd_day, 8),
            "assumptions": {
                "rationales": rationale,
                "daily_summary": summary,
            },
        },
        "usd_per_day": round(usd_day, 8),
        "note": demo["note"],
    }
