# De week in commentaren

Elke zondagochtend een podcast van ongeveer tien minuten: wat de hoofdredactionele commentaren van
NRC, de Volkskrant, Trouw en De Telegraaf de afgelopen week (zondag tot en met zaterdag) betoogden,
per thema naast elkaar gezet. Eén verteller (Nathalie, computerstem Piper), in eigen woorden;
bronnen staan in de shownotes. Een web-app met de foto van het Binnenhof, die je via Safari op het
beginscherm van je iPhone zet.

App: <https://wim1201.github.io/week-in-commentaren/> · Podcastfeed: <https://wim1201.github.io/week-in-commentaren/feed.xml>

## Werkwijze sinds 1 december 2026

Zoals het Wielerbulletin: de pc schrijft en pusht het script, GitHub maakt de audio en publiceert de app.
Voor de audio zijn geen accounts, sleutels of tegoed nodig.

| Wanneer | Wie | Wat |
|---|---|---|
| zondag 06:30 | Taakplanner-taak "De week in commentaren" → `scripts\weekelijks.bat` | Start Chrome als die niet draait, `weekinfo.py` zet `logs\opdracht.md` klaar (uit `scripts\weekly.md`), `claude --chrome -p` schrijft `episodes\<zondag>.md` en `shownotes\<zondag>.md`, `check_episode.py` controleert. Daarna commit het .bat-bestand die twee bestanden ("Aflevering <datum> via pc") en pusht naar `main`. Claude voert zelf geen git uit. Op de pc wordt geen mp3 meer gemaakt. |
| direct na de push | GitHub Action `publish.yml` | Leest de stemkeuze uit `podcast.json`, spreekt nieuwe of gewijzigde afleveringen in (Piper), plakt alles met ffmpeg aan elkaar, berekent hoofdstuktijden en golfvorm, schrijft `feed.json` en `feed.xml`, bewaart de audio op de branch `audio` en publiceert via GitHub Pages. Duurt een paar minuten. |
| aan het eind van die run | ntfy | Melding "De week in commentaren staat in de app" met de titel van de aflevering; tik erop om de app te openen. Alleen als er echt een nieuwe aflevering is ingesproken. |

Belangrijk:

- **De map op de pc moet op de branch `main` staan.** `weekelijks.bat` pusht alleen vanaf `main`; op een
  andere branch pusht het niets, schrijft het "NIET OP MAIN" in `logs\taakplanner.log` en stuurt het de
  melding "run mislukt".
- Het .bat-bestand commit alleen `episodes\<zondag>.md` en `shownotes\<zondag>.md`. Andere wijzigingen in de
  map blijven staan tot je ze zelf commit.
- Bestaat de aflevering van deze week al, dan doet Claude alleen een controle (Chrome en Claude bereikbaar).
  Staat die aflevering nog niet op GitHub, dan wordt hij alsnog gecommit en gepusht.
