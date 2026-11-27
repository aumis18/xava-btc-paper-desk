"""Markdown + JSON reports for the paper desk."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from btcdesk import ledger
from btcdesk.scoreboard import build_scoreboard


def format_scoreboard_md(board: dict[str, Any], *, summary: Optional[str] = None) -> str:
    et = board.get("edge_test") or {}
    mb = board.get("model_brier")
    kb = board.get("market_brier")
    lines = [
        "# BTC up/down paper scoreboard",
        "",
        "Paper only. No live bets, keys, or wallets.",
        "",
        f"- Resolved calls: **{board.get('n_resolved')}** ({board.get('n_wins')} wins, {board.get('n_losses')} losses)",
        f"- Open: {board.get('n_open')}; skips: {board.get('n_skips')}; blocks: {board.get('n_blocks')}",
        f"- Paper P&L: ${board.get('paper_pnl_usd'):.2f} after ${board.get('fee_drag_usd'):.2f} documented taker fees",
        f"- Model Brier: {'n/a' if mb is None else f'{mb:.3f}'}; market Brier: {'n/a' if kb is None else f'{kb:.3f}'} (lower is better)",
        f"- Edge-test status: {et.get('status')} ({et.get('n_resolved')} of {et.get('min_resolved_calls')} resolved calls)",
        f"- STOPPED_NO_EDGE: {et.get('STOPPED_NO_EDGE')}",
        "",
        "Fees use Polymarket's documented taker formula `shares * 0.05 * p * (1-p)`.",
        "This scoreboard does not claim an edge unless the edge test has passed at the required sample size.",
    ]
    if summary:
        lines.extend(["", "## Daily summary", "", summary])
    return "\n".join(lines) + "\n"


def write_report(
    data_dir: Path,
    out_dir: Path,
    *,
    edge_test_cfg: dict[str, Any],
    summary: Optional[str] = None,
    run: Optional[dict[str, Any]] = None,
) -> tuple[Path, Path]:
    calls = ledger.load_calls(data_dir)
    board = build_scoreboard(calls, edge_test_cfg=edge_test_cfg)
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / "scoreboard.md"
    json_path = out_dir / "scoreboard.json"
    md_path.write_text(format_scoreboard_md(board, summary=summary), encoding="utf-8")
    payload = {"scoreboard": board, "daily_summary": summary, "run_decision": (run or {}).get("decision")}
    json_path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    return md_path, json_path
