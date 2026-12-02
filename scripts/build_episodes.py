#!/usr/bin/env python3
"""
Bouwt De week in commentaren: script -> mp3 -> podcastfeed.

Voor elk script in episodes/*.md:
  1. leest de kop (front matter) en de hoofdstukken ('## ' = thema),
  2. zet de tekst om in spraak. Welke stem: "engine" in podcast.json.
       "piper"       gratis computerstem, draait in de GitHub Action zelf; geen sleutel nodig.
                     Stem, tempo en pauzes staan onder "piper" (één verteller). De Piper-code
                     komt uit maak_audio_lokaal.py; de stem wordt de eerste keer gedownload
                     naar --voices (de workflow bewaart die map in de cache).
       "elevenlabs"  ElevenLabs met de stemmen onder "elevenlabs"; vereist ELEVENLABS_API_KEY.
                     "model" en "voice_settings" (stability, similarity_boost) gaan met elk
                     verzoek mee. Eén verteller gaat via text-to-speech, het enige eindpunt
                     dat ook similarity_boost aanneemt; twee stemmen via text-to-dialogue.
     Gewone alinea's (zonder 'A:'/'B:') zijn van de verteller (stem A).
     Veiligheid bij ElevenLabs: vóór het inspreken vraagt het script op hoeveel tekens er deze
     maand nog over zijn (kost niets). Is dat minder dan de aflevering plus "credit_margin"
     (5000), of is het niet op te vragen, dan wordt de aflevering met Piper ingesproken, gewoon
     gepubliceerd en volgt er een ntfy-melding,
  3. plakt alles met ffmpeg aan elkaar (korte pauzes tussen alinea's en thema's),
  4. bewaart hoofdstuktijden en een golfvorm voor de app,
  5. schrijft feed.json (voor de app) en feed.xml (podcastfeed met shownotes).

Een aflevering die al is ingesproken wordt overgeslagen (op basis van een hash van
het script). Een andere stem geldt dus alleen voor nieuwe of gewijzigde afleveringen.
Alle tekst wordt als UTF-8 gelezen en geschreven.

Gebruik:
  python scripts/build_episodes.py --store store --voices voices
  python scripts/build_episodes.py --store store --fake-tts      # zonder stem: alleen een toon
  python scripts/build_episodes.py --show-engine                 # drukt engine=... en voice=... af
  python scripts/build_episodes.py --dry-run                     # ElevenLabs: toont elk verzoek, verstuurt niets
  python scripts/build_episodes.py --dry-run --credit 3000       # idem, alsof er nog 3000 tekens tegoed zijn
  python scripts/build_episodes.py --store store --force 2026-11-29   # opnieuw inspreken met de huidige stem
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from email.utils import format_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API_BASE = "https://api.elevenlabs.io/v1"
KEEP_EPISODES = int(os.environ.get("KEEP_EPISODES", "26"))   # half jaar
OUTPUT_FORMAT = "mp3_44100_128"
TURN_PAUSE = 0.30       # ElevenLabs: seconden stilte tussen twee verzoeken of losse beurten
CHAPTER_PAUSE = 0.9     # ElevenLabs: seconden stilte tussen thema's (Piper: zie podcast.json)
ENGINES = ("piper", "elevenlabs")
DIALOGUE_CHUNK = 2400   # max. tekens per ElevenLabs-verzoek
SAMPLE_RATE = 44100
PEAK_COUNT = 240
SPEAKER_RE = re.compile(r"^\s*([AB])\s*:\s*(.*)$")
CREDIT_MARGIN = 5000    # tekens die na een ElevenLabs-aflevering over moeten blijven
DRY_RUN = False         # --dry-run: ElevenLabs-verzoeken tonen in plaats van versturen
DRY_CREDIT: int | None = None   # --dry-run --credit N: doe alsof er nog N tekens tegoed zijn
_dry_log: list[int] = []   # tekens per getoond verzoek


def annotate(message: str) -> None:
    print(f"! {message}", file=sys.stderr)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::error::{message}")


def warn(message: str) -> None:
    print(f"  ! {message}", file=sys.stderr)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::warning::{message}")


def dots(n: int) -> str:
    """12345 -> 12.345"""
    return f"{n:,}".replace(",", ".")


def notify(title: str, message: str, send: bool = True) -> None:
    """Melding naar de telefoon via ntfy.sh (onderwerp: NTFY_TOPIC). Laat de run nooit mislukken."""
    print(f"  melding: {title}: {message}")
    if not send:
        print("  (droog: melding niet verstuurd)")
        return
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if not topic:
        print("  (geen NTFY_TOPIC ingesteld: melding niet verstuurd)")
        return
    import requests
    try:
        r = requests.post(f"https://ntfy.sh/{topic}", data=message.encode("utf-8"),
                          headers={"Title": title, "Tags": "warning"}, timeout=30)
        r.raise_for_status()
        print("  melding verstuurd")
    except requests.RequestException as exc:
        warn(f"de melding via ntfy is niet verstuurd ({exc.__class__.__name__})")


# ------------------------------------------------------------------ parsing

def parse_front_matter(raw: str) -> tuple[dict, str]:
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, re.S)
    if not m:
        return {}, raw
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"')
    return meta, m.group(2)


def clean_for_speech(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)     # markdown links
    text = re.sub(r"[*_`#>|]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_episode(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8")
    meta, body = parse_front_matter(raw)
    chapters, current, turn = [], None, None
    for line in body.splitlines():
        h = re.match(r"^##\s+(.*)$", line)
        if h:
            current = {"title": h.group(1).strip(), "turns": []}
            chapters.append(current)
            turn = None
            continue
        if current is None or not line.strip():
            turn = None if not line.strip() else turn
            continue
        sp = SPEAKER_RE.match(line)
        if sp:
            turn = {"speaker": sp.group(1), "text": sp.group(2)}
            current["turns"].append(turn)
        elif turn is not None:                     # doorlopende regel van dezelfde beurt
            turn["text"] += " " + line.strip()
        else:                                      # gewone alinea: de verteller (stem A)
            turn = {"speaker": "A", "text": line.strip()}
            current["turns"].append(turn)
    for ch in chapters:
        for t in ch["turns"]:
            t["text"] = clean_for_speech(t["text"])
        ch["turns"] = [t for t in ch["turns"] if t["text"]]
    chapters = [c for c in chapters if c["turns"]]
    if not chapters:
        raise ValueError(f"{path.name}: geen '## '-thema's met tekst gevonden")

    date = meta.get("date") or path.stem[:10]
    dt.date.fromisoformat(date)
    return {
        "id": path.stem,
        "date": date,
        "period_start": meta.get("period_start", ""),
        "period_end": meta.get("period_end", ""),
        "title": meta.get("title", f"De week in commentaren, {date}"),
        "summary": meta.get("summary", ""),
        "chapters": chapters,
        "words": sum(len(t["text"].split()) for c in chapters for t in c["turns"]),
        "hash": hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16],
    }


# ------------------------------------------------------------------ shownotes

def md_inline(text: str) -> str:
    text = html.escape(text, quote=False)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
                  lambda m: f'<a href="{html.escape(m.group(2))}">{m.group(1)}</a>', text)
    text = re.sub(r"(?<![\"'>])(https?://[^\s<]+)", r'<a href="\1">\1</a>', text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)
    return text


def markdown_to_html(md: str) -> str:
    """Small markdown subset: headings, lists, paragraphs, links, bold/italic."""
    out, para, in_list = [], [], False

    def flush():
        nonlocal para
        if para:
            out.append("<p>" + md_inline(" ".join(para)) + "</p>")
            para = []

    for line in md.splitlines():
        s = line.rstrip()
        h = re.match(r"^(#{1,4})\s+(.*)$", s)
        li = re.match(r"^\s*[-*]\s+(.*)$", s)
        if h:
            flush()
            if in_list:
                out.append("</ul>"); in_list = False
            lvl = min(4, len(h.group(1)) + 1)
            out.append(f"<h{lvl}>{md_inline(h.group(2))}</h{lvl}>")
        elif li:
            flush()
            if not in_list:
                out.append("<ul>"); in_list = True
            out.append("<li>" + md_inline(li.group(1)) + "</li>")
        elif not s.strip():
            flush()
            if in_list:
                out.append("</ul>"); in_list = False
        elif in_list and line.startswith("  "):
            out[-1] = out[-1][:-5] + " " + md_inline(s.strip()) + "</li>"
        else:
            if in_list:
                out.append("</ul>"); in_list = False
            para.append(s.strip())
    flush()
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def load_shownotes(ep_id: str, shownotes_dir: Path) -> tuple[str, str]:
    p = shownotes_dir / f"{ep_id}.md"
    if not p.exists():
        return "", ""
    md = p.read_text(encoding="utf-8")
    _, body = parse_front_matter(md)
    body = re.sub(r"^#\s+.*\n", "", body, count=1)          # titel staat al in de feed
    return md, markdown_to_html(body)


# ------------------------------------------------------------------ TTS

def engine_of(cfg: dict) -> str:
    engine = str(cfg.get("engine", "piper")).strip().lower()
    if engine not in ENGINES:
        raise ValueError(f'podcast.json: "engine" is "{engine}", verwacht: {" of ".join(ENGINES)}')
    return engine


def piper_settings(cfg: dict) -> dict:
    """Stem, tempo en pauzes uit podcast.json ("piper"), via maak_audio_lokaal.py."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from maak_audio_lokaal import piper_instellingen
    return piper_instellingen(cfg)


