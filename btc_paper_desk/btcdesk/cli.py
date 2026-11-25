"""CLI for the cut-down BTC paper desk."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from btcdesk import ledger
from btcdesk.config import merge_config
from btcdesk.rationale import cost_estimate, mode_from_sources
from btcdesk.report import format_scoreboard_md, write_report
from btcdesk.scoreboard import build_scoreboard
from btcdesk.settle import settle_open_calls
from shared.xava_llm import (
    DEFAULT_MODEL,
    DEFAULT_SPEND_CAP_USD,
    MAX_SPEND_CAP_USD,
    format_cost_log,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="btcdesk",
        description=(
            "Paper-only BTC up/down desk for the Xava Builders Challenge. "
            "No keys, wallets, or real bets. Official entry path: set XAVA_API_KEY "
            "and run `btcdesk demo`. Template mode is an offline fallback only."
        ),
    )
    parser.add_argument("--data-dir", type=Path, default=Path("data/btc_paper_desk"), help="Ledger directory")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="Snapshot the live 15-minute market and log a paper call")
    p_run.add_argument("--no-settle", action="store_true")
    sub.add_parser("settle", help="Resolve open paper calls")
    sub.add_parser("scoreboard", help="Print the honest scoreboard")
    p_rep = sub.add_parser("report", help="Write markdown and JSON reports")
    p_rep.add_argument("--out-dir", type=Path, default=Path("demo"))
    p_demo = sub.add_parser(
        "demo",
        help="Official demo: Xava writes the rationale, summary, and findings brief when XAVA_API_KEY is set",
    )
    p_demo.add_argument("--out-dir", type=Path, default=None)
    p_demo.add_argument(
        "--offline",
        action="store_true",
        help="Force the template fallback (NOT the challenge entry)",
    )
    sub.add_parser(
        "estimate-cost",
        help="Dry-run token and USD estimate for a full demo run (does not call Xava)",
    )

    args = parser.parse_args(argv)
    bu = merge_config()
    data_dir = args.data_dir

    if args.cmd == "estimate-cost":
        est = cost_estimate()
        print(json.dumps(est, indent=2))
        demo = est["demo_run"]
        print(
            f"Dry-run demo: {demo['n_calls']} planned Xava calls, "
            f"{demo['input_tokens']} input + {demo['output_tokens']} output tokens, "
            f"${demo['usd']:.8f} at list price. "
            f"Hard spend cap defaults to ${DEFAULT_SPEND_CAP_USD:.2f} and cannot exceed "
            f"${MAX_SPEND_CAP_USD:.2f}. Default model: {DEFAULT_MODEL}. "
            "No request is sent by this command.",
            file=sys.stderr,
        )
        return 0
    if args.cmd == "demo":
        from btcdesk.demo import run_demo

        out = args.out_dir or (Path(__file__).resolve().parents[1] / "demo")
        result = run_demo(out, offline=args.offline)
        print(result["banner"])
        print(result["summary_path"])
        print(result["findings_path"])
        print(result["scoreboard_path"])
        print(format_cost_log(result["cost_log"]), end="")
        return 0
    if args.cmd == "run":
        from btcdesk.runner import run_once
        from shared.xava_llm import XavaLLM

        llm = XavaLLM()
        result = run_once(data_dir, bu, settle_after=not args.no_settle, llm=llm)
        mode, banner = mode_from_sources(result.get("cost_log", {}).get("calls") or [], llm=llm)
        print(banner, file=sys.stderr)
        d = result["decision"]
        print(f"slug={d.get('slug')} decision={d.get('decision')} status={d.get('status')}")
        print(f"model_p_up={d.get('model_p_up')} market_p_up={d.get('market_p_up')} entry_ask={d.get('entry_ask')}")
        print(f"reasons={d.get('reasons')}")
        print(f"rationale_source={d.get('rationale_source')}")
        print(d.get("rationale") or "")
        sb = result["scoreboard"]
        print(
            f"scoreboard resolved={sb['n_resolved']} wins={sb['n_wins']} losses={sb['n_losses']} "
            f"skips={sb['n_skips']} pnl={sb['paper_pnl_usd']} fees={sb['fee_drag_usd']} "
            f"edge_test={sb['edge_test'].get('status')}"
        )
        print(result.get("daily_summary") or "")
        if result.get("cost_log"):
            print(format_cost_log(result["cost_log"]), end="")
        return 0
    if args.cmd == "settle":
        actions = settle_open_calls(data_dir, bu)
        print(json.dumps(actions, indent=2, default=str))
        return 0
    if args.cmd == "scoreboard":
        board = build_scoreboard(ledger.load_calls(data_dir), edge_test_cfg=bu.get("edge_test") or {})
        print(json.dumps(board, indent=2, default=str))
        return 0
    if args.cmd == "report":
        board = build_scoreboard(ledger.load_calls(data_dir), edge_test_cfg=bu.get("edge_test") or {})
        from btcdesk.rationale import write_daily_summary
        from shared.xava_llm import XavaLLM, aggregate_usage, usage_record

        llm = XavaLLM()
        summary = write_daily_summary(board, llm=llm)
        usage = aggregate_usage([usage_record(summary, "btc_daily_summary")], cap_usd=llm.cap_usd)
        _mode, banner = mode_from_sources(usage.get("calls") or [], llm=llm)
        print(banner, file=sys.stderr)
        md, js = write_report(data_dir, args.out_dir, edge_test_cfg=bu.get("edge_test") or {}, summary=summary.text)
        print(format_scoreboard_md(board, summary=summary.text))
        print(f"report_md={md}")
        print(f"report_json={js}")
        print(format_cost_log(usage), end="")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
