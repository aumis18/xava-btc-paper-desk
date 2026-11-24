"""Deterministic regex parsing of messy race-card text (and PDFs when tools exist)."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from horsepicks.rules import RaceConditions, furlongs_from_text


RACE_HEADER_RE = re.compile(
    r"^(?:Race\s+)?(\d+[A-Z]?)\s+(.+?)\s*(?:\(([^)]*)\))?\s*(?:\(\$[\d.]+K?\))?\s*$",
    re.I,
)
HORSE_RE = re.compile(
    r"^(\d+)\.\s+(.+?)\s*(?:\((\d+)\))?\s+(\d+(?:\.\d+)?)\s+To\s+(\d+(?:\.\d+)?)\s*$",
    re.I,
)
AGE_SEX_RE = re.compile(
    r"(\d+)\s*yo\s+\w+\s+(Colt|Gelding|Horse|Ridgling|Filly|Mare|Rig)\b",
    re.I,
)
LAST_RACE_DATE_RE = re.compile(r"\b(\d{1,2}[A-Z][a-z]{2}\d{2})\b")
ML_RE = re.compile(r"(\d+(?:\.\d+)?)\s+To\s+(\d+(?:\.\d+)?)", re.I)


@dataclass
class Horse:
    program: int
    name: str
    weight: Optional[int]
    morning_line: Optional[str]
    morning_line_decimal: Optional[float]
    age: Optional[int]
    sex: Optional[str]
    days_since: Optional[int]
    comment: str = ""
    raw: str = ""
    last_was_favorite: Optional[bool] = None


@dataclass
class Race:
    race_no: str
    title: str
    track: str
    card_date: Optional[str]
    conditions: RaceConditions
    horses: list[Horse] = field(default_factory=list)
    source_note: str = ""
    raw_header: str = ""


@dataclass
class Card:
    track: str
    card_date: Optional[str]
    region_hint: str
    races: list[Race]
    source_name: str
    warning: Optional[str] = None


def read_card_text(path: Path) -> str:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _pdf_to_text(path)
    return path.read_text(encoding="utf-8", errors="replace")


def _pdf_to_text(path: Path) -> str:
    pdftotext = shutil.which("pdftotext")
    if pdftotext:
        proc = subprocess.run(
            [pdftotext, "-layout", str(path), "-"],
            check=False,
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "Cannot read PDF: install poppler-utils (pdftotext) or the optional 'pypdf' package."
        ) from exc
    reader = PdfReader(str(path))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


_DATE_LINE_RE = re.compile(r"^\s*\d{1,2}[A-Za-z]{3,}\d{2}\b")
_LAYOUT_TITLE_RE = re.compile(r"\(\$[\d.]+K?\)")
_LAYOUT_HORSE_RE = re.compile(
    r"^\s*(.+?)\s*\((\d{2,3})\)\s+(\d+(?:\.\d+)?)\s+To\s+(\d+(?:\.\d+)?)\s*$",
    re.I,
)
_LAYOUT_PROG_RE = re.compile(r"^\s*(\d+)\.\s*$")
_CLOCK_RE = re.compile(r"\s+\d{1,2}:\d{2}\s*(am|pm)\s*[A-Z]{0,3}\s*$", re.I)


def normalize_layout(text: str) -> str:
    """Rebuild race headers and horse lines from multi-column Sky Racing World PDFs."""
    lines = text.splitlines()
    if not any(_LAYOUT_PROG_RE.match(ln) for ln in lines[:80]):
        return text
    out: list[str] = []
    skip: set[int] = set()
    for i, ln in enumerate(lines):
        if i in skip:
            continue
        if _is_layout_title(ln):
            title = _CLOCK_RE.sub("", re.sub(r"\s{2,}", " ", ln)).strip()
            race_no = None
            dist = None
            for k in range(i, min(i + 5, len(lines))):
                nearby = lines[k]
                m = re.match(r"^\s*(\d{1,2}[A-Z]?)\s{2,}(.+)$", nearby)
                if m and furlongs_from_text(m.group(2)):
                    race_no = m.group(1)
                    dist = m.group(2).strip()
                    if k != i:
                        skip.add(k)
                    break
                if (
                    k != i
                    and furlongs_from_text(nearby)
                    and not _DATE_LINE_RE.search(nearby)
                    and not _LAYOUT_HORSE_RE.match(nearby)
                ):
                    dist = re.sub(r"\s{2,}", " ", nearby).strip()
                    skip.add(k)
                    break
            if race_no:
                out.append(f"{race_no} {title}")
            else:
                out.append(f"X {title}" if not re.match(r"^\s*(?:Race\s+)?\d+", title, re.I) else title)
            if dist:
                out.append(dist)
            continue
        hm = _LAYOUT_HORSE_RE.match(ln)
        if hm and i + 1 < len(lines) and _LAYOUT_PROG_RE.match(lines[i + 1]):
            prog = _LAYOUT_PROG_RE.match(lines[i + 1]).group(1)
            name = re.sub(r"\s{2,}", " ", hm.group(1)).strip()
            out.append(f"{prog}. {name} ({hm.group(2)}) {hm.group(3)} To {hm.group(4)}")
            skip.add(i + 1)
            continue
        if _LAYOUT_PROG_RE.match(ln) and i + 1 < len(lines) and _LAYOUT_HORSE_RE.match(lines[i + 1]):
            prog = _LAYOUT_PROG_RE.match(ln).group(1)
            hm2 = _LAYOUT_HORSE_RE.match(lines[i + 1])
            name = re.sub(r"\s{2,}", " ", hm2.group(1)).strip()
            out.append(f"{prog}. {name} ({hm2.group(2)}) {hm2.group(3)} To {hm2.group(4)}")
            skip.add(i + 1)
            continue
        out.append(ln)
    return "\n".join(out)


def _is_layout_title(line: str) -> bool:
    if not _LAYOUT_TITLE_RE.search(line):
        return False
    if _DATE_LINE_RE.search(line) or "Date Course" in line:
        return False
    if re.search(
        r"\b\d{1,2}(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\d{2}\b",
        line,
    ):
        return False
    body = _CLOCK_RE.sub("", line).strip()
    return len(body) >= 8


def parse_card(text: str, *, source_name: str = "card") -> Card:
    text = normalize_layout(text)
    track, card_date, region = _card_meta(text)
    races = _split_races(text, track=track, card_date=card_date)
    warning = None
    if region in {"Australia", "Japan", "international"} or _looks_non_nyra(track, text):
        warning = (
            "This looks like a non-NYRA (often Australian or Japanese Sky Racing World) card. "
            "Most rulebook sections need NYRA dirt/turf conditions plus FCP, speed, and pace "
            "figures that these cards do not carry, so most races will be no-play."
        )
        region = region or "international"
    return Card(
        track=track,
        card_date=card_date,
        region_hint=region or "unknown",
        races=races,
        source_name=source_name,
        warning=warning,
    )


def _card_meta(text: str) -> tuple[str, Optional[str], str]:
    track = "unknown"
    card_date = None
    region = ""
    # e.g. Race Number Australia (Devonport Synthetic) Saturday, June 11, 2022
    m = re.search(
        r"Race Number\s+(Australia|Japan|USA|United States|France|Hong Kong)?\s*\(([^)]+)\)\s*([A-Za-z]+day, [^.\n]+)?",
        text,
        re.I,
    )
    if m:
        region = (m.group(1) or "").strip()
        track = m.group(2).strip()
        if m.group(3):
            card_date = _normalize_date(m.group(3))
    else:
        m2 = re.search(r"\b(Aqueduct|Belmont|Saratoga|NYRA)\b", text, re.I)
        if m2:
            track = m2.group(1)
            region = "USA"
        m3 = re.search(r"\b([A-Za-z]+day,\s+[A-Za-z]+\s+\d{1,2},\s+\d{4})\b", text)
        if m3:
            card_date = _normalize_date(m3.group(1))
    return track, card_date, region


def _normalize_date(s: str) -> Optional[str]:
    s = s.strip()
    for fmt in ("%A, %B %d, %Y", "%B %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return s


def _looks_non_nyra(track: str, text: str) -> bool:
    blob = f"{track}\n{text[:2000]}".lower()
    hints = (
        "devonport", "sapphire coast", "sunshine coast", "hawkesbury", "synthetic",
        "sky racing", "urawa", "kawasaki", "nagoya", "morioka", "funabashi",
        "australia", "tasmanian",
    )
    return any(h in blob for h in hints)


def _split_races(text: str, *, track: str, card_date: Optional[str]) -> list[Race]:
    lines = text.splitlines()
    starts: list[int] = []
    for i, line in enumerate(lines):
        if _is_race_header(line):
            starts.append(i)
    races: list[Race] = []
    for idx, start in enumerate(starts):
        end = starts[idx + 1] if idx + 1 < len(starts) else len(lines)
        # Skip "Race 1A continued" style headers already excluded by _is_race_header
        block = "\n".join(lines[start:end])
        races.append(_parse_race_block(lines[start:end], track=track, card_date=card_date, raw=block))
    return races


def _is_race_header(line: str) -> bool:
    s = line.strip()
    if re.match(r"^Race\s+\S+\s+continued\b", s, re.I):
        return False
    # "1A THAI IMPERIAL PLATE (C1) ($16K)" or "Race 3 — 6F Dirt Maiden 3yo+"
    if re.match(r"^(?:Race\s+)?\d+[A-Z]?\s+.+\(\$[\d.]+K?\)\s*$", s, re.I):
        return True
    if re.match(r"^Race\s+\d+\s+[—-]\s+", s, re.I):
        return True
    return False


def _parse_race_block(lines: list[str], *, track: str, card_date: Optional[str], raw: str) -> Race:
    header = lines[0].strip()
    hm = re.match(r"^(?:Race\s+)?(\d+[A-Z]?)\s+[—-]?\s*(.+)$", header, re.I)
    race_no = hm.group(1) if hm else "?"
    title = hm.group(2).strip() if hm else header
    # Distance often sits on a nearby line: "1 1/8 m Apprentices Can Claim" or in the heading.
    dist = furlongs_from_text(header)
    dist_line = ""
    for line in lines[1:12]:
        if furlongs_from_text(line) is not None and not HORSE_RE.match(line.strip()):
            dist = dist or furlongs_from_text(line)
            dist_line = line
            break
    surface = _infer_surface(track, header + "\n" + dist_line + "\n" + "\n".join(lines[:20]))
    horses = _parse_horses(lines, card_date=card_date)
    preamble = "\n".join(lines[:12])
    sex, age = _field_sex_age(horses, preamble)
    maiden = bool(re.search(r"\b(mdn|maiden|maidens)\b", preamble, re.I))
    ny_bred = bool(re.search(r"\b(NY[\s-]?bred|New York[- ]bred)\b", preamble, re.I))
    conditions = RaceConditions(
        distance_furlongs=dist,
        surface=surface,
        sex=sex,
        age=age,
        ny_bred=ny_bred,
        maiden=maiden,
        raw=(header + " " + dist_line).strip(),
    )
    return Race(
        race_no=str(race_no),
        title=title,
        track=track,
        card_date=card_date,
        conditions=conditions,
        horses=horses,
        raw_header=header,
    )


def _infer_surface(track: str, text: str) -> str:
    blob = f"{track}\n{text}".lower()
    if "inner turf" in blob:
        return "inner_turf"
    if re.search(r"\bturf\b", blob):
        return "turf"
    if "synthetic" in blob or "all weather" in blob or "polytrack" in blob or "tapeta" in blob:
        return "synthetic"
    if re.search(r"\bdirt\b", blob):
        return "dirt"
    # NYRA default is dirt when unspecified; unknown otherwise.
    if re.search(r"\b(aqueduct|belmont|saratoga|nyra)\b", blob):
        return "dirt"
    return "unknown"


def _parse_horses(lines: list[str], *, card_date: Optional[str]) -> list[Horse]:
    horses: list[Horse] = []
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        m = HORSE_RE.match(s)
        if not m:
            i += 1
            continue
        # Gather a short block until the next horse or race-continued marker.
        j = i + 1
        while j < len(lines):
            nxt = lines[j].strip()
            if HORSE_RE.match(nxt) or _is_race_header(nxt) or re.match(r"^Race\s+\S+\s+continued\b", nxt, re.I):
                break
            j += 1
        block = "\n".join(lines[i:j])
        horses.append(_horse_from_block(m, block, card_date=card_date))
        i = j
    return horses


def _horse_from_block(m: re.Match, block: str, *, card_date: Optional[str]) -> Horse:
    prog = int(m.group(1))
    name = m.group(2).strip()
    weight = int(m.group(3)) if m.group(3) else None
    a, b = float(m.group(4)), float(m.group(5))
    ml = f"{m.group(4)}-{m.group(5)}"
    decimal = (a / b) + 1.0 if b else None  # "27 To 1" -> 28.0 decimal including stake
    age = sex = None
    sm = AGE_SEX_RE.search(block)
    if sm:
        age = int(sm.group(1))
        sex = sm.group(2).title()
    days = _days_since(block, card_date)
    comment_m = re.search(r"Comment:\s*(.*)", block, re.S)
    comment = re.sub(r"\s+", " ", comment_m.group(1)).strip() if comment_m else ""
    fav = None
    if re.search(r"\bfavorite\b", comment, re.I) or re.search(r"\bfav(?:ou?rite)?\b", block, re.I):
        fav = True
    return Horse(
        program=prog,
        name=name,
        weight=weight,
        morning_line=ml,
        morning_line_decimal=decimal,
        age=age,
        sex=sex,
        days_since=days,
        comment=comment,
        raw=block[:2000],
        last_was_favorite=fav,
    )


def _days_since(block: str, card_date: Optional[str]) -> Optional[int]:
    # First past-performance date like 17May22, skipping barrier trials if a real race exists.
    dates = LAST_RACE_DATE_RE.findall(block)
    if not dates or not card_date:
        return None
    try:
        meet = datetime.strptime(card_date, "%Y-%m-%d").date()
    except ValueError:
        return None
    parsed: list[date] = []
    for token in dates:
        try:
            parsed.append(datetime.strptime(token, "%d%b%y").date())
        except ValueError:
            continue
    if not parsed:
        return None
    # Most recent date on or before the card.
    prior = [d for d in parsed if d <= meet]
    if not prior:
        return None
    last = max(prior)
    return (meet - last).days


def _field_sex_age(horses: list[Horse], heading: str) -> tuple[str, str]:
    if re.search(r"fillies\s*&\s*mares|filly\s*&\s*mare|f&m", heading, re.I):
        sex = "fillies_mares"
    elif re.search(r"\bfillies\b|\bfilly\b", heading, re.I):
        sex = "fillies"
    else:
        sexes = {h.sex.lower() for h in horses if h.sex}
        female = sexes <= {"filly", "mare"} and bool(sexes)
        sex = "fillies_mares" if female else "any"
        if sexes and sexes <= {"filly"}:
            sex = "fillies"
    if re.search(r"\b3yo only\b|\b3-year-olds?\b(?!\s*\+)", heading, re.I) and not re.search(r"3yo\+", heading, re.I):
        age = "3yo"
    elif re.search(r"\b4yo\+\b|\b4-year-olds and up\b", heading, re.I):
        age = "4yo+"
    else:
        ages = [h.age for h in horses if h.age]
        if ages and all(a == 3 for a in ages):
            age = "3yo"
        elif ages and all(a >= 4 for a in ages):
            age = "4yo+"
        elif ages:
            age = "3yo+"
        else:
            age = "unknown"
    return sex, age