_piper_voices: dict = {}   # stemnaam -> geladen stem (één keer laden per run)


def piper_voice(name: str, tempo: float, voices_dir: Path):
    if name not in _piper_voices:
        from maak_audio_lokaal import Stem
        _piper_voices[name] = Stem(name, tempo=tempo, stemmen_map=voices_dir)
        print(f"  Piper-stem: {name} ({_piper_voices[name].rate} Hz, tempo {tempo})")
    return _piper_voices[name]


def render_chapter_piper(ch: dict, idx: int, work: Path, settings: dict, voices_dir: Path) -> Path:
    """Eén thema met Piper: alinea voor alinea, met een korte stilte ertussen."""
    from maak_audio_lokaal import stilte
    out = work / f"ch{idx:02d}.mp3"
    parts, rate = [], None
    for t in ch["turns"]:
        voice = piper_voice(settings["stemmen"][t["speaker"]], settings["tempo"], voices_dir)
        if rate not in (None, voice.rate):
            raise RuntimeError("de Piper-stemmen hebben verschillende samplefrequenties")
        rate = voice.rate
        parts.append(voice.spreek(t["text"]))
    pcm = stilte(settings["alinea_pauze"], rate).join(p for p in parts if p)
    if not pcm:
        raise RuntimeError("Piper gaf geen audio")
    # Piper geeft ruwe 16-bit mono PCM; naar hetzelfde mp3-formaat als de pauzes.
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "s16le", "-ar", str(rate), "-ac", "1",
                    "-i", "-", "-ar", str(SAMPLE_RATE), "-b:a", "128k", str(out)],
                   input=pcm, check=True)
    return out


