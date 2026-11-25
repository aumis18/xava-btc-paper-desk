# BTC up/down paper scoreboard

Paper only. No live bets, keys, or wallets.

- Resolved calls: **9** (6 wins, 3 losses)
- Open: 1; skips: 3; blocks: 0
- Paper P&L: $115.34 after $8.15 documented taker fees
- Model Brier: 0.203; market Brier: 0.283 (lower is better)
- Edge-test status: insufficient_n (9 of 200 resolved calls)
- STOPPED_NO_EDGE: False

Fees use Polymarket's documented taker formula `shares * 0.05 * p * (1-p)`.
This scoreboard does not claim an edge unless the edge test has passed at the required sample size.

## Daily summary

MODE: offline template fallback. This is NOT the Xava Builders Challenge entry. The official entry uses Xava inference (model openai/gpt-5-nano at https://xavainf.com/v1) when XAVA_API_KEY is set.

Fixture decide-path only (not the published 21-call paper scoreboard).

