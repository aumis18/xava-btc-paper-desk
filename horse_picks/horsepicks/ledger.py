"""CSV ledger with the same columns as the paper horse-picks log."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable

from horsepicks.pick import RacePick

COLUMNS = [
    "date",
    "track",
    "race",
    "condition",
    "rules_fired",
    "pick",
    "morning_line",
    "est_win_prob",
    "paper_bet",
    "logged_at",
    "finish",
    "final_odds",
    "payout",
    "net",
    "is_favorite",
    "benter_ok",
    "notes",
]


def write_picks(path: Path, picks: Iterable[RacePick], *, append: bool = False) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [p.to_csv_row() for p in picks]
    existing = path.exists() and path.stat().st_size > 0
    mode = "a" if append and existing else "w"
    with path.open(mode, encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        if mode == "w" or not existing:
            writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in COLUMNS})
    return path


def read_picks(path: Path) -> list[dict[str, str]]:
    with Path(path).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))