def eleven_settings(cfg: dict) -> dict:
    """Stemmen, model en voice_settings uit podcast.json ("elevenlabs").

    "voice_settings" gaat ongewijzigd mee met elk text-to-speech-verzoek; wat er niet in staat,
    blijft de standaard van ElevenLabs."""
    eleven = cfg.get("elevenlabs") or cfg           # oude vorm: "voices" en "model" bovenaan
    entries = eleven.get("voices") or {}
    voices = {k: str(v.get("id", "")).strip() for k, v in entries.items()}
    if not voices.get("A"):
        raise ValueError('podcast.json: "elevenlabs" > "voices" > "A" > "id" ontbreekt')
    settings = dict(eleven.get("voice_settings") or {})
    for key in ("stability", "similarity_boost", "style"):
        value = settings.get(key)
        if value is not None and not (isinstance(value, (int, float)) and 0 <= value <= 1):
            raise ValueError(f'podcast.json: "elevenlabs" > "voice_settings" > "{key}" is {value!r}, '
                             "verwacht een getal van 0 tot en met 1")
    return {"voices": voices,
            "names": {k: v.get("name", k) for k, v in entries.items()},
            "model": os.environ.get("ELEVENLABS_MODEL") or eleven.get("model", "eleven_v4"),
            "voice_settings": settings,
            "credit_margin": int(eleven.get("credit_margin", CREDIT_MARGIN))}


def eleven_chars(ep: dict) -> int:
    """Aantal tekens dat ElevenLabs voor deze aflevering krijgt (per verzoek, met witregels)."""
    return sum(len("\n\n".join(t["text"] for t in turns))
               for ch in ep["chapters"] for turns in chunk_turns(ch["turns"]))


def eleven_credit() -> tuple[int | None, str]:
    """Tekens die deze maand nog over zijn bij ElevenLabs (character_limit - character_count).
    Opvragen kost niets. Geeft (None, reden) als het niet op te vragen is."""
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key:
        return None, "het secret ELEVENLABS_API_KEY ontbreekt"
    import requests
    why = ""
    for attempt in range(3):
        try:
            r = requests.get(f"{API_BASE}/user/subscription",
                             headers={"xi-api-key": key}, timeout=30)
        except requests.RequestException as exc:
            why = f"geen verbinding ({exc.__class__.__name__})"
        else:
            if r.status_code == 200:
                try:
                    data = r.json()
                    return int(data["character_limit"]) - int(data["character_count"]), ""
                except (ValueError, KeyError, TypeError):
                    return None, "onverwacht antwoord van ElevenLabs"
            why = f"HTTP {r.status_code}"
            if r.status_code not in (429, 500, 502, 503, 504):
                print(f"  ! ElevenLabs: {why}: {r.text[:200]}", file=sys.stderr)
                break
        time.sleep(5 * (attempt + 1))
    return None, why


