"""CLI for the cut-down BTC paper desk."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from btcdesk import ledger
from btcdesk.config import merge_config
from btcdesk.rationale import cost_estimate
from btcdesk.report import format_scoreboard_md, write_report
from btcdesk.scoreboard import build_scoreboard
from btcdesk.settle import settle_open_calls
from shared.xava_llm import DEFAULT_MODEL, DEFAULT_SPEND_CAP_USD, MAX_SPEND_CAP_USD


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="btcdesk",
        description="Paper-only BTC up/down desk. No keys, wallets, or real bets.",
    )
    parser.add_argument("--data-dir", type=Path, default=Path("data/btc_paper_desk"), help="Ledger directory")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="Snapshot the live 15-minute market and log a paper call")
    p_run.add_argument("--no-settle", action="store_true")
    sub.add_parser("settle", help="Resolve open paper calls")
    sub.add_parser("scoreboard", help="Print the honest scoreboard")
    p_rep = sub.add_parser("report", help="Write markdown and JSON reports")
    p_rep.add_argument("--out-dir", type=Path, default=Path("demo"))
    p_demo = sub.add_parser("demo", help="Run the offline fixture demo ($0, no network, no Xava key)")
    p_demo.add_argument("--out-dir", type=Path, default=None)
    sub.add_parser("estimate-cost", help="Print expected Xava spend per run/day at list price")

    args = parser.parse_args(argv)
    bu = merge_config()
    data_dir = args.data_dir

    if args.cmd == "estimate-cost":
        print(json.dumps(cost_estimate(), indent=2))
        print(
            f"Hard spend cap defaults to ${DEFAULT_SPEND_CAP_USD:.2f} and cannot exceed ${MAX_SPEND_CAP_USD:.2f}. "
            f"Default model: {DEFAULT_MODEL}. No request is sent unless XAVA_API_KEY is set.",
            file=sys.stderr,
        )
        return 0
    if args.cmd == "demo":
        from btcdesk.demo import run_demo

        out = args.out_dir or (Path(__file__).resolve().parents[1] / "demo")
        result = run_demo(out)
        print(result["summary_path"])
        print(result["scoreboard_path"])
        return 0
    if args.cmd == "run":
        from btcdesk.runner import run_once
        from shared.xava_llm import XavaLLM

        result = run_once(data_dir, bu, settle_after=not args.no_settle, llm=XavaLLM())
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
        from shared.xava_llm import XavaLLM

        summary = write_daily_summary(board, llm=XavaLLM())
        md, js = write_report(data_dir, args.out_dir, edge_test_cfg=bu.get("edge_test") or {}, summary=summary.text)
        print(format_scoreboard_md(board, summary=summary.text))
        print(f"report_md={md}")
        print(f"report_json={js}")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
