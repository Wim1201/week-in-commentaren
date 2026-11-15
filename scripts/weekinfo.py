#!/usr/bin/env python3
"""
Zet de weekopdracht klaar voor Claude: bepaalt periode, bestandsnaam en modus, en schrijft
logs/opdracht.md (= deze kop + scripts/weekly.md).

  - Aflevering-ID = de datum van de zondag waarop de aflevering verschijnt (vandaag, of de
    laatste zondag als het script op een andere dag draait).
  - Periode = de zondag een week eerder tot en met de zaterdag ervoor.
  - Modus MAKEN als episodes/<ID>.md nog niet bestaat, anders CONTROLE.

Exitcode 0; drukt "<MODUS> <ID>" af (bijv. "MAKEN 2026-11-22") voor het .bat-bestand.
Een datum als argument (python scripts/weekinfo.py 2026-11-22) doet alsof het die dag is.
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DAYS = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
MONTHS = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus",
          "september", "oktober", "november", "december"]


def nl(d: dt.date) -> str:
    return f"{DAYS[d.weekday()]} {d.day} {MONTHS[d.month - 1]} {d.year}"


def main() -> int:
    try:
        today = dt.datetime.now(ZoneInfo("Europe/Amsterdam")).date()
    except Exception:  # noqa: BLE001  (Windows zonder tzdata)
        today = dt.date.today()
    if len(sys.argv) > 1:
        today = dt.date.fromisoformat(sys.argv[1])
    sunday = today - dt.timedelta(days=(today.weekday() + 1) % 7)
    start, end = sunday - dt.timedelta(days=7), sunday - dt.timedelta(days=1)
    ep_id = sunday.isoformat()
    mode = "CONTROLE" if (ROOT / "episodes" / f"{ep_id}.md").exists() else "MAKEN"

    head = (f"# Gegevens voor deze run\n\n"
            f"- Vandaag: {nl(today)}\n"
            f"- Modus: **{mode}**\n"
            f"- Aflevering-ID: `{ep_id}` (bestanden `episodes/{ep_id}.md` en `shownotes/{ep_id}.md`)\n"
            f"- Behandelde periode: {nl(start)} tot en met {nl(end)} "
            f"(period_start {start.isoformat()}, period_end {end.isoformat()})\n\n---\n\n")
    (ROOT / "logs").mkdir(exist_ok=True)
    body = (ROOT / "scripts" / "weekly.md").read_text(encoding="utf-8")
    (ROOT / "logs" / "opdracht.md").write_text(head + body, encoding="utf-8")
    print(mode, ep_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
