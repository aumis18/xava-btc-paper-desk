# BTC honest paper desk

A cut-down, standalone paper desk for 15-minute Bitcoin Up/Down markets, and
the **single** Xava Builders Challenge entry in this repository.

It reads public Polymarket Gamma prices and public BTC spot/candles only.
It never sends an order, never holds a wallet, and never signs anything.

Decisions are `CALL_UP`, `CALL_DOWN`, `SKIP`, or `BLOCK`. `BUY` is not in
the vocabulary. Size is a flat $35 and does not grow with a score.

**Xava inference is the official entry.** Template output is an offline
fallback only and is labeled as not the entry.

## What it does

1. Snapshot the current `btc-updown-15m-{unix}` market (Gamma, read-only).
2. Estimate `P(Up)` with a bootstrap of recent 1-minute log returns, comparing
   current spot to the window-open price (an approximation of Polymarket's
   TWAP resolution — this is stated on every model record).
3. Compare model fair value to the market ask after the **documented
   Polymarket taker fee** `fee = shares * 0.05 * p * (1-p)` and a 1¢ buffer.
   Skip unless the remaining edge clears a 4¢ minimum.
4. Apply gates: 2-hour pause after a losing paper close, max 10 paper
   calls/day, max $105 paper loss/day, and `STOPPED_NO_EDGE` after 200
   resolved calls if the model does not beat the market on Brier *and* show a
   positive average realized edge.
5. Settle from Polymarket resolution, falling back to BTC candles.
6. Print an honest scoreboard: wins, losses, skips, fee drag, paper P&L,
   and Brier vs the market.
7. When `XAVA_API_KEY` is set, Xava (`openai/gpt-5-nano`) writes the call
   rationale, the daily summary, and a findings brief that must state the
   sample size, compare model vs market Brier, and must not claim an edge
   early. It also reports the frozen 5-minute longshot no-edge result.

At a 50¢ price, a $35 paper ticket is charged **$0.875** in fees under the
documented formula.

Frozen paper snapshot used by the official demo (as of 6:05 PM MST on
24 November 2026): **21 resolved calls, 12 wins / 9 losses, paper P&L
+$174.12 after $10.55 in logged fees.** Model Brier 0.302 vs market Brier
0.182 (the market is better calibrated). A separate 5-minute longshot test
over 500 markets found no edge (34.6% hit rate vs a 35.0¢ break-even).

**Correction (29 November 2026).** Those frozen-demo figures are the official demo's frozen snapshot from 24 November 2026 (21 resolved, 12 wins and 9 losses, paper P&L +$174.12 after $10.55 in logged fees; model Brier 0.302 vs market 0.182). A 28 November review found those results were inflated by a stale entry-price bug: Gamma `bestAsk` (Up) and `1 - bestBid` (Down) were stale on fresh 15-minute markets, making CALL_UP entries about 15¢ too cheap on average. The official Xava-written text has **not** been regenerated. Restated final result over 32 resolved calls, with the desk marked `STOPPED_NO_EDGE` on 29 November 2026: **18 wins and 14 losses**; paper P&L **+$110.36** (displayed-price / Gamma outcomePrices basis) to **+$185.76** (last-trade / CLOB basis); fees about **$33**. Model Brier **0.319** vs market **0.194**, about 2.1 standard errors worse. A quote-divergence guard exists on branch `fix/btc-updown-entry-price` and has not been promoted.

## How to run the official entry

The only required secret is `XAVA_API_KEY`. From the repository root (no `PYTHONPATH` required):

```bash
export XAVA_API_KEY=xk_live_your_key   # never commit this
python3 -m btcdesk estimate-cost
python3 -m btcdesk demo
```

`estimate-cost` is a dry-run and does not call Xava. `demo` writes:

- `demo/scoreboard.md` and `demo/daily_summary.md` — the frozen 21-call paper board (see the correction note in `scoreboard.md` for the restated final result)
- `demo/findings.md` — the 15-minute board plus the 5-minute longshot brief
- `demo/live_decision.json` — one offline decide-path paper call
- `demo/cost_log.json` — per-call tokens and USD, under the $1 cap
- `demo/fixture_scoreboard.md` — the small fixture ledger, not the published board

Optional overrides (all have defaults):

```bash
export XAVA_MODEL=openai/gpt-5-nano
export XAVA_SPEND_CAP_USD=1.0          # default; hard-capped at $10 in code
export XAVA_BASE_URL=https://xavainf.com/v1
```

To snapshot a live window (still paper, still public data only):

```bash
python3 -m btcdesk run --data-dir data/btc_paper_desk
python3 -m btcdesk settle --data-dir data/btc_paper_desk
python3 -m btcdesk scoreboard --data-dir data/btc_paper_desk
```

## Offline fallback (not the entry)

```bash
python3 -m btcdesk demo --offline
python3 -m pytest btc_paper_desk/tests
```

The committed files under `demo/` are from the official Xava run
(8:57 PM MST on 24 November 2026). They are labeled
`MODE: Xava Builders Challenge entry`. Re-run with `--offline` to get the
template fallback, which is labeled as not the entry.

If the key is unset, the cap would be exceeded, or a request fails, that
call uses the built-in template and continues at $0.

## Cost estimate

Default model `openai/gpt-5-nano` at **$0.05 / 1M input** and
**$0.40 / 1M output** (list, 23 November 2026, `https://xavainf.com/v1/models`).

The official demo's actual spend is in [`demo/cost_log.json`](demo/cost_log.json):
**$0.00371960** for 3 calls (1,424 input + 9,121 output tokens, including
reasoning). A pre-run dry-run lives at
[`demo/cost_estimate.json`](demo/cost_estimate.json) and understates reasoning
tokens. Both are well under the default $1 cap. There is still **no free
inference** — a paid Xava key and credits are required before any of this is
actually billed.

## Paper-only disclaimer

This is a study tool. A short paper scoreboard is not evidence of an edge.
The edge test needs 200 resolved paper calls, and even a passing test would
still be paper only. Do not connect this to a funded account.
