"""Append-only JSONL ledger for paper calls. Paths are relative or caller-supplied."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def iso(now: datetime | None = None) -> str:
    dt = now or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _data_dir(root: Path) -> Path:
    return Path(root)


def calls_path(root: Path) -> Path:
    return _data_dir(root) / "calls.jsonl"


def snapshots_path(root: Path) -> Path:
    return _data_dir(root) / "snapshots.jsonl"


def state_path(root: Path) -> Path:
    return _data_dir(root) / "state.json"


def _append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, default=str) + "\n")


def load_calls(root: Path) -> list[dict[str, Any]]:
    path = calls_path(root)
    if not path.exists():
        return []
    out: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def save_calls(root: Path, calls: list[dict[str, Any]]) -> None:
    path = calls_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in calls:
            f.write(json.dumps(row, default=str) + "\n")


def append_call(root: Path, row: dict[str, Any]) -> dict[str, Any]:
    if "logged_at" not in row:
        row["logged_at"] = iso()
    _append_jsonl(calls_path(root), row)
    return row


def append_snapshot(root: Path, row: dict[str, Any]) -> dict[str, Any]:
    if "logged_at" not in row:
        row["logged_at"] = iso()
    _append_jsonl(snapshots_path(root), row)
    return row


def load_state(root: Path) -> dict[str, Any]:
    path = state_path(root)
    if not path.exists():
        return {"STOPPED_NO_EDGE": False, "updated_at": None, "edge_test": None}
    return json.loads(path.read_text(encoding="utf-8"))


def save_state(root: Path, state: dict[str, Any]) -> None:
    state = dict(state)
    state["updated_at"] = iso()
    path = state_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, default=str) + "\n", encoding="utf-8")
