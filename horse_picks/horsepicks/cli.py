"""CLI for the paper horse-picks summarizer."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from horsepicks.extract import cost_estimate, parse_and_lock
from horsepicks.ledger import write_picks
from horsepicks.parse import read_card_text
from shared.xava_llm import DEFAULT_MODEL, DEFAULT_SPEND_CAP_USD, MAX_SPEND_CAP_USD, XavaLLM


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="horsepicks",
        description="Paper-only horse-picks summarizer. No betting accounts or real bets.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_run = sub.add_parser("run", help="Parse a card and append locked paper picks to a CSV")
    p_run.add_argument("--card", type=Path, required=True, help="Race-card text or PDF")
    p_run.add_argument("--out", type=Path, default=Path("data/horse_picks/picks.csv"))
    p_run.add_argument("--append", action="store_true")
    p_run.add_argument("--reasons-out", type=Path, default=None, help="Optional markdown of reasons")
    p_demo = sub.add_parser("demo", help="Run the bundled synthetic demo, and sample cards if provided")
    p_demo.add_argument("--out-dir", type=Path, default=None)
    p_demo.add_argument("--card", type=Path, action="append", default=[], help="Optional extra card paths")
    sub.add_parser("estimate-cost", help="Print expected Xava spend per run/day at list price")

    args = parser.parse_args(argv)
    if args.cmd == "estimate-cost":
        print(json.dumps(cost_estimate(), indent=2))
        print(
            f"Hard spend cap defaults to ${DEFAULT_SPEND_CAP_USD:.2f} and cannot exceed ${MAX_SPEND_CAP_USD:.2f}. "
            f"Default model: {DEFAULT_MODEL}. No request is sent unless XAVA_API_KEY is set.",
            file=sys.stderr,
        )
        return 0
    if args.cmd == "demo":
        from horsepicks.demo import run_demo

        out = args.out_dir or (Path(__file__).resolve().parents[1] / "demo")
        result = run_demo(out, extra_cards=args.card)
        print(result["summary_path"])
        print(result["csv_path"])
        return 0
    if args.cmd == "run":
        text = read_card_text(args.card)
        llm = XavaLLM()
        card, picks = parse_and_lock(text, source_name=args.card.name, llm=llm)
        write_picks(args.out, picks, append=args.append)
        n_play = sum(1 for p in picks if p.pick != "no-play")
        print(f"card={args.card.name} races={len(picks)} paper_picks={n_play} no_plays={len(picks) - n_play}")
        if card.warning:
            print(card.warning)
        for p in picks:
            print(f"  race {p.race}: {p.pick} | {p.condition} | {p.rules_fired}")
        if args.reasons_out:
            args.reasons_out.parent.mkdir(parents=True, exist_ok=True)
            args.reasons_out.write_text(_reasons_md(card, picks), encoding="utf-8")
            print(f"reasons={args.reasons_out}")
        print(f"csv={args.out}")
        return 0
    return 2


def _reasons_md(card, picks) -> str:
    lines = [
        f"# Paper picks — {card.source_name}",
        "",
        "Paper only. No live bets.",
        "",
    ]
    if card.warning:
        lines += [f"> {card.warning}", ""]
    for p in picks:
        lines += [
            f"## Race {p.race} — {p.pick}",
            "",
            f"- Condition: {p.condition}",
            f"- Rules fired: {p.rules_fired or 'none'}",
            f"- Morning line: {p.morning_line or 'n/a'}",
            "",
            p.reasons or p.notes,
            "",
        ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