def credit_notice(ep: dict, el: dict) -> str:
    """Controleert of het tegoed genoeg is voor deze aflevering plus de reserve. Geeft "" als
    ElevenLabs gebruikt kan worden, anders de tekst van de melding (dan wordt het Piper)."""
    chars, margin = eleven_chars(ep), el["credit_margin"]
    left, why = (DRY_CREDIT, "") if DRY_CREDIT is not None else eleven_credit()
    if left is None and DRY_RUN:
        print(f"  {ep['id']}: tegoed niet opgevraagd ({why}); hieronder wat er bij voldoende "
              "tegoed gebeurt")
        return ""
    if left is None:
        return f"ElevenLabs-tegoed niet op te vragen ({why}), aflevering met Piper ingesproken"
    if left < chars + margin:
        return (f"ElevenLabs-tegoed bijna op, aflevering met Piper ingesproken (nog {dots(left)} "
                f"tekens, nodig {dots(chars)} plus {dots(margin)} reserve)")
    print(f"  {ep['id']}: ElevenLabs-tegoed nog {dots(left)} tekens, nodig {dots(chars)} plus "
          f"{dots(margin)} reserve: genoeg")
    return ""


def check_elevenlabs(el: dict) -> None:
    """Vraagt ElevenLabs of deze sleutel de stemmen kent. Kost geen tegoed. Mislukt de controle
    (bijvoorbeeld een sleutel zonder leesrecht op stemmen), dan is dat alleen een waarschuwing."""
    import requests
    for speaker, voice in el["voices"].items():
        try:
            r = requests.get(f"{API_BASE}/voices/{voice}",
                             headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]}, timeout=30)
        except requests.RequestException as exc:
            warn(f"ElevenLabs: stem {speaker} niet gecontroleerd ({exc.__class__.__name__})")
            continue
        if r.status_code == 200:
            print(f"ElevenLabs: stem {speaker} gevonden: {r.json().get('name')} ({voice})")
        else:
            warn(f"ElevenLabs: stem {speaker} ({voice}) niet gecontroleerd: "
                 f"HTTP {r.status_code}: {r.text[:200]}")


def _dry_post(url: str, payload: dict, out: Path) -> str:
    """--dry-run: toont het verzoek dat naar ElevenLabs zou gaan en schrijft een toon als audio."""
    texts = [payload["text"]] if "text" in payload else [i["text"] for i in payload["inputs"]]
    shown = {k: v for k, v in payload.items() if k not in ("text", "inputs")}
    if "inputs" in payload:
        shown["voice_ids"] = sorted({i["voice_id"] for i in payload["inputs"]})
    chars = sum(len(t) for t in texts)
    _dry_log.append(chars)
    print(f"    [niet verstuurd] POST {url}?output_format={OUTPUT_FORMAT}")
    print(f"      {json.dumps(shown, ensure_ascii=False)}")
    print(f"      tekst: {chars} tekens, begint met \"{texts[0][:48]}\"")
    tts_fake(max(1.5, chars / 15), 210, out)
    return ""


def _post(url: str, payload: dict, out: Path) -> str:
    if DRY_RUN:
        return _dry_post(url, payload, out)
    import requests
    headers = {"xi-api-key": os.environ["ELEVENLABS_API_KEY"],
               "Content-Type": "application/json", "Accept": "audio/mpeg"}
    last = ""
    for attempt in range(4):
        r = requests.post(url, params={"output_format": OUTPUT_FORMAT},
                          headers=headers, json=payload, timeout=600)
        if r.status_code == 200 and r.content:
            out.write_bytes(r.content)
            return ""
        last = f"HTTP {r.status_code}: {r.text[:300]}"
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(6 * (attempt + 1))
            continue
        break
    return last


def tts_dialogue(turns: list[dict], el: dict, out: Path) -> str:
    """Whole stretch of conversation in one request: natural turn-taking.
    Dit eindpunt kent alleen stability; similarity_boost kan hier niet mee."""
    payload = {"inputs": [{"text": t["text"], "voice_id": el["voices"][t["speaker"]]} for t in turns],
               "model_id": el["model"], "language_code": "nl"}
    if "stability" in el["voice_settings"]:
        payload["settings"] = {"stability": el["voice_settings"]["stability"]}
    return _post(f"{API_BASE}/text-to-dialogue", payload, out)


