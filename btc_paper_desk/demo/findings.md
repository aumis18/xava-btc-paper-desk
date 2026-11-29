# Findings brief

MODE: Xava Builders Challenge entry. Inference via openai/gpt-5-nano at https://xavainf.com/v1. Spend cap $1.00 (hard max $10.00). Paper only; no keys, wallets, or live bets.

**Correction (29 November 2026).** The figures below are the official demo's frozen snapshot from 24 November 2026 (21 resolved, 12 wins and 9 losses, paper P&L +$174.12 after $10.55 in logged fees; model Brier 0.302 vs market 0.182). A 28 November review found those results were inflated by a stale entry-price bug: Gamma `bestAsk` (Up) and `1 - bestBid` (Down) were stale on fresh 15-minute markets, making CALL_UP entries about 15¢ too cheap on average. The official Xava-written text has **not** been regenerated. Restated final result over 32 resolved calls, with the desk marked `STOPPED_NO_EDGE` on 29 November 2026: **18 wins and 14 losses**; paper P&L **+$110.36** (displayed-price / Gamma outcomePrices basis) to **+$185.76** (last-trade / CLOB basis); fees about **$33**. Model Brier **0.319** vs market **0.194**, about 2.1 standard errors worse. A quote-divergence guard exists on branch `fix/btc-updown-entry-price` and has not been promoted.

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

Source: xava. Cost $0.00148975.
