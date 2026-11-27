MODE: Xava Builders Challenge entry. Inference via openai/gpt-5-nano at https://xavainf.com/v1. Spend cap $1.00 (hard max $10.00). Paper only; no keys, wallets, or live bets.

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

Daily scoreboard summary (as of 2026-11-24 6:05 PM MST):
Resolved sample size: 21. n_wins=12, n_losses=9, n_skips=199, n_blocks=0. Paper PnL: 174.119338 USD; Fee drag: 10.552579 USD.
Model Brier: 0.3018252976190476; Market Brier: 0.18238928571428573. Comparison: market Brier is lower than model Brier (market more accurate on Brier).
Edge test: status insufficient_n (min_resolved_calls=200). interim_report_at=25; n_resolved=21; STOPPED_NO_EDGE=False; model_beats_market_brier=False.

## Findings brief

Honest findings brief (paper-only; no wallets, keys, or live bets). Snapshot as of 2026-11-24 6:05 PM MST.

15-minute market: Polymarket btc-updown-15m.
Sample sizes: n_resolved 21; n_wins 12; n_losses 9; n_open 0; n_skips 199.
Paper P&L USD 174.119338; fee_drag USD 10.552579.
Model Brier 0.3018253 vs Market Brier 0.1823893 — market is better calibrated (lower is better).
Edge test: status insufficient_n (min_resolved_calls 200); n_resolved 21; STOPPED_NO_EDGE false.
Examples: cheap_ask_win — Up; model_p_up 0.3925; market_p_up 0.325; entry 0.19; outcome Up; pnl 148.833471; fee 0.377055.
Overconfident_loss — Up; model_p_up 0.0605; market_p_up 0.725; entry 0.1; outcome Up; pnl -35.2205; fee 0.2205.

Five-minute longshot:
Sampled across 500 markets; hits 173; hit_rate 0.346; break_even ~0.35; avg_implied 0.328; paper_pnl USD -19.11; fees USD 578.87; verdict: no edge.

Takeaway: positive paper P&L is not edge, especially with small samples or a single cheap-ask win dominating.
