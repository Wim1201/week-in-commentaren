#!/usr/bin/env python3
r"""
Maakt van een aflevering een mp3 met gratis computerstemmen (Piper) op deze pc, en stuurt hem
met een melding naar de telefoon (ntfy). Geen GitHub en geen ElevenLabs nodig.

  python scripts/maak_audio_lokaal.py 2026-11-15              maken en melding sturen
  python scripts/maak_audio_lokaal.py 2026-11-15 --geen-melding   alleen maken
  python scripts/maak_audio_lokaal.py 2026-11-15 --controle       alleen het script nakijken

  Opties voor andere podcasts (bijvoorbeeld het Wielerbulletin):
    --map week                 lees week/<ID>.md in plaats van episodes/<ID>.md
    --stem-a nl_NL-pim-medium  andere stem voor A (ook voor tekst zonder 'A:'/'B:')
    --stemmen-map <map>        gedeelde map met al gedownloade stemmen
    --titel "..."              kop van de melding
    --naam "..."               naam van het bestand in iCloud Drive (bijv. "Wielerbulletin")

  iCloud Drive: bestaat C:\Users\<naam>\iCloudDrive, dan komt de volledige mp3 ook in
  iCloud Drive\Podcasts, zodat hij op de iPhone in de app Bestanden staat. Bij elke run worden
  bestanden in die map die ouder zijn dan 22 uur weggehaald (alleen .mp3).

  - Leest episodes/<ID>.md (kopjes '## ' en beurten 'A:' / 'B:'). Gewone alinea's zonder 'A:'/'B:'
    worden door stem A voorgelezen.
  - Stem, tempo en pauzes: "piper" in podcast.json (voice, tempo, paragraph_pause, chapter_pause).
    Zonder podcast.json gelden STEMMEN, TEMPO, BEURT_PAUZE en THEMA_PAUZE hieronder.
  - De Piper-code (stem downloaden en laden, voorlezen) wordt ook door build_episodes.py gebruikt,
    dat in de GitHub Action de audio voor de app maakt.
  - De stemmen worden de eerste keer gedownload naar de map voices\ (ongeveer 60 MB per stem).
  - Resultaat: audio\<ID>.mp3 (mono, 64 kbps: ongeveer 5 MB voor tien minuten).
  - Melding: ntfy-onderwerp uit het bestand .ntfy_topic; de mp3 gaat als bijlage mee.

Benodigd (eenmalig): pip install piper-tts lameenc
Exitcode 0 bij succes, 1 bij een fout (de fout staat op het scherm en in het logboek).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VOICES_DIR = ROOT / "voices"
AUDIO_DIR = ROOT / "audio"
HF = "https://huggingface.co/rhasspy/piper-voices/resolve/main"

# Stem per spreker: <taal>-<naam>-<kwaliteit>. Pim is een Nederlandse mannenstem, Nathalie een
# Vlaamse vrouwenstem (er is geen goede Nederlandse vrouwenstem in Piper). Alternatief voor B:
# "nl_NL-ronnie-medium" (Nederlands, Brabantse tongval).
STEMMEN = {"A": "nl_BE-nathalie-medium", "B": "nl_NL-pim-medium"}
# Standaardwaarden; podcast.json ("piper") gaat voor.
TEMPO = 1.08           # >1 is iets rustiger (Piper: length_scale)
BEURT_PAUZE = 0.35     # seconden stilte tussen twee alinea's (of beurten)
THEMA_PAUZE = 1.0      # seconden stilte tussen twee thema's
KBPS = 64
ICLOUD = Path.home() / "iCloudDrive" / "Podcasts"
OPRUIMEN_NA_UUR = 22
NTFY_MAX = 1_800_000   # gratis ntfy.sh weigert grotere bijlagen (HTTP 413)
SPEAKER_RE = re.compile(r"^\s*([AB])\s*:\s*(.*)$")


# ------------------------------------------------------------------ script lezen
def lees_aflevering(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8")
    meta, body = {}, raw
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, re.S)
    if m:
        body = m.group(2)
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.split("#")[0].strip().strip('"')
    themas, huidig, beurt = [], None, None
    for line in body.splitlines():
        h = re.match(r"^##\s+(.*)$", line)
        if h:
            huidig = {"titel": h.group(1).strip(), "beurten": []}
            themas.append(huidig)
            beurt = None
            continue
        if huidig is None or not line.strip():
            beurt = None
            continue
        sp = SPEAKER_RE.match(line)
        if sp:
            beurt = {"spreker": sp.group(1), "tekst": sp.group(2)}
            huidig["beurten"].append(beurt)
        elif beurt is not None:
            beurt["tekst"] += " " + line.strip()
        else:                                   # gewone alinea: stem A
            beurt = {"spreker": "A", "tekst": line.strip()}
            huidig["beurten"].append(beurt)
    for t in themas:
        for b in t["beurten"]:
            tekst = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", b["tekst"])
            b["tekst"] = re.sub(r"\s+", " ", re.sub(r"[*_`#>|]", "", tekst)).strip()
        t["beurten"] = [b for b in t["beurten"] if b["tekst"]]
    themas = [t for t in themas if t["beurten"]]
    if not themas:
        raise ValueError(f"{path.name}: geen '## '-thema's met 'A:'/'B:'-beurten gevonden")
    return {"meta": meta, "themas": themas}


# ------------------------------------------------------------------ stemmen
def stem_bestand(key: str, stemmen_map: Path | None = None) -> Path:
    """Geeft het pad van de stem; downloadt hem de eerste keer (drie pogingen)."""
    import time
    map_ = Path(stemmen_map) if stemmen_map else VOICES_DIR
    model = map_ / f"{key}.onnx"
    config = map_ / f"{key}.onnx.json"
    if model.exists() and config.exists():
        return model
    taal, naam, kwaliteit = key.split("-")
    map_.mkdir(parents=True, exist_ok=True)
    for doel in (config, model):
        url = f"{HF}/{taal.split('_')[0]}/{taal}/{naam}/{kwaliteit}/{doel.name}"
        print(f"Stem downloaden: {url}")
        tmp = doel.with_suffix(doel.suffix + ".deel")
        for poging in range(3):
            try:
                urllib.request.urlretrieve(url, tmp)
                break
            except urllib.error.HTTPError as e:
                if e.code == 404 or poging == 2:   # stem bestaat niet: niet opnieuw proberen
                    raise
            except OSError:
                if poging == 2:
                    raise
            time.sleep(10 * (poging + 1))
        tmp.replace(doel)
    return model


class Stem:
    """Een Piper-stem. tempo = length_scale (>1 is rustiger); standaard TEMPO."""

    def __init__(self, key: str, tempo: float | None = None, stemmen_map: Path | None = None):
        from piper import PiperVoice  # pip install piper-tts
        self.tempo = TEMPO if tempo is None else tempo
        self.voice = PiperVoice.load(str(stem_bestand(key, stemmen_map)))
        self.rate = self.voice.config.sample_rate
        try:
            from piper import SynthesisConfig
            self.cfg = SynthesisConfig(length_scale=self.tempo)
        except ImportError:   # oudere piper-tts
            self.cfg = None

    def spreek(self, tekst: str) -> bytes:
        """Tekst naar 16-bit mono PCM."""
        if self.cfg is not None:
            return b"".join(c.audio_int16_bytes for c in self.voice.synthesize(tekst, syn_config=self.cfg))
        return b"".join(self.voice.synthesize_stream_raw(tekst, length_scale=self.tempo))


def piper_instellingen(cfg: dict) -> dict:
    """Leest "piper" uit podcast.json: stem per spreker, tempo en pauzes.
    Eén verteller: "voice" geldt voor A en B. De oude vorm {"A": ..., "B": ...} werkt ook nog."""
    p = cfg.get("piper") or {}
    stemmen = dict(STEMMEN)
    if p.get("voice"):
        stemmen = {"A": p["voice"], "B": p["voice"]}
    stemmen.update({k: v for k, v in p.items() if k in ("A", "B")})
    return {"stemmen": stemmen,
            "tempo": float(p.get("tempo", TEMPO)),
            "alinea_pauze": float(p.get("paragraph_pause", BEURT_PAUZE)),
            "thema_pauze": float(p.get("chapter_pause", THEMA_PAUZE))}


def stilte(seconden: float, rate: int) -> bytes:
    return b"\x00\x00" * int(seconden * rate)


# ------------------------------------------------------------------ mp3 en melding
def naar_mp3(pcm: bytes, rate: int, uit: Path, kbps: int = KBPS) -> None:
    import lameenc  # pip install lameenc
    enc = lameenc.Encoder()
    enc.set_bit_rate(kbps)
    enc.set_in_sample_rate(rate)
    if kbps <= 32:
        enc.set_out_sample_rate(16000)
    enc.set_channels(1)
    enc.set_quality(2)
    data = enc.encode(pcm) + enc.flush()
    tmp = uit.with_suffix(".deel")
    tmp.write_bytes(data)
    tmp.replace(uit)


def telefoonversie(pcm: bytes, rate: int, mp3: Path) -> Path:
    """Kleinere kopie voor de melding: zo hoog mogelijke kwaliteit onder de limiet van ntfy.sh."""
    seconden = len(pcm) / 2 / rate
    for kbps in (48, 40, 32, 24, 16, 8):
        if kbps * 1000 / 8 * seconden * 1.02 <= NTFY_MAX:
            break
    if kbps >= KBPS:
        return mp3
    klein = mp3.with_name(mp3.stem + "-telefoon.mp3")
    naar_mp3(pcm, rate, klein, kbps)
    print(f"Telefoonversie: {klein.name} ({kbps} kbps, {klein.stat().st_size // 1024} kB)")
    return klein


def naar_icloud(mp3: Path, naam: str, ep_id: str) -> str | None:
    """Zet de volledige mp3 in iCloud Drive\\Podcasts en ruimt oude afleveringen daar op."""
    if not ICLOUD.parent.exists():
        print("Geen iCloud Drive-map gevonden: niet naar iCloud gekopieerd.")
        return None
    import shutil
    import time
    ICLOUD.mkdir(exist_ok=True)
    grens = time.time() - OPRUIMEN_NA_UUR * 3600
    for oud in ICLOUD.glob("*.mp3"):
        if oud.stat().st_mtime < grens:
            oud.unlink()
            print(f"Opgeruimd in iCloud: {oud.name}")
    doel = ICLOUD / f"{naam} {ep_id}.mp3"
    shutil.copyfile(mp3, doel)
    print(f"In iCloud Drive: {doel}")
    return doel.name


def melding(mp3: Path, titel: str, minuten: int, kop: str, icloud_naam: str | None = None) -> None:
    f = ROOT / ".ntfy_topic"
    if not f.exists():
        print("Geen .ntfy_topic gevonden: geen melding verstuurd.")
        return
    topic = f.read_text(encoding="utf-8").strip()
    data = mp3.read_bytes()
    bericht = f"{titel} ({minuten} min). Tik op de bijlage om te luisteren."
    if icloud_naam:
        bericht += f" Ook de hele dag in Bestanden > iCloud Drive > Podcasts ({icloud_naam})."
    if len(data) > NTFY_MAX:
        bericht = f"{titel} ({minuten} min). Te groot om mee te sturen; staat op de pc in audio\\{mp3.name}."
        req = urllib.request.Request(f"https://ntfy.sh/{topic}", data=bericht.encode("utf-8"), method="POST")
    else:
        req = urllib.request.Request(f"https://ntfy.sh/{topic}", data=data, method="PUT")
        req.add_header("Filename", mp3.name)
        req.add_header("Message", bericht.encode("utf-8").decode("latin-1"))
    req.add_header("Title", kop.encode("utf-8").decode("latin-1"))
    req.add_header("Tags", "headphones")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            if r.status >= 300:
                raise RuntimeError(f"ntfy gaf status {r.status}")
    except urllib.error.HTTPError as e:
        if e.code != 413:
            raise
        # bijlage toch te groot: dan alleen een bericht, de mp3 staat op de pc
        kaal = urllib.request.Request(f"https://ntfy.sh/{topic}", method="POST", data=(
            f"{titel} ({minuten} min). Bijlage te groot voor ntfy; staat op de pc in audio\\{mp3.name}."
        ).encode("utf-8"))
        kaal.add_header("Title", kop.encode("utf-8").decode("latin-1"))
        kaal.add_header("Tags", "headphones")
        urllib.request.urlopen(kaal, timeout=60).close()
        print("Bijlage te groot (413); melding zonder bijlage verstuurd.")
        return
    print("Melding verstuurd.")


# ------------------------------------------------------------------ hoofdprogramma
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("id", help="aflevering-ID, bijvoorbeeld 2026-11-15")
    ap.add_argument("--geen-melding", action="store_true")
    ap.add_argument("--controle", action="store_true", help="alleen het script lezen en woorden tellen")
    ap.add_argument("--map", default="episodes")
    ap.add_argument("--stem-a")
    ap.add_argument("--stem-b")
    ap.add_argument("--stemmen-map")
    ap.add_argument("--titel", default="De week in commentaren staat klaar")
    ap.add_argument("--naam", default="De week in commentaren")
    args = ap.parse_args()
    global VOICES_DIR
    if args.stemmen_map:
        VOICES_DIR = Path(args.stemmen_map)

    for stream in (sys.stdout, sys.stderr):   # namen met accenten ook in een logboek goed
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    cfg_path = ROOT / "podcast.json"
    inst = piper_instellingen(json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {})
    stemmen = inst["stemmen"]
    if args.stem_a:
        stemmen["A"] = args.stem_a
    if args.stem_b:
        stemmen["B"] = args.stem_b

    try:
        ep = lees_aflevering(ROOT / args.map / f"{args.id}.md")
        woorden = sum(len(b["tekst"].split()) for t in ep["themas"] for b in t["beurten"])
        if args.controle:
            print(f"OK: {len(ep['themas'])} hoofdstukken, {woorden} woorden")
            return 0
        nodig = {b["spreker"] for t in ep["themas"] for b in t["beurten"]}
        sprekers = {s: Stem(k, tempo=inst["tempo"]) for s, k in stemmen.items() if s in nodig}
        rates = {s.rate for s in sprekers.values()}
        if len(rates) != 1:
            raise RuntimeError(f"de stemmen hebben verschillende samplefrequenties: {rates}")
        rate = rates.pop()

        delen = []
        for i, thema in enumerate(ep["themas"]):
            if i:
                delen.append(stilte(inst["thema_pauze"], rate))
            for j, b in enumerate(thema["beurten"]):
                if j:
                    delen.append(stilte(inst["alinea_pauze"], rate))
                delen.append(sprekers[b["spreker"]].spreek(b["tekst"]))
            print(f"  {thema['titel']}")
        pcm = b"".join(delen)

        AUDIO_DIR.mkdir(exist_ok=True)
        mp3 = AUDIO_DIR / f"{args.id}.mp3"
        naar_mp3(pcm, rate, mp3)
        minuten = round(len(pcm) / 2 / rate / 60)
        print(f"Klaar: {mp3} ({minuten} minuten, {mp3.stat().st_size // 1024} kB)")

        if not args.geen_melding:
            titel = ep["meta"].get("title", f"Aflevering {args.id}")
            try:
                icloud_naam = naar_icloud(mp3, args.naam, args.id)
            except OSError as e:
                print(f"Kopiëren naar iCloud Drive mislukt: {e}")
                icloud_naam = None
            melding(telefoonversie(pcm, rate, mp3), titel, minuten, args.titel, icloud_naam)
    except Exception as e:  # noqa: BLE001
        print(f"FOUT: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
