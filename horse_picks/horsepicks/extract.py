"""Optional Xava step: extract structured fields from messy text and write reasons.

Deterministic regex parsing always runs first. The LLM, when enabled, may fill
gaps in race conditions and rewrite reasons. It cannot place a bet, and its
output is ignored if it is not valid JSON or contradicts a parsed distance that
the regex already found (regex wins on numeric fields).
"""

from __future__ import annotations

import json
import re
from typing import Any, Optional

from horsepicks.parse import Card, Race, parse_card
from horsepicks.pick import RacePick, lock_card
from horsepicks.rules import furlongs_from_text
from shared.xava_llm import LLMResult, XavaLLM, estimate_cost

SYSTEM_EXTRACT = (
    "You extract structured race-card fields. Return ONLY JSON with key 'races', "
    "a list of objects: race_no, title, distance, surface (dirt|turf|inner_turf|synthetic|unknown), "
    "maiden (bool), ny_bred (bool), sex (any|fillies|fillies_mares), age (3yo|3yo+|4yo+|unknown). "
    "Do not invent FCP, speed, or pace figures. If unsure, use null or unknown."
)

SYSTEM_REASON = (
    "You write a short paper-pick reason. Do not overclaim. If figures were missing, say so. "
    "If this is a non-NYRA card, say most NYRA rules cannot be evaluated. "
    "No betting advice. Under 80 words."
)


def extract_card(text: str, *, source_name: str, llm: Optional[XavaLLM] = None) -> tuple[Card, LLMResult | None]:
    card = parse_card(text, source_name=source_name)
    client = llm or XavaLLM()
    if not client.enabled:
        return card, None
    # Send only the first portion plus headers so a large card stays cheap.
    snippet = _compact_card_text(text)
    result = client.complete(
        system=SYSTEM_EXTRACT,
        user=snippet,
        fallback="",
        purpose="horse_card_extract",
        expected_output_tokens=400,
    )
    if result.source != "xava" or not result.text.strip():
        return card, result
    merged = _merge_extracted_json(card, result.text)
    return merged, result


def write_reasons(picks: list[RacePick], card: Card, llm: Optional[XavaLLM] = None) -> list[RacePick]:
    client = llm or XavaLLM()
    for pick in picks:
        fallback = pick.reasons or pick.notes
        result = client.complete(
            system=SYSTEM_REASON,
            user=_reason_prompt(pick, card),
            fallback=fallback,
            purpose="horse_pick_reason",
            expected_output_tokens=160,
        )
        if result.text.strip():
            pick.reasons = result.text.strip()
            pick.notes = _append_source(pick.notes, result.source)
    return picks


def template_reasons(picks: list[RacePick]) -> list[RacePick]:
    for pick in picks:
        if not pick.reasons:
            pick.reasons = pick.notes
        pick.notes = _append_source(pick.notes, "template")
    return picks


def cost_estimate() -> dict[str, Any]:
    extract = estimate_cost(calls_per_run=1, input_tokens_per_call=2500, output_tokens_per_call=400, runs_per_day=1)
    reasons = estimate_cost(calls_per_run=9, input_tokens_per_call=400, output_tokens_per_call=160, runs_per_day=1)
    return {
        "model": extract["model"],
        "input_usd_per_1m": extract["input_usd_per_1m"],
        "output_usd_per_1m": extract["output_usd_per_1m"],
        "price_as_of": extract["price_as_of"],
        "price_source": extract["price_source"],
        "scenario": "1 card extract + reasons for 9 races, once per day",
        "usd_per_run": round(extract["usd_per_run"] + reasons["usd_per_run"], 8),
        "usd_per_day": round(extract["usd_per_day"] + reasons["usd_per_day"], 8),
        "assumptions": {"extract": extract, "reasons": reasons},
        "note": extract["note"],
    }


def _append_source(notes: str, source: str) -> str:
    tag = f"reason_source={source}"
    if tag in (notes or ""):
        return notes
    return (notes + "; " if notes else "") + tag


def _compact_card_text(text: str, limit: int = 6000) -> str:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    kept: list[str] = []
    for ln in lines:
        if re.search(r"Race Number|^Race\s+\d|^\d+[A-Z]?\s+.+\(\$|^\d+\.\s+|yo |^[0-9]+ [0-9/]* ?[fm]\b|dirt|turf|maiden|NY-bred", ln, re.I):
            kept.append(ln.strip())
    blob = "\n".join(kept) or text
    return blob[:limit]


def _merge_extracted_json(card: Card, raw: str) -> Card:
    try:
        start = raw.find("{")
        end = raw.rfind("}")
        data = json.loads(raw[start : end + 1]) if start >= 0 and end > start else None
    except json.JSONDecodeError:
        return card
    if not isinstance(data, dict):
        return card
    by_no = {str(r.get("race_no")): r for r in (data.get("races") or []) if isinstance(r, dict)}
    for race in card.races:
        extra = by_no.get(str(race.race_no))
        if not extra:
            continue
        # Regex distance wins when present.
        if race.conditions.distance_furlongs is None and extra.get("distance"):
            race.conditions.distance_furlongs = furlongs_from_text(str(extra["distance"]))
        if race.conditions.surface in {"unknown", ""} and extra.get("surface") in {"dirt", "turf", "inner_turf", "synthetic", "unknown"}:
            race.conditions.surface = extra["surface"]
        if extra.get("maiden") is True:
            race.conditions.maiden = True
        if extra.get("ny_bred") is True:
            race.conditions.ny_bred = True
        if race.conditions.sex == "any" and extra.get("sex") in {"fillies", "fillies_mares", "any"}:
            race.conditions.sex = extra["sex"]
        if race.conditions.age == "unknown" and extra.get("age") in {"3yo", "3yo+", "4yo+", "unknown"}:
            race.conditions.age = extra["age"]
    return card


def _reason_prompt(pick: RacePick, card: Card) -> str:
    return (
        f"track={pick.track} date={pick.date} race={pick.race} condition={pick.condition} "
        f"section={pick.section_title} pick={pick.pick} morning_line={pick.morning_line} "
        f"est_win_prob={pick.est_win_prob} is_favorite={pick.is_favorite} benter_ok={pick.benter_ok} "
        f"rules_fired={pick.rules_fired} notes={pick.notes} "
        f"region={card.region_hint} warning={card.warning or ''}"
    )


# Re-export for callers that want a one-shot.
def parse_and_lock(text: str, *, source_name: str, llm: Optional[XavaLLM] = None) -> tuple[Card, list[RacePick]]:
    card, _ = extract_card(text, source_name=source_name, llm=llm)
    picks = lock_card(card)
    if llm is not None and llm.enabled:
        picks = write_reasons(picks, card, llm=llm)
    else:
        picks = template_reasons(picks)
    return card, picks
