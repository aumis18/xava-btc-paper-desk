"""Fee and edge math for binary paper contracts.

Uses Polymarket's documented crypto taker fee:

    fee_usd = shares * 0.05 * p * (1 - p)

where `p` is the entry price and `shares = size_usd / p`. Pure functions, no I/O.
"""

from __future__ import annotations

from typing import Optional

DEFAULT_FEE_RATE = 0.05


def estimated_taker_fee(price: float, fee_rate: float = DEFAULT_FEE_RATE) -> float:
    """Fee in price units: rate * p * (1-p)."""
    p = max(0.0, min(1.0, float(price)))
    r = max(0.0, float(fee_rate))
    return r * p * (1.0 - p)


def taker_fee_usd(price: float, size_usd: float, fee_rate: float = DEFAULT_FEE_RATE) -> float:
    """Documented formula: shares * rate * p * (1-p)."""
    p = float(price)
    size = float(size_usd)
    if p <= 0 or p >= 1 or size <= 0:
        raise ValueError("price must be in (0, 1) and size_usd > 0")
    shares = size / p
    return shares * float(fee_rate) * p * (1.0 - p)


def edge_after_costs(
    model_prob: float,
    market_ask: float,
    *,
    fee_rate: float = DEFAULT_FEE_RATE,
    extra_spread_buffer: float = 0.01,
) -> float:
    """Model fair minus ask, minus estimated fee and a spread buffer."""
    fee = estimated_taker_fee(market_ask, fee_rate)
    return float(model_prob) - float(market_ask) - fee - float(extra_spread_buffer)


def paper_pnl(
    *,
    won: bool,
    entry_ask: float,
    size_usd: float = 35.0,
    fee_rate: float = DEFAULT_FEE_RATE,
) -> dict:
    """Settle a paper buy of `size_usd` at `entry_ask`. Fee is charged on entry."""
    ask = float(entry_ask)
    size = float(size_usd)
    if ask <= 0 or ask >= 1:
        return {
            "pnl_usd": None,
            "shares": None,
            "fee_usd": None,
            "status": "unavailable",
            "error": "entry_ask_out_of_range",
        }
    shares = size / ask
    fee_usd = shares * float(fee_rate) * ask * (1.0 - ask)
    gross = (shares * 1.0 - size) if won else -size
    return {
        "pnl_usd": round(gross - fee_usd, 6),
        "shares": round(shares, 6),
        "fee_usd": round(fee_usd, 6),
        "gross_pnl_usd": round(gross, 6),
        "fee_formula": "shares * 0.05 * p * (1-p) taker" if fee_rate == 0.05 else f"shares * {fee_rate} * p * (1-p) taker",
        "status": "ok",
        "error": None,
    }


def pick_side(
    p_up: float,
    ask_up: Optional[float],
    ask_down: Optional[float],
    *,
    min_edge: float,
    fee_rate: float,
    extra_spread_buffer: float,
) -> tuple[str, dict]:
    """Choose CALL_UP, CALL_DOWN, or SKIP from model probs and asks."""
    detail: dict = {
        "p_up": p_up,
        "p_down": 1.0 - p_up if p_up is not None else None,
        "ask_up": ask_up,
        "ask_down": ask_down,
        "edge_up": None,
        "edge_down": None,
        "min_edge": min_edge,
    }
    if p_up is None:
        return "SKIP", {**detail, "reason": "model_prob_unavailable"}
    if ask_up is None and ask_down is None:
        return "SKIP", {**detail, "reason": "market_ask_unavailable"}

    best_side = "SKIP"
    best_edge = None
    best_reason = "no_edge"

    if ask_up is not None and 0 < ask_up < 1:
        e_up = edge_after_costs(p_up, ask_up, fee_rate=fee_rate, extra_spread_buffer=extra_spread_buffer)
        detail["edge_up"] = e_up
        if e_up >= min_edge and (best_edge is None or e_up > best_edge):
            best_side, best_edge, best_reason = "CALL_UP", e_up, "edge_up"

    p_down = 1.0 - p_up
    if ask_down is not None and 0 < ask_down < 1:
        e_dn = edge_after_costs(p_down, ask_down, fee_rate=fee_rate, extra_spread_buffer=extra_spread_buffer)
        detail["edge_down"] = e_dn
        if e_dn >= min_edge and (best_edge is None or e_dn > best_edge):
            best_side, best_edge, best_reason = "CALL_DOWN", e_dn, "edge_down"

    detail["chosen_edge"] = best_edge
    if best_side == "SKIP":
        detail["reason"] = "no_edge" if (detail["edge_up"] is not None or detail["edge_down"] is not None) else (
            detail.get("reason") or "no_edge"
        )
    else:
        detail["reason"] = best_reason
    return best_side, detail
