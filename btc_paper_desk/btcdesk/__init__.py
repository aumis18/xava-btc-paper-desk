"""Cut-down, standalone BTC up/down paper desk.

Paper only. Public read-only market and spot data. No keys, wallets, signing,
or real bets. Decision vocabulary is CALL_UP / CALL_DOWN / SKIP / BLOCK —
never BUY.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Make `shared` importable when the package is started as `python -m btcdesk`
# from the repo root (or from btc_paper_desk/) without a manual PYTHONPATH.
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

DECISIONS = ("CALL_UP", "CALL_DOWN", "SKIP", "BLOCK")

__all__ = ["DECISIONS"]