- Een eigen correctie kan altijd: pas het bestand in `episodes\` of `shownotes\` aan, commit en push. Alleen
  een gewijzigd script wordt opnieuw ingesproken; gewijzigde shownotes komen zonder nieuwe audio in de app.
- De audio staat op de aparte branch `audio` (laatste 26 afleveringen, telkens overschreven), zodat de
  gewone geschiedenis niet elke week megabytes groeit.
- Logboeken op de pc: `logs\taakplanner.log` (kort) en `logs\claude-<datum_tijd>.log` (uitvoer van Claude).
  Mislukt de run op de pc, dan komt er een ntfy-melding "run mislukt" (onderwerp in `.ntfy_topic`).
  Mislukt de run op GitHub, dan stuurt GitHub een e-mail; de runs staan onder Actions →
  *Publiceer De week in commentaren*.
- Claude draait op het Claude-abonnement (geen API-sleutel). De pc moet aan staan en jij moet ingelogd zijn
  (taak: "alleen interactief"). Aanmelden: gebruikersvariabele `CLAUDE_CODE_OAUTH_TOKEN` (abonnementstoken,
  sinds 29-11-2026, ongeveer een jaar geldig). Vernieuwen en hulpscripts: zie de README van het Wielerbulletin.

### De stem

De stemkeuze staat op één plek, in `podcast.json`:

```json
"engine": "piper",
"piper": { "voice": "nl_BE-nathalie-medium", "tempo": 1.08, "paragraph_pause": 0.35, "chapter_pause": 1.0 },
"elevenlabs": { "model": "eleven_v4", "voices": { "A": { ... "Linda BB" ... }, "B": { ... "Alexander" ... } } }
```

- `"engine": "piper"` (nu): de gratis computerstem Piper, in de GitHub Action zelf. Geen secrets nodig.
  Eén verteller: `voice` is `<taal>-<naam>-<kwaliteit>` uit <https://huggingface.co/rhasspy/piper-voices>
  (bijvoorbeeld `nl_NL-ronnie-medium` of `nl_NL-pim-medium`). `tempo`: hoger is rustiger. `paragraph_pause` en
  `chapter_pause`: seconden stilte tussen alinea's en tussen thema's. De Action downloadt de stem één keer
  (ongeveer 60 MB) en bewaart hem in de Actions-cache.
- `"engine": "elevenlabs"`: ElevenLabs met de stemmen onder `elevenlabs`. Vereist het secret
  `ELEVENLABS_API_KEY` (GitHub → Settings → Secrets and variables → Actions) en de twee stemmen in *Mijn
  stemmen* bij ElevenLabs. Ongeveer 10.000 tekens per aflevering. Bij "piper" krijgt de Action die sleutel
  niet eens mee.

Een andere stem geldt alleen voor nieuwe of gewijzigde afleveringen; wat al is ingesproken blijft zoals het is.
`build_episodes.py` en `publish.yml` lezen deze keuze; de Piper-code zelf (stem downloaden, laden, voorlezen)
staat in `scripts\maak_audio_lokaal.py` en wordt door `build_episodes.py` gebruikt.

Alle tekst wordt als UTF-8 gelezen en geschreven (`PYTHONUTF8` in `publish.yml`, `PYTHONIOENCODING` in
`weekelijks.bat`), zodat tekens als é, ë en ï in titels en shownotes goed blijven.

### Getest op 01-12-2026

- Proef op de pc: `build_episodes.py --store store --voices voices` spreekt beide afleveringen in met Piper;
  `feed.json` en `feed.xml` kloppen.
- `publish.yml` na de eerste push (run 46644609765): geslaagd in 2 minuten. Stem gedownload en in de cache gezet,
  29-11 (10:27, negen hoofdstukken) en 15-11 (10:50, zeven hoofdstukken) ingesproken met `nl_BE-nathalie-medium`,
  melding via ntfy verstuurd.
- De app toont "Aflevering van zondag 29 november 2026" met de Binnenhof-foto, audio, hoofdstukken met tijden en
  de shownotes met links; 15 november staat onder "Eerdere afleveringen" en speelt af. Oekraïne en Israël
  staan er goed in. Manifest (naam "Commentaren", standalone), `apple-touch-icon` (180×180) en de iconen van
  192 en 512 pixels laden.
- Het pushdeel van `weekelijks.bat` in een wegwerpmap: op `main` worden alleen de aflevering en de shownotes
  gecommit en gepusht; een tweede keer "niets te pushen"; op een andere branch "NIET OP MAIN" en geen push.
- Nog niet in het echt gezien: de eerste zondagse run met push door de Taakplanner (6 december 2026, 06:30) en
  "Zet op beginscherm" op de iPhone zelf.

## Scriptformaat

```
---
title: Belastingplan, Rode Lijn en Oekraïne
date: 2026-11-15            # zondag van verschijnen = bestandsnaam
period_start: 2026-11-08
period_end: 2026-11-14
summary: Eén of twee zinnen.
---

## Opening
gewone alinea's, zonder sprekerlabels (één verteller)

