MODE: offline template fallback. This is NOT the Xava Builders Challenge entry. The official entry uses Xava inference (model openai/gpt-5-nano at https://xavainf.com/v1) when XAVA_API_KEY is set.

# BTC up/down paper scoreboard

Paper only. No live bets, keys, or wallets.

- Resolved calls: **21** (12 wins, 9 losses)
- Open: 0; skips: 199; blocks: 0
- Paper P&L: $174.12 after $10.55 documented taker fees
- Model Brier: 0.302; market Brier: 0.182 (lower is better)
- Edge-test status: insufficient_n (21 of 200 resolved calls)
- STOPPED_NO_EDGE: False

Fees use Polymarket's documented taker formula `shares * 0.05 * p * (1-p)`.
This scoreboard does not claim an edge unless the edge test has passed at the required sample size.

## Daily summary

Paper scoreboard, n=21 resolved calls (12 wins, 9 losses), 199 skips, paper P&L $174.12 after $10.55 in documented taker fees. Model Brier 0.302 is worse than the market's 0.182 (lower is better) on these 21 resolved calls. Edge-test status: insufficient_n (21 of 200 resolved calls required). This is not evidence of an edge. No live bets were placed. As of 2026-11-24 6:05 PM MST.

## Findings brief

Honest paper briefing as of 2026-11-24 6:05 PM MST. 15-minute desk: 21 resolved calls (12 wins, 9 losses), paper P&L $174.12 after $10.55 in logged fees. Model Brier 0.302 is worse than the market's 0.182 (lower is better), so the market is better calibrated on this sample. Edge-test status: insufficient_n (21 of 200 resolved calls required). Positive paper P&L is not evidence of an edge. A 2026-11-20 9:08 AM MST CALL_UP at 19¢ paid $148.83 and accounts for most of that P&L. On 2026-11-24 4:11 PM MST the model put P(Up) at 6.0% against a 72.5¢ Up market and lost $35.22 when the outcome was Up. Five-minute longshot (trade_first_touch, 500 markets): hit rate 34.6% versus 32.8¢ implied and a 35.0¢ break-even, paper P&L $-19.11 after $578.87 in fees. Verdict: no edge. No live bets were placed.