def tts_single(text: str, voice: str, el: dict, out: Path) -> str:
    """Eén stem: de voice_settings uit podcast.json gaan in hun geheel mee."""
    payload = {"text": text, "model_id": el["model"], "language_code": "nl"}
    if el["voice_settings"]:
        payload["voice_settings"] = el["voice_settings"]
    return _post(f"{API_BASE}/text-to-speech/{voice}", payload, out)


def tts_fake(seconds: float, freq: int, out: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
         f"sine=frequency={freq}:duration={seconds:.2f}", "-f", "lavfi", "-i",
         f"anoisesrc=d={seconds:.2f}:a=0.12", "-filter_complex",
         "[0][1]amix=inputs=2,volume='0.35+0.6*abs(sin(t*2.1)*sin(t*0.4))':eval=frame",
         "-ar", str(SAMPLE_RATE), "-b:a", "128k", str(out)], check=True)


# ------------------------------------------------------------------ audio

def duration_of(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(path)],
                         check=True, capture_output=True, text=True).stdout
    return float(out.strip())


def silence(seconds: float, out: Path) -> Path:
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    f"anullsrc=r={SAMPLE_RATE}:cl=mono", "-t", str(seconds),
                    "-b:a", "128k", str(out)], check=True)
    return out


def concat(parts: list[Path], out: Path, workdir: Path, final: bool = False) -> None:
    listing = workdir / f"list-{out.stem}.txt"
    listing.write_text("\n".join(f"file '{p.as_posix()}'" for p in parts), encoding="utf-8")
    args = ["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
            "-ac", "1", "-ar", str(SAMPLE_RATE)]
    if final:   # one clean mono file at podcast loudness, small enough for weekly use
        args += ["-b:a", "80k", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                 "-id3v2_version", "3", "-metadata", "title=" + out.stem]
    else:
        args += ["-b:a", "128k"]
    subprocess.run(args + [str(out)], check=True)


def chunk_turns(turns: list[dict], limit: int = DIALOGUE_CHUNK) -> list[list[dict]]:
    chunks, cur, size = [], [], 0
    for t in turns:
        if cur and size + len(t["text"]) > limit:
            chunks.append(cur); cur, size = [], 0
        cur.append(t); size += len(t["text"])
    if cur:
        chunks.append(cur)
    return chunks


def render_chapter(ch: dict, idx: int, work: Path, el: dict, fake: bool) -> Path:
    out = work / f"ch{idx:02d}.mp3"
    parts: list[Path] = []
    gap = silence(TURN_PAUSE, work / "turnpause.mp3")
    if fake:
        for k, t in enumerate(ch["turns"]):
            p = work / f"ch{idx:02d}_t{k:03d}.mp3"
            tts_fake(max(1.5, len(t["text"].split()) / 2.6), 210 if t["speaker"] == "A" else 120, p)
            parts += [p, gap]
        concat(parts[:-1], out, work)
        return out

    voices = el["voices"]
    for c, turns in enumerate(chunk_turns(ch["turns"])):
        p = work / f"ch{idx:02d}_d{c:02d}.mp3"
        speakers = sorted({t["speaker"] for t in turns})
        unknown = [s for s in speakers if not voices.get(s)]
        if unknown:
            raise RuntimeError(f"stem {unknown[0]} staat niet onder \"elevenlabs\" > \"voices\" in podcast.json")
        if parts:
            parts.append(gap)
        if len(speakers) == 1:
            # Eén stem: text-to-speech, met stability én similarity_boost uit podcast.json.
            err = tts_single("\n\n".join(t["text"] for t in turns), voices[speakers[0]], el, p)
            if err:
                warn(f"text-to-speech lukte niet ({err}); verder met text-to-dialogue, "
                     "zonder similarity_boost")
                err = tts_dialogue(turns, el, p)
                if err:
                    raise RuntimeError(f"ElevenLabs mislukt: {err}")
            parts.append(p)
            continue
        err = tts_dialogue(turns, el, p)
        if not err:
            parts.append(p)
            continue
        # Fallback: each turn separately with text-to-speech, short pause in between.
        warn(f"text-to-dialogue lukte niet ({err}); per beurt verder")
        for k, t in enumerate(turns):
            q = work / f"ch{idx:02d}_d{c:02d}_t{k:03d}.mp3"
            err2 = tts_single(t["text"], voices[t["speaker"]], el, q)
            if err2:
                raise RuntimeError(f"ElevenLabs mislukt: {err2}")
            parts += [q, gap]
        parts.pop()
    concat(parts, out, work)
    return out


