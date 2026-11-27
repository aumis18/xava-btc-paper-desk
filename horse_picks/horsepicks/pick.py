"""Lock paper $2 win picks, or no-play, from a parsed card and the rulebook."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from horsepicks.parse import Card, Horse, Race
from horsepicks.rules import RuleSection, load_rulebook, match_section

PAPER_BET = "$2 win"
DEFAULT_WIN_PROB = 0.30  # rough prior from the paper plan; not a calibrated model


@dataclass
class RuleEval:
    rule: str
    status: str  # fires | against | unevaluable
    note: str = ""


@dataclass
class HorseEval:
    horse: Horse
    evals: list[RuleEval] = field(default_factory=list)

    @property
    def n_fires(self) -> int:
        return sum(1 for e in self.evals if e.status == "fires")

    @property
    def n_against(self) -> int:
        return sum(1 for e in self.evals if e.status == "against")

    @property
    def fired_rules(self) -> list[str]:
        return [e.rule for e in self.evals if e.status == "fires"]


@dataclass
class RacePick:
    date: Optional[str]
    track: str
    race: str
    condition: str
    rules_fired: str
    pick: str
    morning_line: str
    est_win_prob: str
    paper_bet: str
    logged_at: str
    finish: str = ""
    final_odds: str = ""
    payout: str = ""
    net: str = ""
    is_favorite: str = ""
    benter_ok: str = ""
    notes: str = ""
    reasons: str = ""
    section_title: str = ""
    horse_detail: list[dict[str, Any]] = field(default_factory=list)

    def to_csv_row(self) -> dict[str, str]:
        return {
            "date": self.date or "",
            "track": self.track,
            "race": self.race,
            "condition": self.condition,
            "rules_fired": self.rules_fired,
            "pick": self.pick,
            "morning_line": self.morning_line,
            "est_win_prob": self.est_win_prob,
            "paper_bet": self.paper_bet,
            "logged_at": self.logged_at,
            "finish": self.finish,
            "final_odds": self.final_odds,
            "payout": self.payout,
            "net": self.net,
            "is_favorite": self.is_favorite,
            "benter_ok": self.benter_ok,
            "notes": self.notes,
        }


def lock_card(card: Card, *, now: Optional[datetime] = None, sections: Optional[list[RuleSection]] = None) -> list[RacePick]:
    sections = sections if sections is not None else load_rulebook()
    stamped = (now or datetime.now(timezone.utc)).replace(microsecond=0).isoformat()
    return [lock_race(race, card=card, logged_at=stamped, sections=sections) for race in card.races]


def lock_race(
    race: Race,
    *,
    card: Card,
    logged_at: str,
    sections: list[RuleSection],
) -> RacePick:
    cond = race.conditions
    section = match_section(cond, sections)
    base_notes = []
    if card.warning:
        base_notes.append(card.warning)
    if section is None:
        reason = "no matching rulebook section for these conditions"
        if cond.surface in {"synthetic", "unknown"}:
            reason = f"no matching section ({cond.surface} surface is not in the NYRA dirt/turf rulebook)"
        elif cond.distance_furlongs is None:
            reason = "distance could not be parsed, so no section was matched"
        return _no_play(race, card, logged_at, notes="; ".join(base_notes + [reason]), reasons=reason)

    evals = [evaluate_horse(h, section) for h in race.horses]
    qualified = [e for e in evals if e.n_fires > 0 and e.n_against == 0]
    detail = [
        {
            "program": e.horse.program,
            "name": e.horse.name,
            "morning_line": e.horse.morning_line,
            "fires": e.fired_rules,
            "against": [x.rule for x in e.evals if x.status == "against"],
            "unevaluable": [x.rule for x in e.evals if x.status == "unevaluable"],
        }
        for e in evals
    ]

    if not qualified:
        uneval = sum(1 for e in evals for x in e.evals if x.status == "unevaluable")
        reason = (
            f"section '{section.title}' matched, but no horse had a positively evaluable rule "
            f"({uneval} rule checks unevaluable — usually missing FCP, speed, or pace figures)"
        )
        return _no_play(
            race,
            card,
            logged_at,
            notes="; ".join(base_notes + [reason]),
            reasons=reason,
            section_title=section.title,
            horse_detail=detail,
            rules_fired="none (section matched, figures missing)",
        )

    # Prefer more firing rules; tie-break by shorter (more favored) morning-line decimal, then program.
    def key(e: HorseEval) -> tuple:
        dec = e.horse.morning_line_decimal or 99.0
        return (-e.n_fires, dec, e.horse.program)

    qualified.sort(key=key)
    chosen = qualified[0]
    favorite = _favorite(race.horses)
    is_fav = favorite is not None and favorite.program == chosen.horse.program
    est = DEFAULT_WIN_PROB
    benter = ""
    if chosen.horse.morning_line_decimal:
        benter = "yes" if est * chosen.horse.morning_line_decimal > 1 else "no"
    fired = "; ".join(chosen.fired_rules)
    notes = base_notes + [
        f"matched section: {section.title}",
        f"{len(qualified)} horse(s) with at least one firing rule",
        "flat paper $2 win; picks are locked and not edited after this timestamp",
    ]
    reasons = _reason_text(chosen, section, is_fav, benter)
    return RacePick(
        date=race.card_date or card.card_date,
        track=race.track or card.track,
        race=str(race.race_no),
        condition=cond.label,
        rules_fired=fired,
        pick=f"{chosen.horse.program}. {chosen.horse.name}",
        morning_line=chosen.horse.morning_line or "",
        est_win_prob=f"{est:.2f}",
        paper_bet=PAPER_BET,
        logged_at=logged_at,
        is_favorite="yes" if is_fav else "no",
        benter_ok=benter,
        notes="; ".join(notes),
        reasons=reasons,
        section_title=section.title,
        horse_detail=detail,
    )


def _no_play(
    race: Race,
    card: Card,
    logged_at: str,
    *,
    notes: str,
    reasons: str,
    section_title: str = "",
    horse_detail: Optional[list[dict[str, Any]]] = None,
    rules_fired: str = "",
) -> RacePick:
    return RacePick(
        date=race.card_date or card.card_date,
        track=race.track or card.track,
        race=str(race.race_no),
        condition=race.conditions.label,
        rules_fired=rules_fired or "none",
        pick="no-play",
        morning_line="",
        est_win_prob="",
        paper_bet="",
        logged_at=logged_at,
        is_favorite="",
        benter_ok="",
        notes=notes,
        reasons=reasons,
        section_title=section_title,
        horse_detail=horse_detail or [],
    )


def _favorite(horses: list[Horse]) -> Optional[Horse]:
    priced = [h for h in horses if h.morning_line_decimal]
    if not priced:
        return None
    return min(priced, key=lambda h: h.morning_line_decimal or 99)


def _reason_text(chosen: HorseEval, section: RuleSection, is_fav: bool, benter: str) -> str:
    bits = [
        f"Rule section: {section.title}.",
        f"Paper pick: {chosen.horse.program}. {chosen.horse.name} at morning line {chosen.horse.morning_line or 'n/a'}.",
        "Rules that fired: " + "; ".join(chosen.fired_rules) + ".",
        f"Rough win chance used for the value check: {DEFAULT_WIN_PROB:.0%}.",
    ]
    if benter == "yes":
        bits.append("Value check (estimated win chance × decimal odds) is above 1.")
    elif benter == "no":
        bits.append("Value check is not above 1, so this would not qualify as a value bet.")
    if is_fav:
        bits.append("This pick agrees with the morning-line favorite, which is flagged and is not treated as an edge.")
    bits.append("Paper $2 win only. Not a live bet.")
    return " ".join(bits)


def evaluate_horse(horse: Horse, section: RuleSection) -> HorseEval:
    ev = HorseEval(horse=horse, evals=[])
    for rule in section.rules:
        ev.evals.append(_evaluate_rule(horse, rule, section))
    return ev


def _evaluate_rule(horse: Horse, rule: str, section: RuleSection) -> RuleEval:
    low = rule.lower()
    comment = (horse.comment or "").lower()
    # Layoff / recency — evaluable from race dates.
    if "15–30" in rule or "15-30" in low or "raced within" in low or "more recent race" in low:
        if horse.days_since is None:
            return RuleEval(rule, "unevaluable", "no last-race date")
        if 15 <= horse.days_since <= 30:
            return RuleEval(rule, "fires", f"last ran {horse.days_since} days ago")
        return RuleEval(rule, "against", f"last ran {horse.days_since} days ago")
    # Slowing at the wire — only if the comment discusses it.
    if "slowing down at the wire" in low or "slowed down at the wire" in low or "slowed at the wire" in low:
        if re.search(r"slow(?:ed|ing)?(?:\s+\w+){0,4}\s+at the wire", comment):
            return RuleEval(rule, "against", "comment mentions slowing at the wire")
        if comment:
            # Absence of the phrase is not proof they didn't slow — leave unevaluable
            # unless the comment clearly says they finished off or gained at the wire.
            if re.search(r"finished off|drew clear|gained .*wire|closed well", comment):
                return RuleEval(rule, "fires", "comment suggests a solid late run")
        return RuleEval(rule, "unevaluable", "call positions or a clear wire comment are missing")
    # Last race favorite.
    if "last race the horse was the favorite" in low or "favored the last" in low:
        if horse.last_was_favorite:
            return RuleEval(rule, "fires", "card or comment flags a prior favorite")
        return RuleEval(rule, "unevaluable", "prior odds not parsed")
    # Maidens: workouts, trainer, jockey — we can only weakly note presence of a comment.
    if "workouts that are the fastest of the day" in low:
        if re.search(r"fastest of the day|bullet work|worked :", comment):
            return RuleEval(rule, "fires", "workout note in the comment")
        return RuleEval(rule, "unevaluable", "no workout figures on this card")
    # Turf breeding / trainer / jockey quality — not scored as a pick trigger without data.
    if "turf breeding" in low or "turf genetics" in low or "good trainers" in low or "good jockeys" in low or "jockey" in low:
        return RuleEval(rule, "unevaluable", "breeding/trainer/jockey quality not scored automatically")
    # Anything needing FCP, speed points, pace, call positions, earnings.
    if re.search(r"\bfcp\b|speed point|pace|earnings ratio|early speed points|highest pace|highest speed|position or length", low):
        return RuleEval(rule, "unevaluable", "FCP / speed / pace / call-position figures are not on this card")
    # Generic remainder.
    return RuleEval(rule, "unevaluable", "not enough past-performance detail to evaluate")
