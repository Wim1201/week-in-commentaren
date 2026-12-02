# De week in commentaren

Elke zondagochtend een podcast van ongeveer tien minuten: wat de hoofdredactionele commentaren van
NRC, de Volkskrant, Trouw en De Telegraaf de afgelopen week (zondag tot en met zaterdag) betoogden,
per thema naast elkaar gezet. Eén verteller (de gekloonde stem van Wim, via ElevenLabs), in eigen woorden;
bronnen staan in de shownotes. Een web-app met de foto van het Binnenhof, die je via Safari op het
beginscherm van je iPhone zet.

App: <https://wim1201.github.io/week-in-commentaren/> · Podcastfeed: <https://wim1201.github.io/week-in-commentaren/feed.xml>

## Werkwijze sinds 1 december 2026

Zoals het Wielerbulletin: de pc schrijft en pusht het script, GitHub maakt de audio en publiceert de app.
Sinds 2 december 2026 is de stem de eigen gekloonde ElevenLabs-stem "Wim"; daarvoor is het secret
`ELEVENLABS_API_KEY` nodig en het kost tegoed bij ElevenLabs (ongeveer 10.500 tekens per aflevering).
Piper staat als gratis reserve klaar (zie *De stem*) en neemt het vanzelf over als het ElevenLabs-tegoed te
laag is; je krijgt dan een melding.