def waveform_peaks(path: Path, count: int = PEAK_COUNT) -> list[float]:
    import numpy as np
    pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-ac", "1",
                          "-ar", "8000", "-f", "s16le", "-"], check=True, capture_output=True).stdout
    s = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    if s.size == 0:
        return [0.0] * count
    rms = np.array([np.sqrt(np.mean(c ** 2)) if c.size else 0.0 for c in np.array_split(s, count)])
    rms = rms / (rms.max() or 1.0)
    return [round(float(v) ** 0.7, 3) for v in rms]


def render_episode(ep: dict, audio_dir: Path, cfg: dict, fake: bool,
                   voices_dir: Path, force: bool = False) -> tuple[dict, bool]:
    mp3, meta_path = audio_dir / f"{ep['id']}.mp3", audio_dir / f"{ep['id']}.json"
    if mp3.exists() and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("hash") == ep["hash"] and not force:
            print(f"= {ep['id']}: al ingesproken")
            return meta, False

    engine = "fake" if fake else engine_of(cfg)
    chapter_pause, settings, el, voice, model = CHAPTER_PAUSE, {}, {}, "", "fake"
    notice, tone_only = "", fake
    if engine == "elevenlabs":
        # Veiligheid: te weinig tegoed (of niet op te vragen) betekent Piper, met een melding.
        notice = credit_notice(ep, eleven_settings(cfg))
        if notice:
            engine = "piper"
            tone_only = DRY_RUN     # droog: Piper niet echt laten draaien
    if engine == "piper":
        settings = piper_settings(cfg)
        chapter_pause = settings["thema_pauze"]
        voice = settings["stemmen"]["A"]
        model = "piper:" + voice
    elif engine == "elevenlabs":
        el = eleven_settings(cfg)
        model, voice = el["model"], el["names"]["A"]
    print(f"+ {ep['id']}: {len(ep['chapters'])} thema's, {ep['words']} woorden ({engine})")
    if engine == "elevenlabs":
        print(f"  ElevenLabs-stem: {voice} ({el['voices']['A']}), model {model}, "
              f"voice_settings {json.dumps(el['voice_settings'])}")
    dry_from = len(_dry_log)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        gap = silence(chapter_pause, work / "chapterpause.mp3")
        gap_len = duration_of(gap)
        parts, starts, t = [], [], 0.0
        for i, ch in enumerate(ep["chapters"]):
            if i:
                parts.append(gap); t += gap_len
            if engine == "piper" and not tone_only:
                p = render_chapter_piper(ch, i, work, settings, voices_dir)
            else:
                p = render_chapter(ch, i, work, el, tone_only)
            starts.append(round(t, 2)); parts.append(p)
            d = duration_of(p); t += d
            print(f"  - {ch['title']}: {d:.1f} s")
        concat(parts, mp3, work, final=True)
    if DRY_RUN:
        sent = _dry_log[dry_from:]
        print(f"  = {ep['id']}: {len(sent)} verzoeken, samen {sum(sent)} tekens (niets verstuurd)")
        if notice:
            print("  (droog: Piper is niet gedraaid; de audio is hier alleen een toon)")

    meta = {"hash": ep["hash"], "duration": round(duration_of(mp3), 2),
            "bytes": mp3.stat().st_size,
            "chapters": [{"title": c["title"], "start": s} for c, s in zip(ep["chapters"], starts)],
            "peaks": waveform_peaks(mp3), "model": "fake" if fake else model,
            "engine": engine, "voice": voice,
            "rendered": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    if notice:
        meta["note"] = notice.split(",")[0]
    meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    if notice:   # met Piper ingesproken in plaats van ElevenLabs: laat het weten
        if os.environ.get("GITHUB_ACTIONS") == "true":
            print(f"::warning::{ep['id']}: {notice}")
        notify(cfg["title"], notice, send=not DRY_RUN)
    return meta, True


# ------------------------------------------------------------------ feeds

def rss(cfg: dict, items: list[dict]) -> str:
    site = cfg["site_url"].rstrip("/") + "/"
    e = lambda s: html.escape(s or "", quote=True)
    photo = cfg["photo"]
    credit = (f"Foto: {photo['title']} door {photo['author']}, {photo['license']} "
              f"({photo['source_url']}), {photo['changes']}.")
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" '
           'xmlns:content="http://purl.org/rss/1.0/modules/content/" '
           'xmlns:atom="http://www.w3.org/2005/Atom" xmlns:podcast="https://podcastindex.org/namespace/1.0">',
           "<channel>",
           f"<title>{e(cfg['title'])}</title>",
           f"<link>{site}</link>",
           f'<atom:link href="{site}feed.xml" rel="self" type="application/rss+xml"/>',
           f"<language>{cfg['language']}</language>",
           f"<description>{e(cfg['description'] + ' ' + credit)}</description>",
           f"<itunes:summary>{e(cfg['description'])}</itunes:summary>",
           f"<itunes:subtitle>{e(cfg['subtitle'])}</itunes:subtitle>",
           f"<itunes:author>{e(cfg['author'])}</itunes:author>",
           f'<itunes:image href="{site}img/cover.jpg"/>',
           f"<image><url>{site}img/cover.jpg</url><title>{e(cfg['title'])}</title><link>{site}</link></image>",
           f'<itunes:category text="{e(cfg["category"])}"><itunes:category text="{e(cfg["subcategory"])}"/></itunes:category>',
           f"<itunes:explicit>{'true' if cfg['explicit'] else 'false'}</itunes:explicit>",
           "<itunes:type>episodic</itunes:type>",
           f"<copyright>{e(credit)}</copyright>"]
    for it in items:
        pub = dt.datetime.fromisoformat(it["date"] + "T07:30:00+01:00")
        url = f"{site}audio/{it['id']}.mp3"
        notes = it["shownotes_html"] or f"<p>{e(it['summary'])}</p>"
        out += ["<item>",
                f"<title>{e(it['title'])}</title>",
                f"<description>{e(it['summary'])}</description>",
                f"<content:encoded><![CDATA[{notes}]]></content:encoded>",
                f'<enclosure url="{url}" length="{it["bytes"]}" type="audio/mpeg"/>',
                f'<guid isPermaLink="false">week-in-commentaren-{it["id"]}</guid>',
                f"<pubDate>{format_datetime(pub)}</pubDate>",
                f"<itunes:duration>{int(round(it['duration']))}</itunes:duration>",
                f'<itunes:image href="{site}img/cover.jpg"/>',
                "<itunes:episodeType>full</itunes:episodeType>",
                f'<podcast:chapters url="{site}audio/{it["id"]}.chapters.json" type="application/json+chapters"/>',
                "</item>"]
    out += ["</channel>", "</rss>"]
    return "\n".join(out) + "\n"


