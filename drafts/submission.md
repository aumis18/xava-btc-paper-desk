# Xava Builders Challenge — submission draft

Not submitted. Fill the challenge form from this draft after the $5 credit is
on the account, the official demo has been run with `XAVA_API_KEY`, and the
demo video is recorded. Any X post stays in `drafts/x_posts.md` until approved.

## Title

Honest BTC Paper Desk

## Description (≤250 words)

This is a paper-only desk for Polymarket's 15-minute Bitcoin Up/Down markets. It reads public prices and BTC candles, estimates P(Up) with a bootstrap of recent returns, and logs CALL_UP, CALL_DOWN, or SKIP after the documented taker fee and a 4¢ edge gate. It never places a bet, holds a wallet, or signs a transaction. Size is a flat $35 and does not grow with confidence.

Xava (openai/gpt-5-nano) writes each shown call's rationale, the daily scoreboard summary, and a findings brief. The model must state the sample size, compare model vs market Brier scores, and must not claim an edge before a 200-call test.

On the frozen paper scoreboard (6:05 PM MST, 24 November 2026): 21 resolved calls, 12 wins and 9 losses, paper P&L +$174.12 after $10.55 in logged fees. The market is better calibrated than the model (Brier 0.182 vs 0.302). A separate 5-minute "longshot" test — buying the cheaper side at 20–35¢ across 500 markets — found no edge: a 34.6% hit rate versus 32.8¢ implied and a 35.0¢ break-even, paper −$19.11 after fees.

The official demo uses three Xava calls under a $1 spend cap (challenge maximum $10). A template path exists only as an offline fallback and is not the entry.

_(Word count: 205.)_

## Models used

- `openai/gpt-5-nano` via the OpenAI-compatible API at `https://xavainf.com/v1`
- List price as of 23 November 2026: **$0.05 / 1M input tokens**, **$0.40 / 1M output tokens** (source: `https://xavainf.com/v1/models`)
- Temperature 0; `max_tokens` capped per call (160 / 220 / 280)

The trading decision itself is not made by the model. A bootstrap and fee-aware
gates choose `CALL_UP` / `CALL_DOWN` / `SKIP` / `BLOCK`. Xava's material job is
to write the rationale, the honest scoreboard summary, and the findings brief
(15-minute calibration plus the 5-minute longshot result) without inventing
numbers or claiming an early edge.

## Budget decisions

- Chose `openai/gpt-5-nano`, a cheap capable chat model, instead of a larger one.
- Software spend cap defaults to **$1** and cannot be set above the challenge **$10** maximum.
- A $5 top-up is only the platform minimum; it is more than enough. The official demo's dry-run estimate is **$0.00034420** (1,604 input + 660 output tokens across three calls) at list price. See `btc_paper_desk/demo/cost_estimate.json`.
- The demo spends those three calls on the artifacts judges see. Fixture-ledger rationales stay templated so a demo does not burn twelve extra identical calls.
- Every successful Xava call is appended to a local spend ledger (the API key is never stored). If a call would exceed the cap, or the request fails, that call falls back to a template and the desk continues.
- No fine-tuning, no embeddings, no second model.

## Demo video script (≤2 minutes)

Record after `export XAVA_API_KEY=...` and `python -m btcdesk demo` have been run for real. Do not show the key on screen.

1. **0:00–0:20 — What it is.**  
   "This is a paper-only desk for 15-minute Bitcoin Up/Down markets. Public Polymarket prices and BTC candles only. No wallet, no keys, no live bets. Decisions are CALL_UP, CALL_DOWN, or SKIP, never BUY. Size is a flat $35."

2. **0:20–0:40 — Budget first.**  
   Run `python -m btcdesk estimate-cost` (this does not call Xava). Point at the dry-run: three planned calls, about 1,604 input and 660 output tokens, **$0.00034**, under a $1 cap.

3. **0:40–1:10 — Official demo.**  
   Run `python -m btcdesk demo`. Show the banner `MODE: Xava Builders Challenge entry`. Open the live paper decision and the Xava-written rationale. Say the model explains the call; it does not place it.

4. **1:10–1:40 — Honest scoreboard.**  
   Open `demo/scoreboard.md` and `demo/findings.md`. "21 resolved paper calls, 12 wins and 9 losses, paper P&L +$174.12 after fees. The market's Brier of 0.182 is better than the model's 0.302, so the market is better calibrated. This is not an edge. The test needs 200 resolved calls."

5. **1:40–2:00 — Longshot and spend.**  
   "A separate 5-minute longshot test on 500 markets — buy the cheaper side at 20 to 35 cents — had a 34.6% hit rate against a 35-cent break-even. No edge found." Show `demo/cost_log.json`: actual Xava spend, still far under $1. End on: "Paper only. I would rather report no edge than overclaim."

## Project link

Leave blank until the repo is published (currently local only). If the
challenge requires a public GitHub (or similar) link, publish this repository
without `.env` or any API key, then paste the URL here.

## After credit lands — remaining steps

1. Add the $5 of Xava credit on the billing page (aumisaum18@gmail.com). Do not buy more.
2. Create an API key in the Xava dashboard. Store it only as `XAVA_API_KEY`; never commit it.
3. From the repo root: `export XAVA_API_KEY=...` then `python -m btcdesk estimate-cost` (still no required spend) and `python -m btcdesk demo`.
4. Confirm `demo/scoreboard.md` and `demo/findings.md` say `MODE: Xava Builders Challenge entry` and that `demo/cost_log.json` shows three `source=xava` rows under $1.
5. Record the ≤2-minute demo video from the script above, without the key on screen.
6. Publish a project link if the form requires one (public GitHub is fine; no secrets).
7. Submit title, description, models, project link, and video on the challenge form.
8. Any X post tagging @XavaInference stays a draft in `drafts/x_posts.md` until it is approved.
