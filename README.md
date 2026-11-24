# Xava Builders Challenge entries (paper only)

Two small, standalone entries for the [Xava Inference builders challenge](https://xavainf.com/builders-challenge).
The build window closes **7 AM MST / 14:00 UTC on 7 December 2026**.

This repository is paper research software. It does **not** place bets, hold
keys or wallets, or sign transactions. Inference is optional and off by
default.

| Entry | Folder | What it does |
| --- | --- | --- |
| 1. BTC honest paper desk | [`btc_paper_desk/`](btc_paper_desk/) | Public Polymarket + BTC prices, a bootstrap model, `CALL_UP` / `CALL_DOWN` / `SKIP`, and an honest scoreboard (fees, losses, skips, Brier vs the market). |
| 2. Horse-picks summarizer | [`horse_picks/`](horse_picks/) | Matches a race card to a generic NYRA rulebook, lists which rules fire, and locks paper $2 win picks — or **no-play**. |

## Free mode (default, $0)

Neither entry calls Xava unless the environment variable `XAVA_API_KEY` is set.
Without it, a deterministic template fills in rationales and reasons, and
everything still runs.

```bash
python -m pytest
python -m btcdesk demo
python -m horsepicks demo
python -m btcdesk estimate-cost
python -m horsepicks estimate-cost
```

Run the modules from the repository root with `PYTHONPATH` including `.`,
`btc_paper_desk`, and `horse_picks` (pytest is already configured that way).

## Enabling Xava (optional, paid)

Xava's public catalog (`GET https://xavainf.com/v1/models`) lists **no free
chat models**. Inference uses the OpenAI-compatible API:

- Base URL: `https://xavainf.com/v1`
- Auth: `Authorization: Bearer $XAVA_API_KEY`
- Chat: `POST /v1/chat/completions`

Default model: **`openai/gpt-5-nano`**, list price as of 23 November 2026
**$0.05 / 1M input tokens** and **$0.40 / 1M output tokens**
(source: `https://xavainf.com/v1/models`).

```bash
export XAVA_API_KEY=xk_live_your_key   # never commit this
export XAVA_SPEND_CAP_USD=1.0          # default $1; code will not allow more than $10
python -m btcdesk run --data-dir data/btc_paper_desk
python -m horsepicks run --card path/to/card.txt --out data/horse_picks/picks.csv
```

If the key is missing, the cap would be exceeded, or the request fails, the
code falls back to the template and continues. A local spend ledger records
USD spent; it never stores the key.

Expected spend at list price, if the key *were* set:

- BTC desk: about **$0.0009 / day** (10 call rationales + 1 daily summary).
- Horse picks: about **$0.0010 / day** (one card extract + reasons for 9 races).

Both are far under the default $1 cap. There is still no way to actually call
the API without buying credits (Xava's smallest public top-up is $5). See
each entry README for the estimator output.

## Paper-only disclaimer

These tools log paper decisions for study. They are not betting systems, not
financial advice, and not evidence of an edge until a stated sample-size test
says so. Do not point them at a funded exchange or wagering account.

Draft social posts (not published) live in [`drafts/x_posts.md`](drafts/x_posts.md).
