from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from btcdesk.httputil import HttpResult
from btcdesk.demo import run_demo
from btcdesk.rationale import (
    cost_estimate,
    estimate_demo_cost,
    template_daily_summary,
    template_findings_brief,
    write_daily_summary,
    write_rationale,
)
from btcdesk.runner import decide, run_once
from btcdesk.scoreboard import build_scoreboard
from shared.xava_llm import (
    DEFAULT_MAX_COMPLETION_TOKENS,
    DEFAULT_USER_AGENT,
    MAX_SPEND_CAP_USD,
    XavaLLM,
    clamp_spend_cap,
)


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
    assert est["spend_cap_usd"] == 1.0
    assert est["max_spend_cap_usd"] == 10.0
    demo = est["demo_run"]
    assert demo["n_calls"] == 3
    assert 0 < demo["usd"] < 0.05
    purposes = [c["purpose"] for c in demo["calls"]]
    assert purposes == ["btc_call_rationale", "btc_daily_summary", "btc_findings_brief"]
    assert "no request is sent" in demo["note"].lower()


def test_estimate_demo_cost_is_dry_run(monkeypatch):
    called = {"n": 0}

    def boom(*args, **kwargs):
        called["n"] += 1
        raise AssertionError("estimate must not open the network")

    monkeypatch.setattr("urllib.request.urlopen", boom)
    est = estimate_demo_cost()
    assert called["n"] == 0
    assert est["input_tokens"] > 0 and est["output_tokens"] > 0
    assert est["usd"] == est["calls"][0]["usd"] + est["calls"][1]["usd"] + est["calls"][2]["usd"]


def test_findings_brief_template_is_honest():
    from btcdesk.rationale import load_findings_snapshot

    text = template_findings_brief(load_findings_snapshot())
    assert "21" in text and "12 wins" in text and "9 losses" in text
    assert "174.12" in text
    assert "worse than" in text and "better calibrated" in text
    assert "0.302" in text and "0.182" in text
    assert "500" in text and "34.6%" in text
    assert "no edge" in text
    assert "not evidence of an edge" in text.lower() or "not the same as" in text.lower() or "not evidence" in text.lower()


def test_demo_offline_is_labeled_not_the_entry(tmp_path, monkeypatch):
    monkeypatch.delenv("XAVA_API_KEY", raising=False)
    result = run_demo(tmp_path, offline=True)
    assert result["mode"] == "offline_fallback"
    assert "NOT the Xava Builders Challenge entry" in result["banner"]
    assert result["cost_log"]["usd"] == 0
    assert result["cost_log"]["n_calls"] == 3
    assert result["scoreboard"]["n_resolved"] == 21
    assert result["scoreboard"]["n_wins"] == 12
    assert result["scoreboard"]["n_losses"] == 9
    summary = Path(result["summary_path"]).read_text(encoding="utf-8")
    findings = Path(result["findings_path"]).read_text(encoding="utf-8")
    board = Path(result["scoreboard_path"]).read_text(encoding="utf-8")
    for doc in (summary, findings, board):
        assert "NOT the Xava Builders Challenge entry" in doc
    assert "21" in findings and "no edge" in findings.lower()
    assert (tmp_path / "cost_log.json").is_file()


def test_demo_xava_primary_records_cost_log(tmp_path):
    def opener(req, timeout=30):
        body = req.data.decode("utf-8") if isinstance(req.data, (bytes, bytearray)) else str(req.data)
        # Tight, honest text so we can assert material contribution.
        if "findings brief" in body.lower() or "frozen paper snapshot" in body:
            content = (
                "Paper briefing, n=21 resolved (12 wins, 9 losses), paper P&L +$174.12. "
                "Model Brier 0.302 is worse than the market 0.182, so the market is better calibrated. "
                "Five-minute longshot: 500 markets, 34.6% hit rate vs 35.0c break-even, no edge found. "
                "This is not financial advice."
            )
        else:
            content = (
                "Paper-only summary: n=21 resolved calls, 12 wins and 9 losses, "
                "P&L $174.12 after fees. Market Brier is better. Not an edge."
            )
        return json.dumps({
            "choices": [{"message": {"content": content}}],
            "usage": {"prompt_tokens": 180, "completion_tokens": 70},
        }).encode()

    llm = XavaLLM(api_key="xk_test_not_real", spend_path=tmp_path / "s.json", spend_cap_usd=1.0, opener=opener)
    result = run_demo(tmp_path / "out", llm=llm)
    assert result["mode"] == "xava_entry"
    assert "Xava Builders Challenge entry" in result["banner"]
    assert "NOT the Xava" not in result["banner"]
    assert result["cost_log"]["n_xava_calls"] == 3
    assert result["cost_log"]["usd"] > 0
    assert result["cost_log"]["usd"] < 1.0
    assert result["cost_log"]["cap_usd"] == 1.0
    findings = Path(result["findings_path"]).read_text(encoding="utf-8")
    assert "Source: xava" in findings
    assert "better calibrated" in findings.lower() or "0.182" in findings
    assert "no edge" in findings.lower()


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


