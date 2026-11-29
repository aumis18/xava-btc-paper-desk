# Honest BTC Paper Desk (Xava Builders Challenge)

This repository's **single** [Xava Inference builders challenge](https://xavainf.com/builders-challenge)
entry is the paper-only Bitcoin up/down desk in [`btc_paper_desk/`](btc_paper_desk/).
The build window closes **7 AM MST / 14:00 UTC on 7 December 2026**.

Xava inference is the official entry path. A template mode exists only as an
offline fallback and is **not** the entry.

The `horse_picks/` folder is leftover research software and is **not** entered
(one entry per person).

This is paper research software. It does **not** place bets, hold keys or
wallets, or sign transactions.

## Official entry (needs `XAVA_API_KEY` only)

Xava's public catalog lists no free chat models. The entry uses the
OpenAI-compatible API:

- Base URL: `https://xavainf.com/v1`
- Auth: `Authorization: Bearer $XAVA_API_KEY`
- Chat: `POST /v1/chat/completions`
- Model: **`openai/gpt-5-nano`** at **$0.05 / 1M input** and **$0.40 / 1M output**
  tokens (list, 23 November 2026, `https://xavainf.com/v1/models`)

The spend cap defaults to **$1** and cannot be set above **$10** in code.
Every Xava call is written to a local spend ledger (the key is never stored).

From the repository root (no `PYTHONPATH` required):

```bash
export XAVA_API_KEY=xk_live_your_key   # never commit this
python3 -m btcdesk estimate-cost   # dry-run, no API call
python3 -m btcdesk demo
python3 -m pytest
```

`demo` has Xava write a live paper-call rationale, a summary of the then-frozen
21-call scoreboard, and a findings brief that also covers the 5-minute
longshot no-edge result.

**Correction (29 November 2026).** The figures in those committed demo files are the official demo's frozen snapshot from 24 November 2026 (21 resolved, 12 wins and 9 losses, paper P&L +$174.12 after $10.55 in logged fees; model Brier 0.302 vs market 0.182). A 28 November review found those results were inflated by a stale entry-price bug: Gamma `bestAsk` (Up) and `1 - bestBid` (Down) were stale on fresh 15-minute markets, making CALL_UP entries about 15¢ too cheap on average. The official Xava-written text has **not** been regenerated. Restated final result over 32 resolved calls, with the desk marked `STOPPED_NO_EDGE` on 29 November 2026: **18 wins and 14 losses**; paper P&L **+$110.36** (displayed-price / Gamma outcomePrices basis) to **+$185.76** (last-trade / CLOB basis); fees about **$33**. Model Brier **0.319** vs market **0.194**, about 2.1 standard errors worse. A quote-divergence guard exists on branch `fix/btc-updown-entry-price` and has not been promoted.

A committed dry-run of the token/USD estimate lives
at [`btc_paper_desk/demo/cost_estimate.json`](btc_paper_desk/demo/cost_estimate.json).

## Offline fallback (not the entry)

If `XAVA_API_KEY` is unset, or you pass `--offline`, the same artifacts are
filled from deterministic templates and labeled
`MODE: offline template fallback. This is NOT the Xava Builders Challenge entry.`

```bash
python3 -m btcdesk demo --offline
```

If the $1 cap would be exceeded or a request fails, that call also falls back
to the template and the desk continues.

## Paper-only disclaimer

These tools log paper decisions for study. They are not betting systems, not
financial advice, and not evidence of an edge until a 200-call test says so.
Do not point them at a funded exchange or wagering account.

Submission copy and a ≤2-minute demo script:
[`drafts/submission.md`](drafts/submission.md).
Draft social posts (not published): [`drafts/x_posts.md`](drafts/x_posts.md).
