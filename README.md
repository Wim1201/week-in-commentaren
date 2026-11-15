# De week in commentaren

Elke zondagochtend een podcast van ongeveer tien minuten: wat de hoofdredactionele commentaren van
NRC, de Volkskrant, Trouw en De Telegraaf de afgelopen week (zondag tot en met zaterdag) betoogden,
per thema naast elkaar gezet. Twee presentatoren, een vrouw (A) en een man (B), in eigen woorden;
bronnen staan in de shownotes. Opgezet naar het voorbeeld van het Wielerbulletin.

App: https://wim1201.github.io/week-in-commentaren/ · Podcastfeed: https://wim1201.github.io/week-in-commentaren/feed.xml

## Hoe het werkt

| Wanneer | Wie | Wat |
|---|---|---|
| zondag 06:30 | Windows Taakplanner → `scripts\weekelijks.bat` | Start Chrome als die niet draait, zet de weekopdracht klaar (`scripts/weekinfo.py` + `scripts/weekly.md`) en draait `claude --chrome -p`. Claude leest de commentaren in Chrome (jij bent daar ingelogd), schrijft `episodes/<datum>.md` en `shownotes/<datum>.md` en controleert ze met `scripts/check_episode.py`. Daarna commit en pusht het .bat-bestand. De pc moet aanstaan (de taak mag hem uit de slaapstand wekken) en jij moet ingelogd zijn. |
| direct na de push | GitHub Action `publish.yml` | Spreekt het script in met ElevenLabs (`eleven_v4`, twee stemmen), plakt alles met ffmpeg aan elkaar, schrijft `feed.json` en de podcastfeed `feed.xml` en publiceert via GitHub Pages. |
| daarna | ntfy (optioneel) | Melding op je telefoon dat de aflevering klaarstaat. |

Een eigen correctie kan altijd: pas het bestand in `episodes/` of `shownotes/` aan en push. Alleen een gewijzigd script wordt opnieuw ingesproken.
De audio staat op de aparte branch `audio` (laatste 26 afleveringen), zodat de gewone geschiedenis niet elke week megabytes groeit.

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
A: tekst van de presentatrice
B: tekst van de presentator

## <thema>            ← elk '## '-kopje wordt een hoofdstuk in de app
...
## Samenvatting
```

De stemmen staan in `podcast.json`: A = "Linda BB" (`XCOm4Hr4NoqIsKeVFU2y`), B = "Alexander" (`g5MYumTmZlFU9tYSmTp9`).
Een andere stem kiezen: pas de ID daar aan en push.

## Eenmalig instellen

1. **Repository** `Wim1201/week-in-commentaren` op GitHub, *public* (Pages is dan gratis), leeg (geen README).
2. **Secret** in GitHub → Settings → Secrets and variables → Actions → *New repository secret*:
   `ELEVENLABS_API_KEY` = je ElevenLabs-sleutel (Text to Speech-rechten). Typ hem alleen daar in.
3. **Stemmen** in ElevenLabs → Voices → bibliotheek: voeg "Linda BB" en "Alexander - Warm, Natural Dutch Narrator" toe aan *Mijn stemmen*.
4. **Pages**: Settings → Pages → Build and deployment → Source: **GitHub Actions**.
5. **Melding (optioneel)**: installeer de app *ntfy* op je iPhone, abonneer je op een zelfbedacht, moeilijk te raden onderwerp
   (bijvoorbeeld `wic-` plus wat willekeurige letters) en zet dat onderwerp als secret `NTFY_TOPIC` in GitHub.
   Wil je ook een melding als de zondagse run op de pc mislukt, zet hetzelfde onderwerp in een bestand `.ntfy_topic` in deze map.
6. **Op de iPhone**: open de app-link in Safari → Deel-knop → *Zet op beginscherm*. In een podcast-app kun je de feed-link toevoegen.

## Taakplanner (eenmalig)

Open de **Opdrachtprompt** en voer uit:

```
schtasks /Create /TN "De week in commentaren" /XML "C:\Users\Wim\week-in-commentaren\scripts\taakplanner.xml" /F
```

Testen: `schtasks /Run /TN "De week in commentaren"` en daarna `logs\taakplanner.log` bekijken.
Bestaat de aflevering van deze week al, dan doet de run alleen een controle (Chrome en Claude bereikbaar) en verandert niets.

## Kosten

Ongeveer 1.600 woorden ≈ 10.000 tekens per week, dus zo'n 40.000 tekens per maand bij ElevenLabs.
De Claude-run gebruikt je Claude-abonnement. GitHub Actions en Pages zijn gratis voor een publieke repository.

## Lokaal testen zonder ElevenLabs

```
pip install -r scripts/requirements.txt          (plus ffmpeg)
python scripts/check_episode.py 2026-11-15 --links
python scripts/build_episodes.py --store store --fake-tts
```

## Bestanden

| Pad | Inhoud |
|---|---|
| `episodes/` | Eén script per week (`<zondag>.md`) |
| `shownotes/` | Bronnen per aflevering: krant, titel, datum, link; ontbrekende en indirecte bronnen |
| `podcast.json` | Titel, beschrijving, stemmen, fotovermelding |
| `app/` | De PWA: `index.html`, `app.css`, `app.js`, `sw.js`, manifest, `img/` (hero, cover) en `icons/` |
| `scripts/weekly.md` | De vaste weekopdracht voor Claude |
| `scripts/weekinfo.py` | Bepaalt periode en bestandsnaam, zet `logs/opdracht.md` klaar |
| `scripts/weekelijks.bat`, `scripts/taakplanner.xml` | De zondagse run en de Taakplanner-taak |
| `scripts/check_episode.py` | Controle van formaat, lengte, stijl en bronlinks |
| `scripts/build_episodes.py` | Tekst → audio → `feed.json` en `feed.xml` |
| `scripts/make_images.py` | Maakt hero, cover en iconen uit de Wikimedia-foto |
| `.github/workflows/publish.yml` | Bouwt en publiceert bij elke push |
| `docs/` | Verslagen |

## Foto

"Binnenhof, Den Haag 2019" door Frans Berkelaar, [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/),
via [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Binnenhof,_Den_Haag_2019.jpg). Uitgesneden, donkerder gemaakt en voorzien van titel.
