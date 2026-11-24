"""Offline $0 demo: synthetic NYRA-style card plus optional real sample cards."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Optional

from horsepicks.extract import parse_and_lock
from horsepicks.ledger import COLUMNS, write_picks
from horsepicks.parse import read_card_text
from shared.xava_llm import XavaLLM

SAMPLE_NYRA_CARD = Path(__file__).resolve().parents[1] / "demo" / "sample_nyra_card.txt"


def run_demo(out_dir: Path, *, extra_cards: Optional[Iterable[Path]] = None, llm: Optional[XavaLLM] = None) -> dict:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    client = llm or XavaLLM(api_key="")  # committed demo stays in free mode
    csv_path = out_dir / "picks.csv"
    if csv_path.exists():
        csv_path.unlink()

    sections = []
    # 1) Synthetic NYRA card (bundled, original text).
    nyra_text = SAMPLE_NYRA_CARD.read_text(encoding="utf-8")
    card, picks = parse_and_lock(nyra_text, source_name=SAMPLE_NYRA_CARD.name, llm=client)
    write_picks(csv_path, picks, append=False)
    sections.append(_section("Synthetic NYRA-style card (bundled fixture)", card, picks))

    # 2) Bundled original Australian-style fixture (not a commercial PP sheet).
    aus = Path(__file__).resolve().parents[1] / "demo" / "sample_australian_style_card.txt"
    if aus.exists():
        card, picks = parse_and_lock(aus.read_text(encoding="utf-8"), source_name=aus.name, llm=client)
        write_picks(csv_path, picks, append=True)
        sections.append(_section("Synthetic Australian-style card (bundled fixture)", card, picks, non_nyra=True))

    # 3) Optional real sample cards (not vendored — often copyrighted third-party PPs).
    for path in extra_cards or []:
        if Path(path).resolve() == aus.resolve():
            continue
        path = Path(path)
        if not path.exists():
            sections.append(f"## {path.name}\n\nFile not found; skipped.\n")
            continue
        text = read_card_text(path)
        card, picks = parse_and_lock(text, source_name=path.name, llm=client)
        write_picks(csv_path, picks, append=True)
        sections.append(_section(f"Sample card {path.name}", card, picks, non_nyra=True))

    summary = "# Horse-picks demo (template, $0)\n\n" + "\n".join(sections)
    summary += (
        "\n## CSV columns\n\n"
        + ", ".join(COLUMNS)
        + "\n\nPaper only. No betting account was used. XAVA_API_KEY was not set.\n"
    )
    summary_path = out_dir / "summary.md"
    summary_path.write_text(summary, encoding="utf-8")
    return {"summary_path": str(summary_path), "csv_path": str(csv_path)}


def _section(title: str, card, picks, *, non_nyra: bool = False) -> str:
    n_play = sum(1 for p in picks if p.pick != "no-play")
    lines = [
        f"## {title}",
        "",
        f"Track: {card.track}. Date: {card.card_date or 'n/a'}. Region hint: {card.region_hint}.",
        f"Races parsed: {len(picks)}. Paper picks: {n_play}. No-plays: {len(picks) - n_play}.",
        "",
    ]
    if card.warning:
        lines += [f"**Honesty note:** {card.warning}", ""]
    elif non_nyra:
        lines += [
            "**Honesty note:** External sample cards from Australian or Japanese meetings "
            "usually cannot support NYRA FCP / speed / pace rules.",
            "",
        ]
    for p in picks:
        lines.append(f"- Race {p.race} ({p.condition}): **{p.pick}** — {p.reasons or p.notes}")
    lines.append("")
    return "\n".join(lines)