## <thema>            ← elk '## '-kopje wordt een hoofdstuk in de app
...
## Samenvatting
```

## GitHub (eenmalig, gedaan op 01-12-2026)

1. **Repository** `Wim1201/week-in-commentaren`, publiek (GitHub Pages is dan gratis).
2. **Pages**: Settings → Pages → *Build and deployment* → Source: **GitHub Actions**.
3. **Secret `NTFY_TOPIC`** (Settings → Secrets and variables → Actions): het ntfy-onderwerp uit `.ntfy_topic`,
   voor de melding aan het eind van de run. Opnieuw zetten kan vanuit deze map met
   `gh secret set NTFY_TOPIC < .ntfy_topic`. Zonder dit secret werkt alles, alleen zonder melding.
4. **Handmatig publiceren**: Actions → *Publiceer De week in commentaren* → *Run workflow*.
5. **Op de iPhone**: open de app-link in Safari → Deel-knop → *Zet op beginscherm*. De app heet daar
   "Commentaren". In een podcast-app kun je de feed-link toevoegen. Voor de meldingen: de app *ntfy* met
   het onderwerp uit `.ntfy_topic`.

`.ntfy_topic`, `logs\`, `audio\`, `voices\` en `store\` staan in `.gitignore` en komen niet op GitHub.

## Taakplanner (eenmalig, bestaat al)

De taak roept `scripts\weekelijks.bat` aan en hoeft niet opnieuw te worden aangemaakt. Zo nodig, in de
**Opdrachtprompt**:

```
schtasks /Create /TN "De week in commentaren" /XML "C:\Users\Wim\week-in-commentaren\scripts\taakplanner.xml" /F
```

Testen: `schtasks /Run /TN "De week in commentaren"` en daarna `logs\taakplanner.log` bekijken.

## Kosten

Geen. Piper draait in de GitHub Action; Actions en Pages zijn gratis voor een publieke repository.
De Claude-run gebruikt je Claude-abonnement.

## Lokaal testen

```
pip install -r scripts/requirements.txt          (plus ffmpeg)
python scripts/check_episode.py 2026-11-29 --links
python scripts/build_episodes.py --store store --voices voices      (met Piper, zoals in de Action)
python scripts/build_episodes.py --store store --fake-tts           (zonder stem: alleen een toon)
```

Het resultaat staat in `store\` (staat in `.gitignore`): `store\audio\<datum>.mp3`, `feed.json` en `feed.xml`.

Een losse mp3 op de pc, zonder GitHub (zoals tussen 15 en 29 november): `python scripts\maak_audio_lokaal.py
<datum> --geen-melding` schrijft `audio\<datum>.mp3`; zonder `--geen-melding` gaat hij ook naar iCloud Drive
en als ntfy-bijlage naar de telefoon. De zondagse run doet dit niet meer.

## Bestanden

| Pad | Inhoud |
|---|---|
| `episodes/` | Eén script per week (`<zondag>.md`) |
| `shownotes/` | Bronnen per aflevering: krant, titel, datum, link; ontbrekende en indirecte bronnen |
| `podcast.json` | Titel, beschrijving, stemkeuze (`engine`, `piper`, `elevenlabs`), fotovermelding |
| `app/` | De PWA: `index.html`, `app.css`, `app.js`, `sw.js`, manifest, `img/` (hero, cover) en `icons/` |
| `scripts/weekly.md` | De vaste weekopdracht voor Claude |
| `scripts/weekinfo.py` | Bepaalt periode en bestandsnaam, zet `logs/opdracht.md` klaar |
| `scripts/weekelijks.bat`, `scripts/taakplanner.xml` | De zondagse run (schrijven, controleren, pushen) en de Taakplanner-taak |
| `scripts/check_episode.py` | Controle van formaat, lengte, stijl en bronlinks |
| `scripts/build_episodes.py` | Tekst → audio → `feed.json` en `feed.xml`; draait in `publish.yml` |
| `scripts/maak_audio_lokaal.py` | De Piper-code (ook gebruikt door `build_episodes.py`); los te draaien voor een mp3 op de pc |
| `scripts/make_images.py` | Maakt hero, cover en iconen uit de Wikimedia-foto |
| `.github/workflows/publish.yml` | Maakt de audio en publiceert bij elke push naar `main` |

## Foto

"Binnenhof, Den Haag 2019" door Frans Berkelaar, [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/),
via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Binnenhof,_Den_Haag_2019.jpg). Uitgesneden, donkerder gemaakt en voorzien van titel.

## Geschiedenis

- 15-11-2026: eerste opzet met ElevenLabs (twee stemmen) in `publish.yml`; de repository is toen niet op
  GitHub gezet. Kort daarna: alles op de pc, één verteller, audio met Piper (`maak_audio_lokaal.py`), mp3 via
  ntfy en iCloud Drive naar de telefoon.
- 29-11-2026: eerste run via de Taakplanner geslaagd (`episodes\2026-11-29.md`, 1606 woorden).
- 01-12-2026: naar GitHub en de app; audio met Piper in de Action, stemkeuze in `podcast.json`. De afleveringen
  van 15-11 en 29-11 zijn gepusht.
