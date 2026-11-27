"""Entry gates: loss pause, daily caps, STOPPED_NO_EDGE. Fixed size never scales."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Optional
from zoneinfo import ZoneInfo


def desk_now(tz_name: str = "America/Creston") -> datetime:
    return datetime.now(ZoneInfo(tz_name))


def day_key(dt: datetime, tz_name: str = "America/Creston") -> str:
    local = dt.astimezone(ZoneInfo(tz_name))
    return local.strftime("%Y-%m-%d")


def fixed_size_usd(bu: dict[str, Any]) -> float:
    size = float(bu.get("position_size_usd") or 35.0)
    lo = float(bu.get("position_size_usd_min") or 25.0)
    hi = float(bu.get("position_size_usd_max") or 50.0)
    if size < lo or size > hi:
        raise ValueError(f"position_size_usd {size} outside [{lo}, {hi}]")
    return size


def in_loss_pause(
    calls: list[dict[str, Any]],
    *,
    loss_pause_hours: float,
    now: Optional[datetime] = None,
    tz_name: str = "America/Creston",
) -> tuple[bool, Optional[str]]:
    now = now or desk_now(tz_name)
    pause = timedelta(hours=float(loss_pause_hours))
    last_loss_at = None
    for c in calls:
        if c.get("status") != "resolved" or c.get("won") is not False:
            continue
        closed = c.get("resolved_at") or c.get("closed_at")
        if not closed:
            continue
        try:
            dt = datetime.fromisoformat(str(closed).replace("Z", "+00:00"))
        except ValueError:
            continue
        if last_loss_at is None or dt > last_loss_at:
            last_loss_at = dt
    if last_loss_at is None:
        return False, None
    if last_loss_at.tzinfo is None:
        last_loss_at = last_loss_at.replace(tzinfo=ZoneInfo(tz_name))
    if now - last_loss_at < pause:
        return True, last_loss_at.isoformat()
    return False, last_loss_at.isoformat()


def daily_caps_hit(
    calls: list[dict[str, Any]],
    *,
    max_calls: int,
    max_loss_usd: float,
    now: Optional[datetime] = None,
    tz_name: str = "America/Creston",
) -> tuple[bool, str]:
    now = now or desk_now(tz_name)
    key = day_key(now, tz_name)
    day_calls = []
    for c in calls:
        if c.get("decision") not in ("CALL_UP", "CALL_DOWN"):
            continue
        ts = c.get("decided_at") or c.get("opened_at")
        if not ts:
            continue
        try:
            dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        except ValueError:
            continue
        if day_key(dt, tz_name) == key:
            day_calls.append(c)
    if len(day_calls) >= int(max_calls):
        return True, f"max_paper_calls_per_day:{len(day_calls)}>={max_calls}"
    pnl = 0.0
    for c in day_calls:
        if c.get("status") == "resolved" and c.get("pnl_usd") is not None:
            pnl += float(c["pnl_usd"])
    if pnl <= -abs(float(max_loss_usd)):
        return True, f"max_daily_loss_usd:{pnl}<=-{abs(max_loss_usd)}"
    return False, f"ok:day={key}:calls={len(day_calls)}:pnl={pnl}"


def entry_allowed(
    calls: list[dict[str, Any]],
    state: dict[str, Any],
    bu: dict[str, Any],
    *,
    now: Optional[datetime] = None,
) -> tuple[bool, str]:
    if state.get("STOPPED_NO_EDGE"):
        return False, "STOPPED_NO_EDGE"
    tz = bu.get("timezone") or "America/Creston"
    paused, when = in_loss_pause(
        calls,
        loss_pause_hours=float(bu.get("loss_pause_hours") or 2),
        now=now,
        tz_name=tz,
    )
    if paused:
        return False, f"loss_pause:last_loss_at={when}"
    hit, why = daily_caps_hit(
        calls,
        max_calls=int(bu.get("max_paper_calls_per_day") or 10),
        max_loss_usd=float(bu.get("max_daily_loss_usd") or 105),
        now=now,
        tz_name=tz,
    )
    if hit:
        return False, why
    return True, "ok"
