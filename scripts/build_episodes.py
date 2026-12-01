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
     Gewone alinea's (zonder 'A:'/'B:') zijn van de verteller (stem A),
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
TURN_PAUSE = 0.30       # ElevenLabs: seconden stilte tussen twee beurten (alleen bij losse beurten)
CHAPTER_PAUSE = 0.9     # ElevenLabs: seconden stilte tussen thema's (Piper: zie podcast.json)
ENGINES = ("piper", "elevenlabs")
DIALOGUE_CHUNK = 2400   # max. tekens per text-to-dialogue-verzoek
SAMPLE_RATE = 44100
PEAK_COUNT = 240
SPEAKER_RE = re.compile(r"^\s*([AB])\s*:\s*(.*)$")


def annotate(message: str) -> None:
    print(f"! {message}", file=sys.stderr)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::error::{message}")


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


def _post(url: str, payload: dict, out: Path) -> str:
    import requests
    headers = {"xi-api-key": os.environ["ELEVENLABS_API_KEY"],
               "Content-Type": "application/json", "Accept": "audio/mpeg"}
    last = ""
    for attempt in range(4):
        r = requests.post(url, params={"output_format": "mp3_44100_128"},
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


def tts_dialogue(turns: list[dict], voices: dict, model: str, out: Path) -> str:
    """Whole stretch of conversation in one request: natural turn-taking."""
    payload = {"inputs": [{"text": t["text"], "voice_id": voices[t["speaker"]]} for t in turns],
               "model_id": model, "language_code": "nl",
               "settings": {"stability": 0.55}}
    return _post(f"{API_BASE}/text-to-dialogue", payload, out)


def tts_single(text: str, voice: str, model: str, out: Path) -> str:
    payload = {"text": text, "model_id": model, "language_code": "nl",
               "voice_settings": {"stability": 0.55, "similarity_boost": 0.8,
                                  "style": 0.15, "use_speaker_boost": True, "speed": 1.0}}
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


def render_chapter(ch: dict, idx: int, work: Path, voices: dict, model: str, fake: bool) -> Path:
    out = work / f"ch{idx:02d}.mp3"
    parts: list[Path] = []
    if fake:
        gap = silence(TURN_PAUSE, work / "turnpause.mp3")
        for k, t in enumerate(ch["turns"]):
            p = work / f"ch{idx:02d}_t{k:03d}.mp3"
            tts_fake(max(1.5, len(t["text"].split()) / 2.6), 210 if t["speaker"] == "A" else 120, p)
            parts += [p, gap]
        concat(parts[:-1], out, work)
        return out

    for c, turns in enumerate(chunk_turns(ch["turns"])):
        p = work / f"ch{idx:02d}_d{c:02d}.mp3"
        err = tts_dialogue(turns, voices, model, p)
        if not err:
            parts.append(p)
            continue
        # Fallback: each turn separately with text-to-speech, short pause in between.
        print(f"  ! text-to-dialogue lukte niet ({err}); per beurt verder", file=sys.stderr)
        gap = silence(TURN_PAUSE, work / "turnpause.mp3")
        for k, t in enumerate(turns):
            q = work / f"ch{idx:02d}_d{c:02d}_t{k:03d}.mp3"
            err2 = tts_single(t["text"], voices[t["speaker"]], model, q)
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
                   voices_dir: Path) -> tuple[dict, bool]:
    mp3, meta_path = audio_dir / f"{ep['id']}.mp3", audio_dir / f"{ep['id']}.json"
    if mp3.exists() and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("hash") == ep["hash"]:
            print(f"= {ep['id']}: al ingesproken")
            return meta, False

    engine = "fake" if fake else engine_of(cfg)
    chapter_pause, settings = CHAPTER_PAUSE, {}
    eleven = cfg.get("elevenlabs") or cfg           # oude vorm: "voices" en "model" bovenaan
    voices = {k: v["id"] for k, v in (eleven.get("voices") or {}).items()}
    model = os.environ.get("ELEVENLABS_MODEL") or eleven.get("model", "eleven_v4")
    if engine == "piper":
        settings = piper_settings(cfg)
        chapter_pause = settings["thema_pauze"]
        model = "piper:" + settings["stemmen"]["A"]
    print(f"+ {ep['id']}: {len(ep['chapters'])} thema's, {ep['words']} woorden ({engine})")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        gap = silence(chapter_pause, work / "chapterpause.mp3")
        gap_len = duration_of(gap)
        parts, starts, t = [], [], 0.0
        for i, ch in enumerate(ep["chapters"]):
            if i:
                parts.append(gap); t += gap_len
            if engine == "piper":
                p = render_chapter_piper(ch, i, work, settings, voices_dir)
            else:
                p = render_chapter(ch, i, work, voices, model, fake)
            starts.append(round(t, 2)); parts.append(p)
            d = duration_of(p); t += d
            print(f"  - {ch['title']}: {d:.1f} s")
        concat(parts, mp3, work, final=True)

    meta = {"hash": ep["hash"], "duration": round(duration_of(mp3), 2),
            "bytes": mp3.stat().st_size,
            "chapters": [{"title": c["title"], "start": s} for c, s in zip(ep["chapters"], starts)],
            "peaks": waveform_peaks(mp3), "model": "fake" if fake else model,
            "rendered": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", default=str(ROOT / "episodes"))
    ap.add_argument("--shownotes", default=str(ROOT / "shownotes"))
    ap.add_argument("--store", default="store", help="blijvende audio-opslag (branch 'audio')")
    ap.add_argument("--fake-tts", action="store_true")
    ap.add_argument("--voices", default=str(ROOT / "voices"), help="map met Piper-stemmen")
    ap.add_argument("--show-engine", action="store_true",
                    help="druk alleen de stemkeuze af (engine=... en voice=...), voor de workflow")
    args = ap.parse_args()

    # Namen met accenten mogen nooit stuklopen op een console die geen UTF-8 is (Windows).
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    cfg = json.loads((ROOT / "podcast.json").read_text(encoding="utf-8"))
    try:
        engine = engine_of(cfg)
    except ValueError as exc:
        annotate(str(exc))
        return 1
    if args.show_engine:
        print(f"engine={engine}")
        print(f"voice={piper_settings(cfg)['stemmen']['A'] if engine == 'piper' else ''}")
        return 0
    if not args.fake_tts and engine == "elevenlabs" and not os.environ.get("ELEVENLABS_API_KEY", "").strip():
        annotate("Secret ELEVENLABS_API_KEY ontbreekt (Settings > Secrets and variables > Actions)")
        return 1

    store = Path(args.store)
    audio_dir = store / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    paths = sorted(Path(args.episodes).glob("*.md"), reverse=True)[:KEEP_EPISODES]

    items, new, failed = [], [], 0
    for path in paths:
        try:
            ep = parse_episode(path)
            meta, fresh = render_episode(ep, audio_dir, cfg, args.fake_tts, Path(args.voices))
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
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
