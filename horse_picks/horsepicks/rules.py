"""Load the generic rulebook and match a race's conditions to a section."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

RULEBOOK_PATH = Path(__file__).resolve().parent / "rulebook.md"

# Display label, furlongs (approximate).
DISTANCE_ALIASES = {
    "5.5f": 5.5,
    "5½f": 5.5,
    "5 1/2f": 5.5,
    "6f": 6.0,
    "7f": 7.0,
    "1m": 8.0,
    "1 m": 8.0,
    "8f": 8.0,
    "1 1/16m": 8.5,
    "1 1/16 m": 8.5,
    "8.5f": 8.5,
    "1 1/8m": 9.0,
    "1 1/8 m": 9.0,
    "9f": 9.0,
    "1 1/4m": 10.0,
    "1¼m": 10.0,
    "10f": 10.0,
    "1 1/2m": 12.0,
    "1½m": 12.0,
    "12f": 12.0,
}

FURLONG_TOLERANCE = 0.15


def furlongs_from_text(text: str) -> Optional[float]:
    if not text:
        return None
    t = text.strip().lower().replace("½", " 1/2").replace("¼", " 1/4").replace("¾", " 3/4")
    t = re.sub(r"\s+", " ", t)
    # 6f, 7 f, 5 1/2 f, 1 1/16 m, 1m, 1800m (metric ignored unless convertible)
    m = re.search(
        r"(?<![\d.])((?:\d+\s+)?\d+/\d+|\d+(?:\.\d+)?)\s*(furlongs?|fur|f|miles?|mi|m)\b",
        t,
    )
    if not m:
        # meters: 1000m ~= 5f, 1600m ~= 8f, 1800m ~= 9f, 2000m ~= 10f, 2400m ~= 12f
        mm = re.search(r"(\d{3,4})\s*m(?:eters?)?\b", t)
        if not mm:
            return None
        meters = int(mm.group(1))
        if meters < 800 or meters > 4000:
            return None
        return round(meters / 201.168, 2)
    num, unit = m.group(1), m.group(2)
    value = _parse_mixed_number(num)
    if value is None:
        return None
    if unit.startswith("m") and unit not in {"m"} and not unit.startswith("mi"):
        # unit "m" is ambiguous; in race cards it usually means miles when written
        # as "1 1/8 m" or "1 m", and meters when it's a bare 3–4 digit number (handled above).
        return value * 8.0
    if unit == "m" or unit.startswith("mi"):
        return value * 8.0
    return value


def _parse_mixed_number(s: str) -> Optional[float]:
    s = s.strip()
    if re.fullmatch(r"\d+\s+\d+/\d+", s):
        whole, frac = s.split()
        a, b = frac.split("/")
        return int(whole) + int(a) / int(b)
    if re.fullmatch(r"\d+/\d+", s):
        a, b = s.split("/")
        return int(a) / int(b)
    try:
        return float(s)
    except ValueError:
        return None


def distance_label(furlongs: Optional[float]) -> Optional[str]:
    if furlongs is None:
        return None
    table = [
        (5.5, "5½F"),
        (6.0, "6F"),
        (7.0, "7F"),
        (8.0, "1M"),
        (8.5, "1 1/16M"),
        (9.0, "1 1/8M"),
        (10.0, "1¼M"),
        (12.0, "1½M"),
    ]
    best = min(table, key=lambda kv: abs(kv[0] - furlongs))
    if abs(best[0] - furlongs) <= 0.26:
        return best[1]
    return f"{furlongs:.1f}F"


@dataclass
class RuleSection:
    title: str
    distances: list[float]
    surface: str  # dirt, turf, inner_turf, any
    sex: str  # any, fillies, fillies_mares
    age: str  # 3yo, 3yo+, 4yo+
    ny_bred: bool
    maiden: bool
    dirt_explicit: bool
    rules: list[str] = field(default_factory=list)

    def needs_figures(self) -> bool:
        blob = " ".join(self.rules).lower()
        keys = ("fcp", "speed point", "pace", "speed and pace", "earnings ratio")
        return any(k in blob for k in keys)


def load_rulebook(path: Optional[Path] = None) -> list[RuleSection]:
    text = (path or RULEBOOK_PATH).read_text(encoding="utf-8")
    sections: list[RuleSection] = []
    current: Optional[RuleSection] = None
    for line in text.splitlines():
        if line.startswith("## "):
            if current is not None:
                sections.append(current)
            current = _parse_heading(line[3:].strip())
            continue
        if current is not None and line.startswith("- "):
            current.rules.append(line[2:].strip())
    if current is not None:
        sections.append(current)
    return sections


def _parse_heading(title: str) -> RuleSection:
    t = title.replace("**", "").strip()
    low = t.lower()
    maiden = "maiden" in low or "maidens" in low
    ny_bred = "ny-bred" in low or "ny bred" in low
    if "inner turf" in low:
        surface = "inner_turf"
    elif "turf" in low:
        surface = "turf"
    else:
        surface = "dirt"
    dirt_explicit = "(dirt)" in low
    if "fillies & mares" in low or "fillies and mares" in low:
        sex = "fillies_mares"
    elif re.search(r"\bfillies\b", low):
        sex = "fillies"
    else:
        sex = "any"
    if re.search(r"3yo only", low):
        age = "3yo"
    elif re.search(r"4yo\+", low):
        age = "4yo+"
    else:
        age = "3yo+"
    distances = _heading_distances(t)
    return RuleSection(
        title=t,
        distances=distances,
        surface=surface,
        sex=sex,
        age=age,
        ny_bred=ny_bred,
        maiden=maiden,
        dirt_explicit=dirt_explicit,
        rules=[],
    )


def _heading_distances(title: str) -> list[float]:
    # "1 1/16M and 1M — ..." should yield both 8.5 and 8.0
    # Headings look like "6F TURF", "1M —", "5½F TURF", "1½M —"
    head = title.split("—")[0].split("-")[0]
    found: list[float] = []
    # normalize fractions
    chunk = head.replace("½", " 1/2").replace("¼", " 1/4")
    for part in re.split(r"\s+and\s+", chunk, flags=re.I):
        f = furlongs_from_text(part.strip())
        # also try with an implied unit if the heading is "6F" already consumed
        if f is None:
            m = re.search(r"(\d+(?:\s+\d+/\d+)?)\s*F\b", part, re.I)
            if m:
                f = _parse_mixed_number(m.group(1))
        if f is not None:
            found.append(f)
    return found or []


@dataclass
class RaceConditions:
    distance_furlongs: Optional[float]
    surface: str  # dirt, turf, inner_turf, synthetic, unknown
    sex: str  # any, fillies, fillies_mares
    age: str  # 3yo, 3yo+, 4yo+, unknown
    ny_bred: bool
    maiden: bool
    raw: str = ""

    @property
    def label(self) -> str:
        dist = distance_label(self.distance_furlongs) or "unknown-distance"
        bits = [dist, self.surface]
        if self.maiden:
            bits.append("maiden")
        if self.sex != "any":
            bits.append(self.sex.replace("_", " "))
        if self.age != "unknown":
            bits.append(self.age)
        if self.ny_bred:
            bits.append("NY-bred")
        return ", ".join(bits)


def match_section(conditions: RaceConditions, sections: list[RuleSection]) -> Optional[RuleSection]:
    """Return the most specific rule section, or None (no-play)."""
    if conditions.distance_furlongs is None:
        return None
    # Synthetic and unknown surfaces are not in the NYRA dirt/turf book.
    if conditions.surface in {"synthetic", "unknown"}:
        return None
    scored: list[tuple[int, RuleSection]] = []
    for sec in sections:
        if not sec.distances:
            continue
        if not any(abs(d - conditions.distance_furlongs) <= FURLONG_TOLERANCE for d in sec.distances):
            # Dual heading already listed both distances.
            continue
        if sec.surface != conditions.surface:
            continue
        if sec.maiden != conditions.maiden:
            continue
        if sec.ny_bred and not conditions.ny_bred:
            continue
        if not _age_compatible(sec.age, conditions.age):
            continue
        if not _sex_compatible(sec.sex, conditions.sex):
            continue
        score = 0
        if sec.ny_bred:
            score += 8
        if sec.maiden:
            score += 6
        if sec.sex == "fillies" and conditions.sex in {"fillies", "fillies_mares"}:
            score += 5
        elif sec.sex == "fillies_mares" and conditions.sex == "fillies_mares":
            score += 4
        elif sec.sex == "any":
            score += 1
        if sec.age == conditions.age:
            score += 3
        elif sec.age == "3yo+" and conditions.age in {"3yo", "4yo+", "3yo+", "unknown"}:
            score += 1
        scored.append((score, sec))
    if not scored:
        return None
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[0][1]


def _age_compatible(section_age: str, race_age: str) -> bool:
    if race_age == "unknown":
        # Allow 3yo+ as a weak match only when we know nothing; still prefer exact later.
        return section_age == "3yo+"
    if section_age == "3yo":
        return race_age == "3yo"
    if section_age == "4yo+":
        return race_age == "4yo+"
    return True  # 3yo+ accepts 3yo, 3yo+, 4yo+


def _sex_compatible(section_sex: str, race_sex: str) -> bool:
    if section_sex == "any":
        return race_sex == "any"
    if section_sex == "fillies":
        return race_sex in {"fillies", "fillies_mares"}
    if section_sex == "fillies_mares":
        return race_sex in {"fillies", "fillies_mares"}
    return False
