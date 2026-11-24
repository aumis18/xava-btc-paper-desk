from __future__ import annotations

import pytest

from btcdesk.fees import edge_after_costs, estimated_taker_fee, paper_pnl, pick_side, taker_fee_usd


def test_documented_fee_at_fifty_cents():
    # shares = 35 / 0.50 = 70; fee = 70 * 0.05 * 0.5 * 0.5 = 0.875
    assert taker_fee_usd(0.50, 35.0, 0.05) == pytest.approx(0.875)
    win = paper_pnl(won=True, entry_ask=0.50, size_usd=35, fee_rate=0.05)
    assert win["fee_usd"] == pytest.approx(0.875)
    assert win["shares"] == pytest.approx(70)
    # Gross win = 70 - 35 = 35; net = 35 - 0.875
    assert win["pnl_usd"] == pytest.approx(34.125)


def test_fee_in_price_units():
    assert estimated_taker_fee(0.40, 0.05) == pytest.approx(0.05 * 0.4 * 0.6)
    e = edge_after_costs(0.55, 0.40, fee_rate=0.05, extra_spread_buffer=0.01)
    assert e == pytest.approx(0.55 - 0.40 - estimated_taker_fee(0.40, 0.05) - 0.01)


def test_pick_side_skips_without_edge():
    side, detail = pick_side(0.51, 0.50, 0.50, min_edge=0.04, fee_rate=0.05, extra_spread_buffer=0.01)
    assert side == "SKIP"
    assert detail["reason"] == "no_edge"


def test_pick_side_call_down_on_edge():
    side, detail = pick_side(0.20, 0.75, 0.26, min_edge=0.04, fee_rate=0.05, extra_spread_buffer=0.01)
    assert side == "CALL_DOWN"
    assert detail["chosen_edge"] >= 0.04


def test_loss_pnl_includes_fee():
    loss = paper_pnl(won=False, entry_ask=0.26, size_usd=35, fee_rate=0.05)
    assert loss["pnl_usd"] < -35
    assert loss["fee_usd"] == pytest.approx(taker_fee_usd(0.26, 35, 0.05))
