from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from btcdesk.httputil import HttpResult
from btcdesk.rationale import cost_estimate, template_daily_summary, write_daily_summary, write_rationale
from btcdesk.runner import decide, run_once
from btcdesk.scoreboard import build_scoreboard
from shared.xava_llm import MAX_SPEND_CAP_USD, XavaLLM, clamp_spend_cap


def test_clamp_never_exceeds_ten():
    assert clamp_spend_cap(None) == 1.0
    assert clamp_spend_cap(100) == MAX_SPEND_CAP_USD
    assert clamp_spend_cap(-5) == 0.0


def test_template_fallback_without_key(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("XAVA_API_KEY", raising=False)
    llm = XavaLLM(api_key="", spend_path=tmp_path / "spend.json")
    call = {
        "decision": "CALL_DOWN",
        "model_p_up": 0.2,
        "market_p_up": 0.75,
        "entry_ask": 0.26,
        "position_size_usd": 35,
        "reasons": ["edge_down"],
        "side_detail": {"chosen_edge": 0.51},
    }
    result = write_rationale(call, llm=llm)
    assert result.source == "template"
    assert result.cost_usd == 0
    assert "Paper-only" in result.text
    assert "CALL_DOWN" in result.text


def test_spend_cap_blocks_api_and_falls_back(tmp_path: Path):
    called = {"n": 0}

    def opener(req, timeout=30):
        called["n"] += 1
        return json.dumps({
            "choices": [{"message": {"content": "should not be used"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 10},
        }).encode()

    spend = tmp_path / "spend.json"
    spend.write_text(json.dumps({"spent_usd": 1.0, "calls": []}), encoding="utf-8")
    llm = XavaLLM(api_key="xk_test_not_real", spend_path=spend, spend_cap_usd=1.0, opener=opener)
    result = llm.complete(
        system="sys",
        user="hello",  # already at the $1 cap, so any preflight estimate must be refused
        fallback="TEMPLATE_OK",
        purpose="test",
        expected_output_tokens=256,
    )
    assert called["n"] == 0
    assert result.source == "template_spend_cap"
    assert result.text == "TEMPLATE_OK"
    assert "spend_cap" in (result.error or "")


def test_cap_config_cannot_exceed_ten(tmp_path: Path):
    llm = XavaLLM(api_key="", spend_path=tmp_path / "s.json", spend_cap_usd=999)
    assert llm.cap_usd == 10.0


def test_xava_success_records_spend(tmp_path: Path):
    def opener(req, timeout=30):
        assert "Authorization" in req.headers
        assert req.headers["Authorization"].startswith("Bearer ")
        return json.dumps({
            "choices": [{"message": {"content": "A cautious paper rationale."}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 50},
        }).encode()

    llm = XavaLLM(api_key="xk_test_not_real", spend_path=tmp_path / "s.json", spend_cap_usd=1.0, opener=opener)
    result = llm.complete(system="s", user="u", fallback="NO", purpose="test", expected_output_tokens=50)
    assert result.source == "xava"
    assert result.text == "A cautious paper rationale."
    assert result.cost_usd > 0
    assert result.spent_usd == result.cost_usd


def test_daily_summary_states_sample_size_and_brier():
    board = {
        "n_resolved": 8,
        "n_wins": 5,
        "n_losses": 3,
        "n_skips": 3,
        "n_blocks": 0,
        "paper_pnl_usd": 12.34,
        "fee_drag_usd": 4.56,
        "model_brier": 0.26,
        "market_brier": 0.20,
        "edge_test": {"status": "insufficient_n", "min_resolved_calls": 200, "STOPPED_NO_EDGE": False},
    }
    text = template_daily_summary(board)
    assert "n=8" in text
    assert "0.260" in text and "0.200" in text
    assert "worse than" in text
    assert "not evidence of an edge" in text.lower() or "not a claim" in text.lower() or "not evidence" in text


def test_cost_estimate_positive_and_tiny():
    est = cost_estimate()
    assert est["model"] == "openai/gpt-5-nano"
    assert est["input_usd_per_1m"] == 0.05
    assert est["output_usd_per_1m"] == 0.40
    assert 0 < est["usd_per_day"] < 0.05


def test_decide_and_run_once_offline(tmp_path: Path):
    now = datetime(2026, 11, 23, 18, 5, tzinfo=timezone.utc)
    window_ts = int(now.timestamp()) // 900 * 900
    end = datetime.fromtimestamp(window_ts + 900, tz=timezone.utc)
    market = {
        "slug": f"btc-updown-15m-{window_ts}",
        "closed": False,
        "end_date": end.isoformat(),
        "event_start_time": datetime.fromtimestamp(window_ts, tz=timezone.utc).isoformat(),
        "market_p_up": 0.75,
        "ask_up": 0.75,
        "ask_down": 0.26,
    }
    lookback = 80
    open_times = [window_ts - 60 * (lookback - i) for i in range(lookback)]
    closes = [60100.0]
    for i in range(lookback - 1):
        closes.append(closes[-1] * 0.9997)
    closes[-1] = 59800.0
    spot_res = HttpResult(source="t", status="ok", data={"price": 59800.0, "venue": "fixture"})
    candles_res = HttpResult(source="t", status="ok", data={"closes": closes, "open_times": open_times, "venue": "fixture"})
    bu = {
        "min_edge": 0.04,
        "fee_rate": 0.05,
        "extra_spread_buffer": 0.01,
        "min_seconds_remaining": 180,
        "model": {"n_paths": 400, "seed": 1},
    }
    row = decide(bu | {"position_size_usd": 35, "position_size_usd_min": 25, "position_size_usd_max": 50,
                       "timezone": "America/Creston", "loss_pause_hours": 2,
                       "max_paper_calls_per_day": 10, "max_daily_loss_usd": 105},
                 {}, [], market, spot_res, candles_res, now=now, slug=market["slug"], window_ts=window_ts)
    assert row["decision"] in {"CALL_UP", "CALL_DOWN", "SKIP", "BLOCK"}
    assert "BUY" not in row["decision"]
    # Spot is well below the window open with downward ticks, so Down should have edge.
    assert row["decision"] == "CALL_DOWN"
    assert row["status"] == "open"

    llm = XavaLLM(api_key="", spend_path=tmp_path / "s.json")
    result = run_once(
        tmp_path / "data",
        bu,
        now=now,
        settle_after=False,
        llm=llm,
        market_summary=market,
        spot_res=spot_res,
        candles_res=candles_res,
    )
    assert result["decision"]["rationale_source"] == "template"
    assert result["scoreboard"]["n_open"] == 1
    assert "n=" in result["daily_summary"] or "resolved" in result["daily_summary"]
