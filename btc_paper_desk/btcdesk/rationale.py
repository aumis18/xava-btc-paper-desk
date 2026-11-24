"""Plain-English call rationales and daily summaries. LLM only if XAVA_API_KEY is set."""

from __future__ import annotations

from typing import Any, Optional

from shared.xava_llm import LLMResult, XavaLLM, estimate_cost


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
    return (
        f"Paper scoreboard, n={n} resolved calls ({wins} wins, {losses} losses), "
        f"{skips} skips, paper P&L ${pnl:.2f} after ${fees:.2f} in documented taker fees. "
        f"{brier_line} {edge_line} No live bets were placed."
    )


def write_rationale(call: dict[str, Any], llm: Optional[XavaLLM] = None) -> LLMResult:
    fallback = template_rationale(call)
    client = llm or XavaLLM()
    user = (
        "Write a rationale for this paper call. Use only these fields:\n"
        f"{_brief_call(call)}"
    )
    return client.complete(
        system=SYSTEM_RATIONALE,
        user=user,
        fallback=fallback,
        purpose="btc_call_rationale",
        expected_output_tokens=160,
    )


def write_daily_summary(board: dict[str, Any], llm: Optional[XavaLLM] = None) -> LLMResult:
    fallback = template_daily_summary(board)
    client = llm or XavaLLM()
    user = (
        "Write a daily summary. Use only these scoreboard fields and do not overclaim:\n"
        f"n_resolved={board.get('n_resolved')} n_wins={board.get('n_wins')} "
        f"n_losses={board.get('n_losses')} n_skips={board.get('n_skips')} "
        f"n_blocks={board.get('n_blocks')} paper_pnl_usd={board.get('paper_pnl_usd')} "
        f"fee_drag_usd={board.get('fee_drag_usd')} model_brier={board.get('model_brier')} "
        f"market_brier={board.get('market_brier')} edge_test={board.get('edge_test')}"
    )
    return client.complete(
        system=SYSTEM_SUMMARY,
        user=user,
        fallback=fallback,
        purpose="btc_daily_summary",
        expected_output_tokens=220,
    )


def cost_estimate() -> dict[str, Any]:
    """10 call rationales + 1 daily summary, once per day, at list price."""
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
        "model": rationale["model"],
        "input_usd_per_1m": rationale["input_usd_per_1m"],
        "output_usd_per_1m": rationale["output_usd_per_1m"],
        "price_as_of": rationale["price_as_of"],
        "price_source": rationale["price_source"],
        "scenario": "10 paper-call rationales + 1 daily summary per day",
        "usd_per_run": round(rationale["usd_per_run"] + summary["usd_per_run"], 8),
        "usd_per_day": round(usd_day, 8),
        "assumptions": {
            "rationales": rationale,
            "daily_summary": summary,
        },
        "note": rationale["note"],
    }


def _brief_call(call: dict[str, Any]) -> str:
    keys = [
        "decision", "status", "slug", "model_p_up", "market_p_up", "entry_ask",
        "position_size_usd", "reasons", "seconds_remaining", "spot", "window_open",
        "side_detail",
    ]
    return ", ".join(f"{k}={call.get(k)}" for k in keys)
