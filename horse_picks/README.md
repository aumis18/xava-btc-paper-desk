# Horse-picks summarizer

> **Not the Xava Builders Challenge entry.** One entry per person was allowed; the BTC paper desk was chosen. This folder remains as leftover research software.


Paper-only helper for locking $2 win picks from a race card and a generic
NYRA handicapping rulebook. It does not log into a betting account, and it
does not place bets.

**FCP** in the rulebook means **Future Class Performance Percentage** (also
called Future Win Class Probability).

## What it does

1. Read a race card as text or PDF (`pdftotext` if available, otherwise
   optional `pypdf`).
2. Parse race conditions: distance, surface, sex, age, maiden, NY-bred.
3. Match those conditions to a section in `horsepicks/rulebook.md`. If no
   section matches, the race is logged as **no-play**.
4. For each horse, list which rules fire, which count against, and which
   are unevaluable (usually missing FCP, speed, or pace figures).
5. If at least one horse has a positively evaluable rule and no hard
   negative, lock a flat paper **$2 win** pick with a timestamp. Picks are
   not edited afterward. The log also flags whether the pick was the
   morning-line favorite and whether a rough 30% win chance times the
   decimal odds is above 1.
6. Append a CSV with the same columns as the project paper log:
   `date,track,race,condition,rules_fired,pick,morning_line,est_win_prob,paper_bet,logged_at,finish,final_odds,payout,net,is_favorite,benter_ok,notes`.

The optional language model may extract structured fields from messy text
and rewrite reasons. Deterministic regex parsing always runs, and numeric
fields it already found are not overwritten.

## How to run free mode

```bash
PYTHONPATH=".:btc_paper_desk:horse_picks" python -m horsepicks demo
PYTHONPATH=".:btc_paper_desk:horse_picks" python -m horsepicks estimate-cost
PYTHONPATH=".:btc_paper_desk:horse_picks" python -m pytest horse_picks/tests
```

`demo` always runs two bundled, original fixtures (a short NYRA-style card
and an Australian-style card) and writes `horse_picks/demo/picks.csv` plus
`horse_picks/demo/summary.md`. To also parse local sample cards you already
have (for example a Sky Racing World PDF), pass `--card`:

```bash
PYTHONPATH=".:btc_paper_desk:horse_picks" python -m horsepicks demo --card /path/to/card.pdf
```

Those commercial cards are **not** copied into this repository.

## How to enable Xava

```bash
export XAVA_API_KEY=xk_live_your_key
export XAVA_MODEL=openai/gpt-5-nano
export XAVA_SPEND_CAP_USD=1.0
python -m horsepicks run --card path/to/card.txt --out data/horse_picks/picks.csv --reasons-out data/horse_picks/reasons.md
```

Without a key, reasons come from the template. The spend cap defaults to $1
and cannot be set above $10.

## Cost estimate

Default model `openai/gpt-5-nano` at **$0.05 / 1M input** and
**$0.40 / 1M output** (list, 23 November 2026). Scenario: one card extract
plus reasons for nine races ≈ **$0.0010 / day**. Credits are still
required to actually call Xava; there is no free tier.

## Honesty about sample cards

The bundled Australian-style fixture, and typical Sky Racing World
Australian or Japanese PDFs, do not carry FCP, Quirin-style speed points, or
NYRA call-position figures. Surfaces are often synthetic or unspecified.
Most rulebook sections therefore do not match, or they match on distance
but cannot be evaluated, and the log correctly records **no-play**. That is
the intended result, not a parser failure.

## Paper-only disclaimer

Picks are study records. A locked pick is not a recommendation to bet, and
agreeing with the favorite is not evidence of an edge. Keep this tool away
from funded wagering accounts.