def main() -> int:
    global DRY_RUN, DRY_CREDIT
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", default=str(ROOT / "episodes"))
    ap.add_argument("--shownotes", default=str(ROOT / "shownotes"))
    ap.add_argument("--store", default="store", help="blijvende audio-opslag (branch 'audio')")
    ap.add_argument("--fake-tts", action="store_true")
    ap.add_argument("--voices", default=str(ROOT / "voices"), help="map met Piper-stemmen")
    ap.add_argument("--show-engine", action="store_true",
                    help="druk alleen de stemkeuze af (engine=... en voice=...), voor de workflow")
    ap.add_argument("--dry-run", action="store_true",
                    help="ElevenLabs: toon elk verzoek (stem, model, instellingen) zonder het te "
                         "versturen; kost geen tegoed en schrijft niets naar --store")
    ap.add_argument("--credit", type=int, metavar="N",
                    help="bij --dry-run: doe alsof er bij ElevenLabs nog N tekens tegoed zijn")
    ap.add_argument("--force", default="", metavar="ID",
                    help="spreek deze aflevering(en) opnieuw in, ook als het script niet is "
                         "gewijzigd (bijv. 2026-11-29; meerdere met een komma)")
    args = ap.parse_args()
    if args.credit is not None and not args.dry_run:
        ap.error("--credit werkt alleen samen met --dry-run")

    # Namen met accenten mogen nooit stuklopen op een console die geen UTF-8 is (Windows).
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    cfg = json.loads((ROOT / "podcast.json").read_text(encoding="utf-8"))
    try:
        engine = engine_of(cfg)
        el = eleven_settings(cfg) if engine == "elevenlabs" else {}
    except ValueError as exc:
        annotate(str(exc))
        return 1
    if args.show_engine:
        print(f"engine={engine}")
        # Piper is de gekozen stem of de reserve bij te weinig ElevenLabs-tegoed: altijd nodig.
        print(f"piper_voice={piper_settings(cfg)['stemmen']['A']}")
        if engine == "piper":
            print(f"voice={piper_settings(cfg)['stemmen']['A']}")
        else:
            print(f"voice={el['names']['A']}")
            print(f"voice_id={el['voices']['A']}")
            print(f"model={el['model']}")
            for key, value in el["voice_settings"].items():
                print(f"{key}={value}")
        return 0

    paths = sorted(Path(args.episodes).glob("*.md"), reverse=True)[:KEEP_EPISODES]
    force = {s.strip() for s in args.force.split(",") if s.strip()}
    unknown = sorted(force - {p.stem for p in paths})
    if unknown:
        annotate(f"--force: geen aflevering {', '.join(unknown)} in {args.episodes}")
        return 1

    dry_store = None
    if args.dry_run:
        if engine != "elevenlabs":
            print(f'--dry-run toont ElevenLabs-verzoeken; "engine" is nu "{engine}".')
            return 0
        DRY_RUN, DRY_CREDIT = True, args.credit
        dry_store = tempfile.TemporaryDirectory()
        args.store = dry_store.name      # nooit de echte opslag: de audio is hier alleen een toon
        print("DROOG: er gaat niets naar ElevenLabs; hieronder staat wat er verstuurd zou worden.")
    elif not args.fake_tts and engine == "elevenlabs":
        if not os.environ.get("ELEVENLABS_API_KEY", "").strip():
            # Geen sleutel: een nieuwe aflevering gaat dan naar Piper, met een melding.
            warn("Secret ELEVENLABS_API_KEY ontbreekt (Settings > Secrets and variables > Actions); "
                 "een nieuwe aflevering wordt met Piper ingesproken")
        else:
            check_elevenlabs(el)
            # Elke echte run zet het tegoed in het logboek (opvragen kost niets), zodat een sleutel
            # die het tegoed niet mag lezen opvalt vóór de volgende aflevering.
            left, why = eleven_credit()
            if left is None:
                warn(f"ElevenLabs-tegoed niet op te vragen ({why}); een nieuwe aflevering wordt "
                     "dan met Piper ingesproken")
            else:
                print(f"ElevenLabs-tegoed: nog {dots(left)} tekens deze maand")

    store = Path(args.store)
    audio_dir = store / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    items, new, failed = [], [], 0
    for path in paths:
        try:
            ep = parse_episode(path)
            meta, fresh = render_episode(ep, audio_dir, cfg, args.fake_tts, Path(args.voices),
                                         force=ep["id"] in force)
        except Exception as exc:   # oudere afleveringen blijven publiceerbaar
            annotate(f"{path.name}: {exc}")
            failed += 1
            continue
        if fresh:
            new.append(ep["id"])
        md, notes_html = load_shownotes(ep["id"], Path(args.shownotes))
        (audio_dir / f"{ep['id']}.chapters.json").write_text(json.dumps(
            {"version": "1.2.0", "chapters": [{"startTime": c["start"], "title": c["title"]}
                                              for c in meta["chapters"]]}, ensure_ascii=False),
            encoding="utf-8")
        items.append({"id": ep["id"], "date": ep["date"], "title": ep["title"],
                      "summary": ep["summary"], "period_start": ep["period_start"],
                      "period_end": ep["period_end"], "words": ep["words"],
                      "audio": f"audio/{ep['id']}.mp3?v={meta['hash']}",
                      "duration": meta["duration"], "bytes": meta["bytes"],
                      "chapters": meta["chapters"], "peaks": meta["peaks"],
                      "shownotes_md": md, "shownotes_html": notes_html})

    keep = {i["id"] for i in items} | {p.stem for p in paths}
    for f in audio_dir.iterdir():
        if f.name.split(".")[0] not in keep:
            f.unlink(); print(f"- verwijderd: {f.name}")

    items.sort(key=lambda i: i["date"], reverse=True)
    (store / "feed.json").write_text(json.dumps(
        {"generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
         "photo": cfg["photo"], "episodes": [{k: v for k, v in i.items() if k != "shownotes_md"}
                                             for i in items]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    (store / "feed.xml").write_text(rss(cfg, items), encoding="utf-8")
    (store / "new_episodes.txt").write_text("\n".join(new), encoding="utf-8")
    print(f"feed: {len(items)} afleveringen, nieuw: {', '.join(new) or 'geen'}")
    if dry_store:
        print(f"DROOG: {len(_dry_log)} verzoeken, samen {sum(_dry_log)} tekens; niets verstuurd, "
              "niets bewaard.")
        dry_store.cleanup()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
