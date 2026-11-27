from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from btcdesk.gates import daily_caps_hit, entry_allowed, fixed_size_usd, in_loss_pause
from btcdesk.model import monte_carlo_p_up
from btcdesk.scoreboard import brier_score, build_scoreboard


def test_fixed_size_never_scales():
    bu = {"position_size_usd": 35, "position_size_usd_min": 25, "position_size_usd_max": 50}
    assert fixed_size_usd(bu) == 35.0
    with pytest.raises(ValueError):
        fixed_size_usd({"position_size_usd": 100, "position_size_usd_min": 25, "position_size_usd_max": 50})


def test_loss_pause_and_daily_caps():
    tz = "America/Creston"
    now = datetime(2026, 11, 23, 14, 0, tzinfo=ZoneInfo(tz))
    calls = [{
        "status": "resolved",
        "won": False,
        "decision": "CALL_UP",
        "resolved_at": (now - timedelta(hours=1)).isoformat(),
        "decided_at": (now - timedelta(hours=1)).isoformat(),
        "pnl_usd": -35.47,
    }]
    paused, _ = in_loss_pause(calls, loss_pause_hours=2, now=now, tz_name=tz)
    assert paused is True
    ten = [{"decision": "CALL_UP", "status": "open", "decided_at": now.isoformat()} for _ in range(10)]
    hit, why = daily_caps_hit(ten, max_calls=10, max_loss_usd=105, now=now, tz_name=tz)
    assert hit and "max_paper_calls_per_day" in why


def test_stopped_no_edge():
    calls = []
    for _ in range(200):
        calls.append({
            "decision": "CALL_UP",
            "status": "resolved",
            "won": False,
            "outcome": "Down",
            "model_p_up": 0.9,
            "market_p_up": 0.2,
            "entry_ask": 0.9,
            "pnl_usd": -35.0,
            "fee_usd": 1.0,
        })
    board = build_scoreboard(
        calls,
        edge_test_cfg={"min_resolved_calls": 200, "interim_report_at": 25, "require_brier_better_than_market": True, "min_avg_realized_edge": 0.0},
    )
    assert board["edge_test"]["STOPPED_NO_EDGE"] is True
    assert board["n_resolved"] == 200
    allowed, reason = entry_allowed(calls, {"STOPPED_NO_EDGE": True}, {"timezone": "America/Creston"})
    assert allowed is False and reason == "STOPPED_NO_EDGE"


def test_brier_and_monte_carlo():
    assert brier_score([(0.0, 0), (1.0, 1)]) == 0.0
    assert brier_score([(1.0, 0)]) == 1.0
    closes = [100.0]
    for _ in range(60):
        closes.append(closes[-1] * 1.0001)
    out = monte_carlo_p_up(closes, spot=closes[-1], window_open=closes[-1] * 0.999, minutes_remaining=5, n_paths=500, seed=1)
    assert out["status"] == "ok"
    assert 0.0 <= out["p_up"] <= 1.0


def test_buy_is_not_a_decision():
    from btcdesk import DECISIONS

    assert "BUY" not in DECISIONS
    assert set(DECISIONS) == {"CALL_UP", "CALL_DOWN", "SKIP", "BLOCK"}
