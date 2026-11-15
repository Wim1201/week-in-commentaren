#!/usr/bin/env python3
"""
Controleert een aflevering vóór publicatie (los te draaien, ook door Claude in de weekopdracht).

  python scripts/check_episode.py 2026-11-15            # formaat, lengte, stijl
  python scripts/check_episode.py 2026-11-15 --links    # plus: openen alle bronlinks?

Controles
  - kop met title, date, period_start, period_end, summary
  - alleen beurten 'A:' en 'B:' onder '## '-thema's; eerste thema 'Opening', laatste 'Samenvatting'
  - 1.300-1.700 woorden gesproken tekst (ongeveer tien minuten)
  - geen uitroeptekens, geen cijfers in de gesproken tekst (getallen en data in woorden)
  - shownotes bestaan, met per krant een kopje en een sectie 'Ontbrekende en indirecte bronnen'
  - met --links: elke URL in de shownotes geeft HTTP 200 (een betaalmuur telt als 'opent')
Exitcode 0 = alles goed, 1 = fouten (staan in de uitvoer).
"""
from __future__ import annotations

import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_episodes import parse_episode, parse_front_matter  # noqa: E402

MIN_WORDS, MAX_WORDS = 1300, 1700


def check(ep_id: str, links: bool) -> list[str]:
    errors: list[str] = []
    path = ROOT / "episodes" / f"{ep_id}.md"
    notes = ROOT / "shownotes" / f"{ep_id}.md"
    if not path.exists():
        return [f"script ontbreekt: {path}"]
    raw = path.read_text(encoding="utf-8")
    meta, body = parse_front_matter(raw)
    for key in ("title", "date", "period_start", "period_end", "summary"):
        if not meta.get(key):
            errors.append(f"kop mist '{key}'")
    try:
        ep = parse_episode(path)
    except ValueError as exc:
        return errors + [str(exc)]

    for n, line in enumerate(body.splitlines(), 1):
        s = line.strip()
        if s and not s.startswith("## ") and not re.match(r"^[AB]:\s", s):
            errors.append(f"regel {n}: geen sprekerlabel 'A:'/'B:' of '## '-kop: {s[:60]}")
    titles = [c["title"] for c in ep["chapters"]]
    if titles[0].lower() != "opening" or titles[-1].lower() != "samenvatting":
        errors.append("eerste thema moet 'Opening' en laatste 'Samenvatting' heten")
    speakers = {t["speaker"] for c in ep["chapters"] for t in c["turns"]}
    if speakers != {"A", "B"}:
        errors.append("beide presentatoren (A en B) moeten aan het woord komen")

    spoken = " ".join(t["text"] for c in ep["chapters"] for t in c["turns"])
    words = len(spoken.split())
    if not MIN_WORDS <= words <= MAX_WORDS:
        errors.append(f"{words} woorden; verwacht {MIN_WORDS}-{MAX_WORDS} (ongeveer tien minuten)")
    if "!" in spoken:
        errors.append("uitroepteken in de gesproken tekst")
    names_with_digits = re.compile(r"^(D66|JA21|50PLUS|G7|G20|F35|F-35|COP\d\d)", re.I)
    digits = sorted({w for w in re.findall(r"\S*\d\S*", spoken)
                     if not names_with_digits.match(w.split("-")[0].strip(",.;:"))})
    if digits:
        errors.append("cijfers in de gesproken tekst (schrijf voluit): " + ", ".join(digits[:10]))
    if "period_start" in meta and meta["period_start"]:
        # de opening moet de periode noemen
        opening = " ".join(t["text"] for t in ep["chapters"][0]["turns"]).lower()
        if "tot en met" not in opening:
            errors.append("de opening noemt de behandelde periode niet ('... tot en met ...')")

    if not notes.exists():
        errors.append(f"shownotes ontbreken: {notes}")
    else:
        md = notes.read_text(encoding="utf-8")
        for paper in ("NRC", "Volkskrant", "Trouw", "Telegraaf"):
            if paper not in md:
                errors.append(f"shownotes noemen {paper} niet (ook niet als ontbrekend)")
        if "Ontbrekende en indirecte bronnen" not in md:
            errors.append("shownotes missen de sectie 'Ontbrekende en indirecte bronnen'")
        urls = sorted(set(re.findall(r"https?://[^\s)>\]]+", md)))
        if links:
            for u in urls:
                try:
                    req = urllib.request.Request(u, method="GET", headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) week-in-commentaren-linkcheck"})
                    code = urllib.request.urlopen(req, timeout=30).status
                except urllib.error.HTTPError as exc:
                    code = exc.code
                except Exception as exc:  # noqa: BLE001
                    code = f"fout: {exc.__class__.__name__}"
                print(f"  {code}  {u}")
                if code in (401, 402, 403) and "telegraaf.nl" in u:
                    print("        (telegraaf.nl blokkeert scripts; controleer deze link in Chrome)")
                elif code != 200:
                    errors.append(f"link opent niet ({code}): {u}")
    print(f"{ep_id}: {words} woorden, {len(ep['chapters'])} thema's, ongeveer {words / 150:.1f} minuten")
    return errors


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__); return 2
    errs = check(sys.argv[1], "--links" in sys.argv)
    for e in errs:
        print("FOUT:", e)
    print("OK" if not errs else f"{len(errs)} fout(en)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