def _header(req, name: str) -> str:
    # urllib title-cases headers, e.g. "User-agent"
    for key, value in req.header_items():
        if key.lower() == name.lower():
            return value
    return req.headers.get(name) or req.headers.get(name.title()) or ""


def test_request_shape_is_cloudflare_and_nano_safe(tmp_path: Path):
    seen = {}

    def opener(req, timeout=30):
        seen["ua"] = _header(req, "User-Agent")
        seen["payload"] = json.loads(req.data.decode("utf-8"))
        return json.dumps({
            "choices": [{"message": {"content": "ok"}}],
            "usage": {"prompt_tokens": 8, "completion_tokens": 4},
        }).encode()

    llm = XavaLLM(api_key="xk_test_not_real", spend_path=tmp_path / "s.json", spend_cap_usd=1.0, opener=opener)
    result = llm.complete(system="s", user="u", fallback="NO", purpose="test", expected_output_tokens=160)
    assert result.source == "xava"
    assert seen["ua"] == DEFAULT_USER_AGENT
    assert "Python-urllib" not in seen["ua"]
    payload = seen["payload"]
    assert payload["max_completion_tokens"] == DEFAULT_MAX_COMPLETION_TOKENS
    assert "temperature" not in payload
    assert "max_tokens" not in payload


def test_httperror_snippet_is_logged_without_the_key(tmp_path: Path):
    secret = "xk_test_secret_value_not_real"

    def opener(req, timeout=30):
        raise urllib.error.HTTPError(
            req.full_url,
            403,
            "Forbidden",
            hdrs=None,
            fp=BytesIO(b'{"title":"Error 1010: Access denied","detail":"browser_signature_banned"}'),
        )

    llm = XavaLLM(api_key=secret, spend_path=tmp_path / "s.json", spend_cap_usd=1.0, opener=opener)
    result = llm.complete(system="s", user="u", fallback="TEMPLATE_OK", purpose="test")
    assert result.source == "template_error"
    assert result.text == "TEMPLATE_OK"
    assert result.error and "403" in result.error and "1010" in result.error
    assert secret not in (result.error or "")
    assert secret[:20] not in (result.error or "")


def test_demo_banner_follows_actual_sources_on_error(tmp_path: Path):
    def opener(req, timeout=30):
        raise urllib.error.HTTPError(
            req.full_url,
            403,
            "Forbidden",
            hdrs=None,
            fp=BytesIO(b'{"title":"Error 1010"}'),
        )

    llm = XavaLLM(api_key="xk_test_not_real", spend_path=tmp_path / "s.json", spend_cap_usd=1.0, opener=opener)
    result = run_demo(tmp_path / "out", llm=llm)
    assert result["mode"] == "offline_fallback"
    assert "NOT the Xava Builders Challenge entry" in result["banner"]
    assert result["cost_log"]["n_xava_calls"] == 0
    summary = Path(result["summary_path"]).read_text(encoding="utf-8")
    assert "NOT the Xava Builders Challenge entry" in summary
    assert "Xava Builders Challenge entry." not in summary.split("NOT the Xava Builders Challenge entry")[0] or "NOT the" in result["banner"]


def test_cli_runs_from_repo_root_without_pythonpath():
    repo = Path(__file__).resolve().parents[2]
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    proc = subprocess.run(
        [sys.executable, "-m", "btcdesk", "estimate-cost"],
        cwd=str(repo),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    assert "demo_run" in proc.stdout


def test_empty_content_records_usage_and_falls_back(tmp_path: Path):
    def opener(req, timeout=30):
        return json.dumps({
            "choices": [{"message": {"content": ""}, "finish_reason": "length"}],
            "usage": {
                "prompt_tokens": 20,
                "completion_tokens": 1500,
                "completion_tokens_details": {"reasoning_tokens": 1500},
            },
        }).encode()

    llm = XavaLLM(api_key="xk_test_not_real", spend_path=tmp_path / "s.json", spend_cap_usd=1.0, opener=opener)
    result = llm.complete(system="s", user="u", fallback="TEMPLATE_OK", purpose="test")
    assert result.source == "template_error"
    assert result.text == "TEMPLATE_OK"
    assert "empty_model_content" in (result.error or "")
    assert "length" in (result.error or "")
    assert result.output_tokens == 1500
    assert result.spent_usd > 0