| Wanneer | Wie | Wat |
|---|---|---|
| zondag 06:30 | Taakplanner-taak "De week in commentaren" → `scripts\weekelijks.bat` | Start Chrome als die niet draait, `weekinfo.py` zet `logs\opdracht.md` klaar (uit `scripts\weekly.md`), `claude --chrome -p` schrijft `episodes\<zondag>.md` en `shownotes\<zondag>.md`, `check_episode.py` controleert. Daarna commit het .bat-bestand die twee bestanden ("Aflevering <datum> via pc") en pusht naar `main`. Claude voert zelf geen git uit. Op de pc wordt geen mp3 meer gemaakt. |
| direct na de push | GitHub Action `publish.yml` | Leest de stemkeuze uit `podcast.json`, spreekt nieuwe of gewijzigde afleveringen in (ElevenLabs, stem "Wim"), plakt alles met ffmpeg aan elkaar, berekent hoofdstuktijden en golfvorm, schrijft `feed.json` en `feed.xml`, bewaart de audio op de branch `audio` en publiceert via GitHub Pages. Duurt een paar minuten. |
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
"engine": "elevenlabs",
"piper": { "voice": "nl_BE-nathalie-medium", "tempo": 1.08, "paragraph_pause": 0.35, "chapter_pause": 1.0 },
"elevenlabs": {
  "model": "eleven_v4",
  "voice_settings": { "stability": 0.5, "similarity_boost": 0.9 },
  "voices": { "A": { "name": "Wim", "id": "FtCf7mUsqtdPve1GUmYE", "role": "verteller" } },
  "credit_margin": 5000
}
```

- `"engine": "elevenlabs"` (nu): de eigen gekloonde stem "Wim" bij ElevenLabs, één verteller (stem A).
  Vereist het secret `ELEVENLABS_API_KEY` (zie *GitHub*) en de stem in *Mijn stemmen* bij ElevenLabs.
  `model` en `voice_settings` gaan met elk verzoek mee; wat niet in `voice_settings` staat, blijft de
  standaard van ElevenLabs. Elk thema gaat als één verzoek (of twee bij meer dan 2.400 tekens) naar
  `text-to-speech`, het enige eindpunt dat naast `stability` ook `similarity_boost` aanneemt. Weigert
  dat eindpunt, dan probeert het script `text-to-dialogue` (alleen `stability`) en staat er een
  waarschuwing bij de run. Aan het begin van de run vraagt het script ElevenLabs of de sleutel de stem
  kent (kost geen tegoed; de naam staat dan in het logboek). Ongeveer 10.500 tekens per aflevering.
- **Veiligheid bij ElevenLabs** (sinds 02-12-2026): vóór het inspreken vraagt het script op hoeveel tekens
  er deze maand nog over zijn (kost niets). Is dat minder dan het aantal tekens van de aflevering plus
  `credit_margin` (5.000), dan wordt de aflevering met Piper ingesproken en gewoon gepubliceerd, en krijg je
  de ntfy-melding "ElevenLabs-tegoed bijna op, aflevering met Piper ingesproken" (met het tegoed en wat er
  nodig was). Hetzelfde gebeurt als het tegoed niet op te vragen is (sleutel ontbreekt of is ongeldig,
  ElevenLabs onbereikbaar); de melding noemt dan de reden. Zo'n aflevering blijft de Piper-opname tot je hem
  met "opnieuw" opnieuw laat inspreken. De controle geldt ook voor "opnieuw". De Piper-stem staat daarom
  altijd klaar in de Actions-cache. Elke run zet het tegoed ook in het logboek van de stap "Maak audio"
  ("ElevenLabs-tegoed: nog … tekens deze maand"), ook als er niets wordt ingesproken.
- `"engine": "piper"` (reserve): de gratis computerstem Piper, in de GitHub Action zelf. Geen secrets
  nodig; de Action krijgt de ElevenLabs-sleutel dan niet eens mee. Terugzetten = alleen `engine` wijzigen
  en pushen. `voice` is `<taal>-<naam>-<kwaliteit>` uit <https://huggingface.co/rhasspy/piper-voices>
  (bijvoorbeeld `nl_NL-ronnie-medium` of `nl_NL-pim-medium`). `tempo`: hoger is rustiger. `paragraph_pause` en
  `chapter_pause`: seconden stilte tussen alinea's en tussen thema's. De Action downloadt de stem één keer
  (ongeveer 60 MB) en bewaart hem in de Actions-cache.

Een andere stem geldt alleen voor nieuwe of gewijzigde afleveringen; wat al is ingesproken blijft zoals het is.
Een bestaande aflevering toch opnieuw inspreken met de huidige stem: Actions → *Publiceer De week in
commentaren* → *Run workflow* → vul bij "opnieuw" de datum in (bijvoorbeeld `2026-11-29`). Dat kost bij
ElevenLabs opnieuw tegoed.

`build_episodes.py` en `publish.yml` lezen deze keuze; de Piper-code zelf (stem downloaden, laden, voorlezen)
staat in `scripts\maak_audio_lokaal.py` en wordt door `build_episodes.py` gebruikt.

Controleren zonder tegoed te gebruiken: `python scripts/build_episodes.py --dry-run` toont per verzoek het
adres (met de stem), het model, de `voice_settings` en het aantal tekens, verstuurt niets en schrijft niets
naar `store\`. Met `--dry-run --credit 3000` doet het script alsof er nog 3.000 tekens tegoed zijn, zodat je
de terugval naar Piper en de melding ziet (Piper draait dan niet echt). Zonder `--credit` en zonder sleutel
op de pc slaat de droge run de tegoedcontrole over.

Alle tekst wordt als UTF-8 gelezen en geschreven (`PYTHONUTF8` in `publish.yml`, `PYTHONIOENCODING` in
`weekelijks.bat`), zodat tekens als é, ë en ï in titels en shownotes goed blijven.

### Getest op 02-12-2026 (tegoedcontrole)

Alles op de pc, zonder tegoed te gebruiken; er is niets opnieuw ingesproken en niets naar GitHub gepusht.

- Droog, met elke netwerkverbinding geblokkeerd (`--dry-run --credit N`, aflevering 29-11, 10.482 tekens): bij
  40.000 en bij 15.482 tekens (precies genoeg) gaan de negen verzoeken naar ElevenLabs met de stem "Wim"; bij
  15.481 en 12.000 tekens wordt het Piper met de melding "ElevenLabs-tegoed bijna op, aflevering met Piper
  ingesproken (nog 12.000 tekens, nodig 10.482 plus 5.000 reserve)".
- Volledige run met een nagemaakt ElevenLabs en ntfy (geen internet) en echte Piper: bij 12.000 tekens gaat er
  geen enkel spraakverzoek naar ElevenLabs, spreekt Nathalie de aflevering in (10:27), staat hij in de feed en
  gaat de melding naar ntfy. Bij 40.000 tekens vraagt het script eerst het tegoed op en stuurt dan negen
  spraakverzoeken met `eleven_v4`, stability 0,5 en similarity_boost 0,9.
- De huidige afleveringen met een kopie van de audio-branch: beide "al ingesproken", geen enkel verzoek naar
  ElevenLabs. De eerstvolgende push spreekt dus niets opnieuw in.
- `--show-engine` geeft nu ook `piper_voice=nl_BE-nathalie-medium`; daarmee zet `publish.yml` de Piper-stem
  altijd klaar.
- Op GitHub, na de push (run 46886515541): geslaagd, Piper-stem klaargezet, stem "Wim" gevonden,
  "ElevenLabs-tegoed: nog 77.117 tekens deze maand", beide afleveringen "al ingesproken". De sleutel in het
  secret kan het tegoed dus opvragen.
- Nog niet in het echt gezien: de melding bij een echte terugval.

### Getest op 02-12-2026 (overstap naar de stem "Wim")

- De stem "Wim" (`FtCf7mUsqtdPve1GUmYE`, gekloond) staat in het ElevenLabs-account; het model `eleven_v4`
  bestaat.
- `build_episodes.py --show-engine` (de stap waarmee de Action de stem kiest) geeft `engine=elevenlabs`,
  `voice=Wim`, `model=eleven_v4`, `stability=0.5` en `similarity_boost=0.9`. De Piper-stappen in
  `publish.yml` worden dan overgeslagen.
- Droog op de pc, met elke netwerkaanroep geblokkeerd: `--dry-run` toont voor 29-11 negen verzoeken
  (10.482 tekens) en voor 15-11 acht (10.198 tekens), alle naar
  `text-to-speech/FtCf7mUsqtdPve1GUmYE` met `"model_id": "eleven_v4"` en
  `"voice_settings": {"stability": 0.5, "similarity_boost": 0.9}`. Niets verstuurd, niets bewaard.
- Zonder sleutel stopt het script met "Secret ELEVENLABS_API_KEY ontbreekt". `--force` met nep-audio
  spreekt alleen de genoemde aflevering opnieuw in. Met `"engine": "piper"` werkt de keuze als voorheen.
- Op GitHub, na het toevoegen van het secret: de run na de push (46876190766) vindt de stem ("stem A
  gevonden: Wim") en spreekt niets opnieuw in. De run met "opnieuw" = `2026-11-29` (46876368756) spreekt
  29-11 in met de stem "Wim": negen hoofdstukken, 11:30, alle verzoeken via `text-to-speech` (geen
  terugval, geen waarschuwingen), melding via ntfy verstuurd. 15-11 blijft de Piper-opname.
- Nog niet beoordeeld: hoe de stem klinkt (dat kan alleen op gehoor).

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
4. **Secret `ELEVENLABS_API_KEY`** (nodig sinds 02-12-2026): dezelfde sleutel als bij het Wielerbulletin.
   GitHub laat een bestaand secret niet meer zien, dus neem de sleutel uit je eigen bewaarplaats of maak bij
   ElevenLabs een nieuwe (Developers → API Keys). Toevoegen: open
   <https://github.com/Wim1201/week-in-commentaren/settings/secrets/actions/new>, naam `ELEVENLABS_API_KEY`,
   plak de sleutel, *Add secret*. Of vanuit deze map `gh secret set ELEVENLABS_API_KEY` (vraagt de sleutel,
   toont hem niet). Zonder dit secret, of met een sleutel die het tegoed niet mag opvragen (bij beperkte
   rechten: leesrecht op *User*), wordt een nieuwe aflevering met Piper ingesproken en krijg je een melding.
5. **Handmatig publiceren**: Actions → *Publiceer De week in commentaren* → *Run workflow*. Met een datum
   bij "opnieuw" wordt die aflevering opnieuw ingesproken met de huidige stem.
6. **Op de iPhone**: open de app-link in Safari → Deel-knop → *Zet op beginscherm*. De app heet daar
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

ElevenLabs: ongeveer 10.500 tekens tegoed per aflevering, dus rond 45.000 per maand. Actions en Pages zijn
gratis voor een publieke repository; de Claude-run gebruikt je Claude-abonnement. Met `"engine": "piper"`
kost de audio niets.

## Lokaal testen

```
pip install -r scripts/requirements.txt          (plus ffmpeg)
python scripts/check_episode.py 2026-11-29 --links
python scripts/build_episodes.py --dry-run                          (ElevenLabs: toont de verzoeken, verstuurt niets)
python scripts/build_episodes.py --store store --fake-tts           (zonder stem: alleen een toon)
python scripts/build_episodes.py --store store --voices voices      (zoals in de Action)
```

Let op: de laatste regel spreekt bij `"engine": "elevenlabs"` echt in en kost tegoed als de sleutel in
`ELEVENLABS_API_KEY` staat; zonder sleutel stopt hij met een foutmelding.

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
- 02-12-2026: overstap naar de eigen gekloonde ElevenLabs-stem "Wim" (`eleven_v4`, stability 0,5,
  similarity_boost 0,9), één verteller. `build_episodes.py` stuurt die instellingen mee en kreeg `--dry-run`
  en `--force`; `publish.yml` kreeg het veld "opnieuw". Piper blijft als reserve in `podcast.json` staan.
- 02-12-2026: tegoedcontrole vóór het inspreken bij ElevenLabs: bij minder dan de aflevering plus 5.000 tekens
  (of als het tegoed niet op te vragen is) wordt de aflevering met Piper ingesproken, gewoon gepubliceerd en
  volgt er een ntfy-melding. `build_episodes.py` kreeg `--credit` voor de droge test.
