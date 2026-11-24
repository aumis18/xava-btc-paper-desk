"""Short-horizon bootstrap Monte Carlo for P(BTC up) over a remaining window."""

from __future__ import annotations

import math
import random
from typing import Sequence


def log_returns(closes: Sequence[float]) -> list[float]:
    out: list[float] = []
    for i in range(1, len(closes)):
        a, b = float(closes[i - 1]), float(closes[i])
        if a > 0 and b > 0:
            out.append(math.log(b / a))
    return out


def monte_carlo_p_up(
    closes: Sequence[float],
    *,
    spot: float,
    window_open: float,
    minutes_remaining: float,
    n_paths: int = 2000,
    seed: int = 42,
) -> dict:
    """Bootstrap 1-minute log returns to estimate P(end_spot >= window_open).

    If inputs are insufficient, status=unavailable. Never invents closes.
    """
    if spot is None or spot <= 0 or window_open is None or window_open <= 0:
        return {
            "p_up": None,
            "status": "unavailable",
            "error": "spot_or_window_open_missing",
            "n_paths": 0,
            "minutes_remaining": minutes_remaining,
        }
    rets = log_returns(closes)
    if len(rets) < 10:
        return {
            "p_up": None,
            "status": "unavailable",
            "error": "insufficient_returns",
            "n_paths": 0,
            "n_returns": len(rets),
            "minutes_remaining": minutes_remaining,
        }
    steps = max(0, int(math.ceil(float(minutes_remaining))))
    rng = random.Random(seed)
    if steps == 0:
        p = 1.0 if spot >= window_open else 0.0
        return {
            "p_up": p,
            "status": "ok",
            "error": None,
            "n_paths": 1,
            "steps": 0,
            "n_returns": len(rets),
            "minutes_remaining": minutes_remaining,
            "method": "deterministic_no_time",
        }
    wins = 0
    for _ in range(int(n_paths)):
        s = math.log(spot)
        for _step in range(steps):
            s += rng.choice(rets)
        if math.exp(s) >= window_open:
            wins += 1
    return {
        "p_up": wins / float(n_paths),
        "status": "ok",
        "error": None,
        "n_paths": int(n_paths),
        "steps": steps,
        "n_returns": len(rets),
        "minutes_remaining": minutes_remaining,
        "method": "bootstrap_log_returns",
        "window_open": window_open,
        "spot": spot,
    }
