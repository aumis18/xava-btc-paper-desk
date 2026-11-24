# BTC honest paper desk

A cut-down, standalone paper desk for 15-minute Bitcoin Up/Down markets.
It reads public Polymarket Gamma prices and public BTC spot/candles only.
It never sends an order, never holds a wallet, and never signs anything.

Decisions are `CALL_UP`, `CALL_DOWN`, `SKIP`, or `BLOCK`. `BUY` is not in
the vocabulary.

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
   and Brier vs the market. The optional language model writes a
   plain-English rationale and a daily summary that must state the sample
   size and must not claim an edge early.

At a 50¢ price, a $35 paper ticket is charged **$0.875** in fees under the
documented formula.

## How to run free mode

From the repository root (no API key, no network required for `demo`):

```bash
PYTHONPATH=".:btc_paper_desk:horse_picks" python -m btcdesk demo
PYTHONPATH=".:btc_paper_desk:horse_picks" python -m btcdesk estimate-cost
PYTHONPATH=".:btc_paper_desk:horse_picks" python -m pytest btc_paper_desk/tests
```

Demo output is written under `btc_paper_desk/demo/` (`scoreboard.md`,
`daily_summary.md`, `live_decision.json`, and a fixture ledger). The
committed demo uses templates only.

To snapshot a live window (still paper, still public data only):

```bash
PYTHONPATH=".:btc_paper_desk:horse_picks" python -m btcdesk run --data-dir data/btc_paper_desk
PYTHONPATH=".:btc_paper_desk:horse_picks" python -m btcdesk settle --data-dir data/btc_paper_desk
PYTHONPATH=".:btc_paper_desk:horse_picks" python -m btcdesk scoreboard --data-dir data/btc_paper_desk
```

## How to enable Xava

```bash
export XAVA_API_KEY=xk_live_your_key
export XAVA_MODEL=openai/gpt-5-nano          # default
export XAVA_SPEND_CAP_USD=1.0                # default; hard-capped at $10 in code
export XAVA_BASE_URL=https://xavainf.com/v1  # default
python -m btcdesk run --data-dir data/btc_paper_desk
```

If the key is unset, the cap would be exceeded, or the request fails, the
desk uses the built-in template and continues at $0 for that call.

## Cost estimate

Default model `openai/gpt-5-nano` at **$0.05 / 1M input** and
**$0.40 / 1M output** (list, 23 November 2026, `https://xavainf.com/v1/models`).

Scenario: 10 call rationales (~350 input / 160 output tokens each) plus one
daily summary (~400 / 220) per day ≈ **$0.0009 / day**. The default $1 cap
would cover thousands of days at that rate. There is still **no free
inference** — a paid Xava key and credits are required before any of this
is actually billed.

## Paper-only disclaimer

This is a study tool. A short fixture scoreboard is not evidence of an edge.
The edge test needs 200 resolved paper calls, and even a passing test would
still be paper only. Do not connect this to a funded account.
