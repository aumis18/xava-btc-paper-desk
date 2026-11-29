# Xava Builders Challenge — submission draft

Not submitted and not posted. The $5 credit is on the account and the official
demo has been run with `XAVA_API_KEY`. The public repo is
https://github.com/aumis18/xava-btc-paper-desk. Remaining: record the demo
video, then submit only after the form text and video are approved. Any X post
stays in `drafts/x_posts.md` until approved.

## Title

Honest BTC Paper Desk

## Description (≤250 words)

This is a paper-only desk for Polymarket's 15-minute Bitcoin Up/Down markets. It reads public prices and BTC candles, estimates P(Up) with a bootstrap of recent returns, and logs CALL_UP, CALL_DOWN, or SKIP after the documented taker fee and a 4¢ edge gate. It never places a bet, holds a wallet, or signs a transaction. Size is a flat $35 and does not grow with confidence.

Xava (openai/gpt-5-nano) writes each shown call's rationale, the daily scoreboard summary, and a findings brief. The model must state the sample size, compare model vs market Brier scores, and must not claim an edge before a 200-call test.

A 28 November 2026 review found an entry-price bug: Gamma bestAsk and 1-bestBid were stale on fresh 15-minute markets, making CALL_UP entries about 15¢ too cheap on average. Restated over 32 resolved calls: 18 wins and 14 losses, paper P&L +$110.36 (displayed-price basis) to +$185.76 (last-trade basis), fees about $33. Model Brier 0.319 vs market 0.194, about 2.1 standard errors worse. On 29 November the desk was marked STOPPED_NO_EDGE. A quote-divergence guard exists on branch fix/btc-updown-entry-price and has not been promoted. A separate 5-minute longshot test on 500 markets also found no edge.

The official demo uses three Xava calls under a $1 spend cap (challenge maximum $10). A template path exists only as an offline fallback and is not the entry.

_(Word count: 225.)_

## Models used

- `openai/gpt-5-nano` via the OpenAI-compatible API at `https://xavainf.com/v1`
- List price as of 23 November 2026: **$0.05 / 1M input tokens**, **$0.40 / 1M output tokens** (source: `https://xavainf.com/v1/models`)
- No `temperature` is sent (`gpt-5-nano` only accepts the default of 1)
- `max_completion_tokens` is 4096 per call so reasoning tokens (~2k–3.5k on these prompts) leave room for visible text

The trading decision itself is not made by the model. A bootstrap and fee-aware
gates choose `CALL_UP` / `CALL_DOWN` / `SKIP` / `BLOCK`. Xava's material job is
to write the rationale, the honest scoreboard summary, and the findings brief
(15-minute calibration plus the 5-minute longshot result) without inventing
numbers or claiming an early edge.

## Budget decisions

- Chose `openai/gpt-5-nano`, a cheap capable chat model, instead of a larger one.
- Software spend cap defaults to **$1** and cannot be set above the challenge **$10** maximum.
- A $5 top-up is only the platform minimum; it is more than enough.
- Official demo, run 8:57 PM MST on 24 November 2026: **three `source=xava` calls**, **1,424 input + 9,121 output tokens**, **$0.00371960** at list price, leaving $0.99628 under the $1 cap. See `btc_paper_desk/demo/cost_log.json`. Output is high because this model bills reasoning tokens as completion tokens.
- A pre-run dry-run (`estimate-cost`) of $0.00034420 understated that reasoning cost; it is kept as a planning estimate only.
- The demo spends those three calls on the artifacts judges see. Fixture-ledger rationales stay templated so a demo does not burn twelve extra identical calls.
- Every successful Xava call is appended to a local spend ledger (the API key is never stored). If a call would exceed the cap, or the request fails, that call falls back to a template, the MODE banner follows the actual sources, and the desk continues.
- No fine-tuning, no embeddings, no second model.

## Demo video script (≤2 minutes)

The official demo has already been run. Record from the committed `demo/`
artifacts, and show the correction note on the scoreboard so the restated
result is visible. Do not show the key on screen.

1. **0:00–0:20 — What it is.**
   "This is a paper-only desk for 15-minute Bitcoin Up/Down markets. Public Polymarket prices and BTC candles only. No wallet, no keys, no live bets. Decisions are CALL_UP, CALL_DOWN, or SKIP, never BUY. Size is a flat $35."

2. **0:20–0:40 — Budget first.**
   Open `btc_paper_desk/demo/cost_log.json`. "Three Xava calls, 1,424 input and 9,121 output tokens, $0.00372 at list price, under a $1 cap. Most of the output tokens are the model's reasoning."

3. **0:40–1:05 — Official demo.**
   Show the banner `MODE: Xava Builders Challenge entry`. Open the live paper decision and the Xava-written rationale. Say the model explains the call; it does not place it.

4. **1:05–1:40 — Honest scoreboard and the stop.**
   Open `demo/scoreboard.md` and `demo/findings.md`, including the correction note. "A November 28 review found a stale entry-price bug: Gamma bestAsk and 1-bestBid were stale on fresh 15-minute markets, so CALL_UP entries averaged about 15 cents too cheap. Restated over 32 resolved calls: 18 wins and 14 losses, paper P&L plus $110.36 on displayed prices to plus $185.76 on last trades, fees about $33. The model's Brier of 0.319 is about 2.1 standard errors worse than the market's 0.194. On November 29 the desk was marked STOPPED_NO_EDGE."

5. **1:40–2:00 — Longshot, spend, close.**
   "A separate 5-minute longshot test on 500 markets — buy the cheaper side at 20 to 35 cents — also found no edge." Point again at the $0.00372 spend, still far under $1. End on: "Paper only. It caught its own pricing bug and stopped itself. I would rather report no edge than overclaim."

## Project link

https://github.com/aumis18/xava-btc-paper-desk

## Remaining steps (nothing is submitted or posted until approved)

Done: $5 credit, API key, official `python3 -m btcdesk demo` from the repo root
with three `source=xava` rows and MODE set from those sources, and the public
GitHub repo.

1. Record the ≤2-minute demo video from the script above, without the key on screen.
2. Sign in at https://xavainf.com/builders-challenge and read the official guidelines. The public page does not list the form fields or how the video must be hosted; those appear after sign-in.
3. Fill the challenge form from this draft (title, description, models, budget if asked, project link, and video) and submit only after approval.
4. Any X post tagging @XavaInference stays a draft in `drafts/x_posts.md` until it is approved.
