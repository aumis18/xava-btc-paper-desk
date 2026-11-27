from __future__ import annotations

from pathlib import Path

from horsepicks.extract import parse_and_lock
from horsepicks.ledger import COLUMNS, write_picks
from horsepicks.parse import parse_card
from horsepicks.pick import lock_card
from horsepicks.rules import furlongs_from_text, load_rulebook, match_section
from horsepicks.rules import RaceConditions
from shared.xava_llm import XavaLLM

ROOT = Path(__file__).resolve().parents[1]
NYRA = ROOT / "demo" / "sample_nyra_card.txt"
AUS = ROOT / "demo" / "sample_australian_style_card.txt"
RULEBOOK = ROOT / "horsepicks" / "rulebook.md"


def test_fcp_defined_in_rulebook():
    text = RULEBOOK.read_text(encoding="utf-8")
    assert "Future Class Performance Percentage" in text
    assert "Future Win Class Probability" in text
    assert "White jockeys" not in text
    assert "/workspace/" not in text


def test_distance_parsing():
    assert furlongs_from_text("6 f") == 6.0
    assert furlongs_from_text("1 1/8 m") == 9.0
    assert furlongs_from_text("5½F") == 5.5
    assert furlongs_from_text("1 1/16M") == 8.5


def test_section_match_and_no_match():
    sections = load_rulebook()
    hit = match_section(
        RaceConditions(6.0, "dirt", "any", "3yo+", True, False),
        sections,
    )
    assert hit is not None
    assert "NY-bred" in hit.title
    assert match_section(RaceConditions(9.0, "dirt", "any", "3yo+", False, False), sections) is None
    assert match_section(RaceConditions(6.0, "synthetic", "any", "3yo+", False, True), sections) is None


def test_nyra_fixture_locks_a_maiden_pick_and_noplays_the_rest():
    card = parse_card(NYRA.read_text(encoding="utf-8"), source_name=NYRA.name)
    assert card.track.lower() == "aqueduct"
    assert len(card.races) == 3
    picks = lock_card(card)
    by_race = {p.race: p for p in picks}
    assert by_race["1"].pick.startswith("1. River Glass")
    assert "fastest of the day" in by_race["1"].rules_fired.lower()
    assert by_race["1"].paper_bet == "$2 win"
    assert by_race["1"].est_win_prob == "0.30"
    assert by_race["2"].pick == "no-play"
    assert "figures" in by_race["2"].notes.lower() or "unevaluable" in by_race["2"].notes.lower() or "FCP" in by_race["2"].notes
    assert by_race["3"].pick == "no-play"
    assert "no matching" in by_race["3"].notes.lower()


def test_australian_style_card_is_mostly_no_play():
    card = parse_card(AUS.read_text(encoding="utf-8"), source_name=AUS.name)
    assert card.warning
    assert "NYRA" in card.warning or "FCP" in card.warning
    picks = lock_card(card)
    assert picks
    assert all(p.pick == "no-play" for p in picks)
    assert any("synthetic" in p.notes.lower() or "no matching" in p.notes.lower() for p in picks)


def test_csv_columns(tmp_path: Path):
    card = parse_card(NYRA.read_text(encoding="utf-8"), source_name="nyra")
    path = write_picks(tmp_path / "picks.csv", lock_card(card))
    header = path.read_text(encoding="utf-8").splitlines()[0].split(",")
    assert header == COLUMNS


def test_free_mode_parse_and_lock(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("XAVA_API_KEY", raising=False)
    llm = XavaLLM(api_key="", spend_path=tmp_path / "spend.json")
    card, picks = parse_and_lock(NYRA.read_text(encoding="utf-8"), source_name="nyra", llm=llm)
    assert card.races
    assert any(p.pick != "no-play" for p in picks)
    assert all("reason_source=template" in p.notes for p in picks)


LAYOUT_CARD = """
  Race Number                                                       Australia (Example Town)                                     Sunday, August 9, 2026
                                                                    EXAMPLE MAIDEN HANDICAP ($21K)            10:25pm CT
          1                                                         6 1/2 f Apprentices Can Claim
                 Sample Spin (131)                                                            2 To 5
     1.
                 Sample Steel (128)                                                       99 To 1
     2.
Comment: First starter.
"""


def test_multicolumn_layout_normalizes_races_and_horses():
    card = parse_card(LAYOUT_CARD, source_name="layout")
    assert card.track == "Example Town"
    assert card.card_date == "2026-08-09"
    assert len(card.races) == 1
    race = card.races[0]
    assert race.race_no == "1"
    assert race.conditions.distance_furlongs == 6.5
    assert race.conditions.maiden is True
    names = [h.name for h in race.horses]
    assert names[0] == "Sample Spin"
    assert race.horses[0].program == 1
    assert race.horses[0].morning_line == "2-5"
    assert "Sample Steel" in names
