# Weekopdracht: De week in commentaren

Je maakt de wekelijkse aflevering van de Nederlandstalige podcast "De week in commentaren" in de map
`C:\Users\Wim\week-in-commentaren`. Bovenaan deze opdracht staan (ingevuld door `scripts/weekinfo.py`):
de behandelde periode, de bestandsnaam van de aflevering en de modus (MAKEN of CONTROLE).
Gebruik Claude in Chrome voor de kranten: Wim is daar zelf ingelogd. Log nergens in, accepteer geen
cookies (kies "weigeren"/"Alles afwijzen" waar dat kan) en neem geen abonnement.

## Modus CONTROLE (de aflevering bestaat al)

Doe alleen een korte proef van de keten: open in Chrome https://www.nrc.nl/rubriek/commentaar/ en
noteer de titel van het nieuwste commentaar. Schrijf in `logs/laatste_run.txt` de datum, "CONTROLE",
of Chrome bereikbaar was en die titel. Verander niets aan `episodes/` of `shownotes/`. Stop daarna.

## Modus MAKEN

### 1. Bronnen verzamelen (alleen hoofdredactionele commentaren)

Alleen het commentaar van de krant zelf. Geen columns, ingezonden opinies, lezersbrieven of
nieuwsanalyses. Controleer bij elk stuk dat het echt het standpunt van de krant is:

| Krant | Waar | Herkenning |
|---|---|---|
| NRC | https://www.nrc.nl/rubriek/commentaar/ | kop "Commentaar", tekst "Dit is het dagelijkse commentaar van NRC" |
| de Volkskrant | geen rubriekspagina; zoek in https://www.volkskrant.nl/columns-opinie/ en /opinie/ | label "Commentaar" en de zin "In het Volkskrant Commentaar wordt het standpunt van de krant verwoord"; ondertekend door een commentator |
| Trouw | https://www.trouw.nl/dossier/commentaar/ | label "Commentaar", auteur "Redactie Trouw", zin "Het commentaar is de mening van Trouw" |
| De Telegraaf | https://www.telegraaf.nl/opinie/ (titels beginnen met "Hoofdredactie:") | label "Hoofdredactioneel commentaar"; staat achter een betaalmuur |

Werkwijze per krant:
- Zoek alle commentaren met een publicatiedatum binnen de periode (zondag tot en met zaterdag).
  Gebruik de datum die op de artikelpagina staat ("Gepubliceerd op ..."). Een stuk dat zaterdagavond
  na de periode online komt, hoort bij de volgende week.
- Open elk artikel. Noteer titel (exact zoals op de pagina), datum, oorspronkelijke URL, en vat de
  inhoud in eigen woorden samen: wat betoogt de krant, met welke argumenten.
- Handige werkwijze in Chrome: haal de pagina op met `fetch` in de pagina zelf, zet de alinea's in
  `document.body` en lees ze met `get_page_text` (dat geeft de volledige tekst).
- Kun je een artikel niet lezen (betaalmuur, fout), dan vat je het NIET samen. Verzin nooit een
  standpunt op basis van alleen een kop. Zet het in de shownotes onder "Ontbrekende en indirecte bronnen".
- De Telegraaf: Wim heeft geen abonnement. Controleer of het commentaar leesbaar is; zo niet, meld
  De Telegraaf als ontbrekende bron, met alleen titels, datums en links (gecontroleerd in Chrome).
- Gebruik je toch een indirecte bron (bijvoorbeeld een samenvatting elders), zeg dat in het script
  en in de shownotes er duidelijk bij, met link.

### 2. Script schrijven: `episodes/<ID>.md`

Formaat (precies zo; één verteller, Wim, in gewone alinea's zonder sprekerlabels):

```
---
title: <korte titel met de twee of drie hoofdthema's>
date: <ID>
period_start: <JJJJ-MM-DD>
period_end: <JJJJ-MM-DD>
summary: <één of twee zinnen>
---

## Opening

<alinea>

<alinea>

## <Thema>

<alinea>

## Samenvatting

<alinea>
```

Inhoud en stijl:
- Een rustig, toegankelijk overzicht, voorgelezen door één verteller (een man: de gekloonde stem van Wim), als een
  zakelijk radiobulletin in de ik-loze vorm: geen "we", geen gesprek, geen wedervragen. Ongeveer tien minuten:
  1.400 tot 1.600 woorden gesproken tekst. Bij te weinig betrouwbare informatie: korter, geen opvulling.
- Begin met de behandelde periode ("... van zondag ... tot en met zaterdag ..."). Noem in de opening
  welke kranten er zijn en welke ontbreken. Eindig met "## Samenvatting": kort, per thema.
- Groepeer per thema, niet per krant. Per thema: wat betoogt elke krant, met welke argumenten, en waar
  zitten de overeenkomsten en verschillen.
- Alles in eigen woorden. Citeer zo min mogelijk; als het moet: korter dan vijftien woorden en hooguit
  één citaat per bron.
- Geen marketingtaal, geen uitroeptekens. Getallen en datums voluit in woorden ("zeventien en een half
  miljard", "zondag acht november"). Partijnamen als D66 en JA21 mogen zo blijven.

### 3. Shownotes: `shownotes/<ID>.md`

Neem de vorige shownotes in `shownotes/` als voorbeeld. Per krant een kopje met hoe de krant het
commentaar noemt, daaronder per commentaar: **titel** — datum — oorspronkelijke URL. Daarna altijd
een sectie `## Ontbrekende en indirecte bronnen` (ook als die leeg is: "geen") en een sectie
`## Over deze aflevering` met de regel `- Stem: ElevenLabs, de gekloonde stem van Wim.` en de
fotovermelding (overnemen uit de vorige shownotes).
Geen vierkante haken in het script: de stem leest tekst tussen [ en ] niet voor maar voert die uit als aanwijzing.

### 4. Controleren

Draai `python scripts/check_episode.py <ID> --links` en los elke FOUT op tot de uitvoer "OK" is.
Controleer telegraaf.nl-links in Chrome (die site blokkeert scripts). Controleer nogmaals per
commentaar dat titel en datum in de shownotes kloppen met de artikelpagina.

### 5. Afronden

Schrijf in `logs/laatste_run.txt`: de datum, "MAKEN", per krant het aantal gevonden commentaren,
de ontbrekende bronnen en het woordenaantal. Voer zelf geen git uit (geen commit, geen push): het .bat-bestand commit en pusht de aflevering en de
shownotes daarna naar GitHub, en GitHub maakt de audio en zet de aflevering in de app.
