from __future__ import annotations

from pathlib import Path

from horsepicks.demo import run_demo
from horsepicks.ledger import COLUMNS, read_picks


def test_demo_writes_outputs(tmp_path: Path):
    result = run_demo(
        tmp_path,
        extra_cards=[Path(__file__).resolve().parents[1] / "demo" / "sample_australian_style_card.txt"],
    )
    summary = Path(result["summary_path"]).read_text(encoding="utf-8")
    assert "Paper only" in summary
    assert "XAVA_API_KEY was not set" in summary
    assert "no-play" in summary.lower()
    rows = read_picks(result["csv_path"])
    assert rows
    assert list(rows[0].keys()) == COLUMNS
