"""Cut-down, standalone BTC up/down paper desk.

Paper only. Public read-only market and spot data. No keys, wallets, signing,
or real bets. Decision vocabulary is CALL_UP / CALL_DOWN / SKIP / BLOCK —
never BUY.
"""

DECISIONS = ("CALL_UP", "CALL_DOWN", "SKIP", "BLOCK")

__all__ = ["DECISIONS"]
