# CLAUDE.md: Trikot-Tracker

Übergabe aus einem Chat mit Claude (claude.ai), Stand 01.10.2026. Diese Datei beschreibt Ziel,
Aufbau, getroffene Entscheidungen und offene Punkte. Bitte bei größeren Änderungen aktuell halten.

## Kommunikation mit dem Nutzer

- Deutsch, locker, direkt
- **Niemals Gedankenstriche (—) in Sätzen**, auch nicht in Push-Texten, README oder TREFFER.md.
  Bindestriche in Wörtern ("Rekord-Sieger") sind okay
- Wenn "Stichpunkte" gewünscht: prägnant, ohne Punkt am Ende, viel Inhalt in kurzer Form
- Bei Unklarheiten oder fehlenden wichtigen Infos nachfragen
- Eigene Aussagen kritisch prüfen, Unsicherheiten offen benennen

## Bei jeder neuen Anfrage zuerst (Wunsch des Nutzers, 05.10.2026)

1. `git pull` und `git -C daten pull` (Daten-Zweig, lokal als Unterordner `daten/` eingehängt; fehlt er:
   `git fetch origin daten && git worktree add --track -b daten daten origin/daten`), dann **`daten/FEHLER.md`**
   lesen (Fehler-Log der Runs, zusammengefasst je Quelle und Meldung, 30 Tage) und neue oder gehäufte Probleme
   kurz analysieren und ansprechen. Der Nutzer will keine Alarm-Pushes, sondern dass Claude das Log selbst prüft
   (das Dashboard zeigt nur einen Hinweis, wenn Runs ausbleiben)
2. `gh issue list --label flag --state all` auf neue Meldungen prüfen, Muster in Regeln übersetzen
3. `daten/FUNDGRUBE.md` überfliegen: Die Fundgrube läuft seit 05.10.2026 **automatisch** wöchentlich im
   Gesamt-Run (`fundgrube()`): FYJ-only-Shops mit Treffern, System erkannt (`detect_platform`), Anteil
   FYJ-Nachbauten (`FYJ_DOMAIN_STATS`), Empfehlung bei bekanntem System und < 15 % Nachbauten, eine Push
   pro Woche. Nutzer tippt im Dashboard (Bereich Fundgrube) auf "Aufnehmen" → Issue Label `shop` →
   `add_shops_from_issues()` trägt den Shop im nächsten Gesamt-Run in `daten/shops_fundgrube.yaml` ein (schnellcheck:
   nein; `speicher.load_shops()` führt sie mit shops.yaml zusammen)
   und schließt das Issue. Bewusst nur über FYJ: Einträge mit `plattform: aus` (z. B. footballshirtvintage.fr).
   Ganz gesperrt (auch nicht über FYJ): `sperren: ja` (The Football Market)
   Seit 02.11.2026 vergleicht die Fundgrube außerdem die FYJ-Händlerliste (`/api/retailers`) mit der Vorwoche
   (`status.json` → `fyj_haendler`): Abschnitt "Händlerliste von FindYourJersey" in FUNDGRUBE.md mit neuen und
   verschwundenen Händlern (30 Tage) und wie sie bei uns laufen. Neue Händler prüfen (Land per `/meta.json`, System)

## Ziel

Automatische Suche nach Vintage-Fußballtrikots der Lieblingsspieler des Nutzers in **XL oder XXL**
(L ausdrücklich nicht) bei vielen Online-Shops, mit Push-Benachrichtigung bei neuen Treffern.
**Thiago (Alcântara) ist absolute Priorität #1.** Gesucht werden primär Trikots mit
Spielerbeflockung, für Thiago zusätzlich bestimmte Trikots (siehe `sondertrikots` in
`watchlist.yaml`), und zwar **nur mit Thiago-Flock oder ganz ohne Flock**, weil der Nutzer
Thiago nachbeflocken lassen will (Messi-Barça 12/13 ist also kein Treffer).
Grundhaltung des Nutzers: alles in sinnvollem Rahmen, Kompromiss aus "Neues sofort sehen" und
wenig Last auf den Shops; lieber langsam und nachts als Sperren riskieren. Später sollen eventuell seltene unbeflockte
Einzeltrikots zum Nachbeflocken dazukommen, das sagt der Nutzer gesondert an.

## Aufbau

| Datei | Zweck |
|---|---|
| `tracker.py` + `trikot/` | Einstieg `tracker.py`, Code seit 05.10.2026 im Paket `trikot/` (vorher eine Datei mit 2.200 Zeilen): `basis` (Konstanten, Text), `speicher` (Pfade, Laden/Speichern), `abgleich` (Matcher), `netz` (HTTP), `quellen/` (shopify, woo, wix, suchseiten = CFS/IdoSell/html/PrestaShop/SmartWeb, fyj, `run_shop`), `zustand`, `pruefung`, `preise`, `rhythmus`, `melden`, `issues`, `berichte`, `lauf` (main). `tracker.py` stellt alle Namen weiter unter `tracker.*` bereit (Tests); Tests, die etwas umbiegen, müssen das echte Modul treffen (z. B. `trikot.speicher.ERROR_LOG`) |
| `watchlist.yaml` | Spieler mit Suchbegriffen, Ausschlüssen, Vereinsfilter; Sondertrikots; Größen; Produktausschlüsse |
| `shops.yaml` | direkt abgefragte Shops mit `plattform` (auto, cfs, idosell, smartweb, prestashop, html, wix, lightspeed, fyj, aus), optional `schnellcheck: nein` |
| `.github/workflows/tracker.yml` | **Hauptauslöser cron-job.org** (seit 04.10.2026, `workflow_dispatch`): Gesamt-Run 5:30, Schnell-Run 9:45/15:45/21:45, Drop-Run `5-59/15 9-23` (deutsche Zeit, bewusst versetzt zu :45). GitHub-Zeitpläne nur Rückfall mit `--rueckfall` (überspringt, wenn Gesamt-Run < 20 h bzw. Schnell-Run < 5,5 h her): `30 5`, `15 9,15,21` UTC. Am 04.10.2026 startete ein Rückfall-Schnell-Run 4 h verspätet, lief trotz 4-h-Sperre, 63 Min. mit vielen 429 und verdrängte drei Drop-Runs (deshalb 5,5 h und spätere Zeiten, auch im Winter nach den cron-job.org-Runs). **GitHub-Concurrency hält nur einen wartenden Run**, ein weiterer Start verdrängt ihn (`cancelled`). Deshalb Startzeiten entzerrt und kein Drop-Rückfall |
| Zweig **`daten`** (seit 05.10.2026) | alles, was Runs schreiben, getrennt vom Code: `state/seen.json` (bekannte Treffer, Schlüssel = kanonische URL), `state/status.json` (Plattformen, Quellen, Läufe, Flags, Alarme, Radar), `state/fehlerlog.json` + `FEHLER.md`, `state/postausgang.json`, `treffer.json` (Dashboard), `TREFFER.md`, `FUNDGRUBE.md`, `shops_fundgrube.yaml`. Im Workflow und lokal als Unterordner `daten/` ausgecheckt (`TRIKOT_DATEN` überschreibt den Pfad). Der Gesamt-Run fasst den Zweig täglich zu **einem** Commit zusammen (orphan + force push), die anderen Runs committen normal. Grund: Rebase-Konflikt am 04.10.2026 (Run-Ergebnis verloren) und wachsende Repo-Größe |
| Ablauf `tracker.yml` | Code-Zweig (`ref: github.ref_name`) + Daten-Zweig holen, Tests, Run, **Ergebnisse speichern**, dann **Pushes senden** (`--mode senden`, Postausgang) und **Versand speichern**, danach Schritt **Dashboard anstoßen** (`gh workflow run dashboard.yml`, seit 06.10.2026 entkoppelt: der Pages-Job hing über 1 Std. in "waiting" und blockierte über die Concurrency alle Runs). Eingaben zum Testen: `zweig` (z. B. `daten-test`) und `stumm` (Probelauf: `--dry-run`, keine Pushes, keine Issues schließen, kein Dashboard). Test eines Umbaus: `gh workflow run tracker.yml --ref <zweig> -f mode=full -f zweig=daten-test -f stumm=true` |
| `.github/workflows/dashboard.yml` | GitHub Pages über Actions (seit 05.10.2026, vorher main/docs): `docs/` von main + `treffer.json` vom Daten-Zweig. Läuft nach Runs mit neuen Daten und bei Push auf `docs/**` |
| `.github/workflows/tests.yml` | Tests bei jedem Push auf Programm, Suchliste, Shops; der Tracker-Workflow testet zusätzlich vor jedem Run und bricht bei Fehlern ab |
| `daten/TREFFER.md` | automatisch erzeugte Übersicht als Markdown, Quellen-Status immer vom letzten Gesamtlauf |
| `docs/index.html` | Dashboard (GitHub Pages, Branch `main`, Ordner `/docs`), statisch, lädt `treffer.json`. Ansichten "Alle Treffer" und "Eingänge nach Lauf" (`#eingaenge`, gruppiert nach `first` = Zeitstempel des Laufs, Läufe aus `status.json` → `laeufe`; still übernommene Treffer, also Erstlauf oder neue Quelle, eingeklappt). Pushes verlinken auf `#eingaenge` |
| Dashboard-Design (05.10.2026) | angelehnt an Dribbble "Crypto Trading Mobile App": Schwarz, Anthrazit-Karten (Radius 22), Rot `#e0352f` als einziger Akzent, Thiago-Kacheln komplett rot. Titel als Grafik `docs/titel.png` in der Schrift **Evantic** (Datei vom Nutzer, Demo nur privat frei, deshalb nur
als Bild veröffentlicht, nicht als Schriftdatei; neu erzeugen mit PIL aus der TTF des Nutzers). Name seit 05.10.2026 **"Tobis Trikot Tracker"**, kurz **TTT** (Homebildschirm, Manifest), Icon vom Nutzer (Spieler im Bayern-Trikot, Ecken mit Hintergrund/Rasen gefüllt). Titel in **UnifrakturCook** (Wunsch war "Citadel of Blackrose", die ist nur privat frei und müsste öffentlich mitveröffentlicht werden; Alternativen: Grenze Gotisch, UnifrakturMaguntia, Pirata One, New Rocker, Texturina), Titel 20 px tiefer wegen iPhone-Statusleiste. Nutzerwünsche davor: Titel neben dem Logo, Kategorie und Preis in der Kachel in **Inter** in der Kopfzeile, rechts "Stand" + Run-Art; Grundschrift **Syne**; keine große rote Statistik und keine Icon-Knöpfe oben; Filter-Knopf neben der Suche (Handy); Kategorien ohne roten Punkt (wirkte wie "Neues"); Tipp auf Alle/Neu pro Run/Favoriten scrollt nach oben. Untere Leiste bewusst schlicht, aktiver Eintrag weiß mit rotem Punkt |
| Dashboard als Web-App | `manifest.webmanifest`, `icon.svg` + `icon-180/192/512.png` (Trikot mit 6), Start vom Homebildschirm im Vollbild. Kein Zoom (viewport, `touch-action`, iOS `gesturestart`), kein seitliches Scrollen, Eingaben 16 px (sonst zoomt iOS beim Tippen). Am Handy: Navigationsleiste unten, seltene Filter hinter "Filter"-Knopf |
| App-Sync (08.10.2026) | Favoriten, Ausgeblendetes ("juckt nicht", mit `hiddenReset` für "zurückholen") und Gemeldetes zwischen Geräten über ein geschlossenes Issue mit Label `favoriten` (JSON im Text, `favs` + `removed` mit Zeitpunkten gegen Wiederauferstehen), Abgleich beim Öffnen, beim Zurückkehren in die App und nach Änderungen; braucht den GitHub-Schlüssel auf jedem Gerät. GitHub-Abrufe mit `cache: no-store` (sonst bis 60 s alte Antworten, dadurch legten iPhone und Mac je ein Issue an, #60/#61). Mehrere Sync-Issues werden zusammengeführt, überzählige verlieren das Label. Tracker fasst das Issue nicht an |
| Push-Ablauf (15.10.2026) | Workflow: erst Dashboard anstoßen und darauf warten (nur wenn Pushes anstehen, max. 5 Min.), dann Pushes senden, weil der Treffer in der App sonst oft noch fehlte. Sammel-Pushes: `lauf.bundle_link` → `#push=<Kennung>` (status.json/treffer.json `push_links`: Kennung → Schlüssel, letzte 40), die App zeigt oben "Aus der Push: …" mit genau diesen Trikots. eBay-Pushes: `#ebay=<hash1,hash2>` statt direkt zu eBay. Fehlt ein Ziel noch, lädt die App bis zu 9x alle 20 s nach ("Wird gerade veröffentlicht"). `treffer.json?t=` gegen Zwischenspeicher. "Neu pro Run" zeigt nur Runs mit Treffern. Untere Leiste per `visualViewport` positioniert (`placeBar`), weil iOS sie nach Push/Rückkehr in die Mitte schob (laut Nutzer noch nicht behoben, "kein Drama"). **Nachtrag 15.10.2026 abends:** Push landete weiter in der Übersicht, Treffer fehlte auch unter "Alle": iOS holt die offene App nur nach vorn (`navigate()` greift nicht), und die App lud beim Zurückkehren keine neuen Daten. Jetzt legt `sw.js` das Ziel im Cache `ttt-push` ab und schickt es per `postMessage`; die App liest es beim Start/Sichtbarwerden (`pendingTarget`, `goTo`) und lädt beim Zurückkehren neu, wenn die Daten älter als 60 s sind |
| Push landet nie mehr im Nichts (04.11.2026) | Nutzer: Push mit Verratti/Cavani, in der App nichts zu finden, auch nach Neustart. Die Daten waren online, der Link funktionierte im frischen Browser. Gründe im App-Zustand: "Wichtig" sortiert normale neue Treffer hinter alle Thiago-/Sondertrikots (Platz 34+), Suche/Kategorie/Shop überlebten den Neustart, zurückgehaltene Treffer (Seitenprüfung) standen mit `erst` Stunden vor ihrer Push einsortiert und fehlten beim Run der Push. Deshalb: Bereich **"Neu für dich"** ganz oben in "Alle" (`unseen`, `renderInbox`; alles mit Push seit dem letzten Tipp auf "gesehen", `tt:seenat`, max. 48 Std., unabhängig von Filtern und Antippen, eBay als Knopf), neue Push springt einmal zu "Alle" (`announce`, `tt:angesagt`), beim Start nur Sortierung, Größe und "einzeln" gemerkt, `hold_unchecked` setzt `first` bei der Freigabe auf den Run der Push (`offen` im Export = Push steht noch aus), Service Worker: Ziel mehrfach abgefragt (`checkTarget`, Wettlauf beim Sichtbarwerden), Einstellungen → "Technik" zeigt App-Stand, Daten-Stand, Modus und zuletzt angetippte Push (Cache `ttt-push` → `zuletzt`). Falls es wieder hakt: den Nutzer nach dieser Zeile fragen |
| Daten direkt vom Daten-Zweig (07.11.2026) | GitHub Pages lieferte ab 15:38 UTC stundenlang den alten Stand aus, obwohl jeder Dashboard-Run "Reported success" meldete (Deployment-ID war immer der main-Commit f8a299c, das ging tagelang gut; githubstatus ohne Störung). Nutzer sah "seit 2 Std. kein Run". Seitdem lädt die App `treffer.json` und `ebay.json` parallel von Pages und von `raw.githubusercontent.com/<repo>/daten/` (`fetchNewest`, mit `?t=` frisch, CORS erlaubt) und nimmt den neueren `stand`. Der Workflow-Schritt "Auf das Dashboard warten" ist raus, Pushes gehen direkt nach dem Speichern raus (Nutzer: Push kam oft erst spät) |
| Untere Leiste, App-Gerüst (04.11.2026) | `visualViewport`/`placeBar` hat es nie gelöst (Leiste rutschte beim Neuladen hoch; schon am 15.10. notiert: passiert, wenn sich die Seitenhöhe ändert). Jetzt am Handy (`max-width:720px`) scrollt die Seite selbst nie: `body` fest mit `100dvh` (vom Homebildschirm `100lvh`), `.wrap` ist der Scrollbereich, `#tabs` steht per `placeTabs` als eigenes Kind von `body` darunter im normalen Fluss, nicht mehr `position:fixed`. Scrollen im Code über `toTop()`, nicht `window.scrollTo`. Am Rechner und im Querformat wie vorher. Nur in Chrome mit iPhone-Maßen getestet (auf dem Mac gibt es kein Xcode), das echte iPhone prüft der Nutzer |
| Push-Ziel und Preis-Ereignisse (09.10.2026) | Pushes zu einem einzelnen Trikot öffnen die App bei genau diesem Treffer (`lauf.item_link` → `#treffer=<Schlüssel>`, Bereich "Aus der Push" oben, auch bei schon offener App über `hashchange`). Preis gesenkt (`preis_zeit`) und unter die Grenze gefallen (`unter_grenze`, Badge "JETZT IM BUDGET") gelten 48 Std. wie neu (Sortierung "Wichtig", "nur neu") und stehen in "Neu pro Run" zusätzlich beim Run, in dem es passierte. Anlass: Nutzer fand das Trikot aus der Push "Jetzt unter der Preisgrenze" nicht |
| Dashboard-Extras | "Juckt nicht" (05.10.2026): im Melde-Sheet zuerst "Einfach ausblenden", nur lokal (localStorage `tt:hidden`), ohne Issue, mit Rückgängig-Toast; zurückholen über "N ausgeblendet" in den Filtern. Alter in der Kachel kurz: 5h, 3d, 1m (31 bis 60 Tage). Größe immer XL/XXL. Favoriten (Stern, nur lokal im Browser, mit Datenkopie, "nicht mehr gelistet" und "Preis ↓"), gleiche Angebote eines Shops (gleicher Titel und Größe) zusammengefasst auf das günstigste ("+N gleiche im Shop"); Classic-Shirts hat oft mehrere Exemplare desselben Trikots |
| `daten/treffer.json` | aktuelle Treffer inkl. EUR-Preis plus Quellen-Status (Dashboard-Daten). Lokale Vorschau: nach `docs/` kopieren (dort ignoriert) |

Laufzeitumgebung: GitHub Actions, öffentliches Repo, Python 3.12,
`ubuntu-24.04`, `actions/checkout@v6`, `actions/setup-python@v6`. Gesamt-Run mit 77 Shops ca. 50 bis 60 Min.
(bewusst gedrosselt), Timeout 180 Min.
Öffentliches Repo (seit 01.10.2026), dadurch unbegrenzte Actions-Minuten.

Benachrichtigung: seit 05.10.2026 **nur noch Push direkt an die Dashboard-App** (Web Push, siehe Stufe 3).
ntfy ist auf Wunsch des Nutzers abgeschaltet (Code, Workflow und Secret `NTFY_TOPIC` entfernt). Telegram wurde
früher verworfen (kostenpflichtige Verifizierung). Niemals Secrets (`VAPID_PRIVATE_KEY`) in Code, Logs oder Commits.
Ohne aktives App-Abo kommt keine Push: Fehler-Log "App-Push", Dashboard-Hinweis "Kein Push-Abo aktiv".

## Modi

- `full`: alle Shops komplett plus FindYourJersey; erkennt Plattformen neu
- `priority`: nur Einträge mit `prioritaet: hoch` (Thiago + Sondertrikots) über Shop-Suchen,
  nutzt die in `status.json` gemerkten Plattformen. **Seit 05.10.2026 ohne Shopify** (die Shopify-Suche dauerte 70 Min. mit 429 und blockierte das Radar; Neues findet das Radar, Älteres der Gesamt-Run): nur noch Such-Shops (CFS, Classic-Shirts, html, PrestaShop, SmartWeb), Woo und Wix
- `drop`: nur Shops, deren Drop gerade fällig ist (`drop_due`): feste Zeiten aus shops.yaml
  (`drop: ["Fr 19:00"]`, deutsche Zeit) plus gemessene aus dem Rhythmus (typ "drops", mind. 50 % der
  Schübe am selben Wochentag). Fenster 180 Min. ab Drop-Beginn, je Shop höchstens alle 25 Min.
  Shopify: nur die ersten products.json-Seiten (neueste zuerst), Woo: neueste 100. Ist nichts
  fällig, endet der Run sofort ohne Schreiben. Quellen ohne bisherigen Gesamt-Run werden still übernommen
- `droptest` (nur Workflow-Auswahl, intern `--mode drop --alle`, seit 04.10.2026): Drop-Run für alle
  Shopify-, Woo- und Wix-Shops auf einmal, endet mit Push "🧪 Testdrop fertig" (Shops ok, neue Treffer,
  Probleme). Such-Shops (CFS, IdoSell, html …) bewusst nicht, die wären zu teuer. Erster Test: 102/103
  ok in ca. 8 Min., nur Football Legends Kits nicht erkannt (sperrt GitHub-IPs, FYJ deckt ab)
- **Neuheiten-Radar** (seit 05.10.2026, Teil des Drop-Runs): alle `RADAR_MIN` (25) Minuten die neuesten
  `RADAR_LIMIT` (40) Artikel aller automatisch erkannten Shopify- und WooCommerce-Shops (`radar_shops`, nicht Wix,
  Such-Shops, gesperrte), Shopify per `shopify_newest` (weiterblättern nur, wenn die ganze Seite neuer ist als die
  letzte Prüfung, `radar_checks`), gemerkte Währung statt `/cart.js`. Lauf heißt im Verlauf "radar". Ausnahme per `radar: nein` in shops.yaml (Legit Football Shirts, 403 aus dem Radar). Last: ca. 90
  kleine Abrufe pro Radar, knapp 30 pro Shop und Tag. Ersetzt nicht die Drops (fällige Drops weiter gründlich)
- `senden`: nur im Workflow nach dem Speichern, verschickt den Postausgang (`state/postausgang.json`); nicht
  zugestellte bleiben für den nächsten Run, ältere als 12 Std. werden verworfen (beides im Fehler-Log)
- `test`: nur Test-Push an alle App-Abos (über den Postausgang, verschickt im Schritt danach)
- Sprachgebrauch gegenüber dem Nutzer: "Run" statt "Lauf" (Gesamt-Run, Schnell-Run, Drop-Run)

Lokal testen: `TRIKOT_DATEN=/tmp/kopie python tracker.py --mode full --dry-run --only "Name"` mit einer Kopie von
`daten/` (Probeläufe schreiben Zustand!). `--dry-run` sendet nichts, schließt keine Issues, prüft keine Preisalarme.
Lokal sperrt Shopify die eigene IP schnell (429), CFS und eBay blocken lokal (403): solche Prüfungen über einen
temporären Workflow aus GitHub heraus (Beispiel 05.10.2026: CFS-Suche "thiago" komplett durchgesehen).

## Matching-Regeln (wichtig, vom Nutzer so festgelegt)

- Text wird normalisiert (Kleinschreibung, Akzente weg, ß→ss, Gedankenstriche→`-`),
  Begriffe werden als **ganze Wörter** gesucht (`rodri` trifft nicht `rodrigo`); eine **Ziffer direkt
  danach ist erlaubt** ("#Thiago10", vintageauthenticretro.com, bis 04.10.2026 deshalb verpasst)
- Sondertrikots können `codes` haben (Hersteller-Artikelcode, z. B. Liverpool Third 22/23 = Nike
  DM1835-377): Code in Titel oder Beschreibung zählt ohne Varianten-/Saisonangabe. Classic-Shirts
  nennt den Code nur auf der Produktseite, `needs_detail()` lädt sie in genau diesen Grenzfällen nach.
  DB2560-688 = Liverpool **Home** 21/22; Away-21/22-Code noch unbekannt
- Classic-Shirts markiert Flock mit Sternchen ("*WINFIELD*"): Sternchen-Wort ohne bekannten Zusatz
  (BNWT, SIGNED, PLAYER ISSUE …, `STAR_TAGS`) gilt als fremder Flock, außer Thiago
- `vereine` bei Spielern ist ein **strikter Filter**. Bewusst gesetzt:
  Henry nur Arsenal; Torres nur Atlético und Liverpool; Robben nur Bayern;
  Olić nur Bayern, HSV, Kroatien (nicht Wolfsburg, nicht ZSKA); Juninho = Pernambucano
- Sondertrikots Thiago: Barça 2008/09 bis 2012/13 (alle Varianten, 08/09 und 09/10 seit 05.10.2026, Label
  "Barça 2008-2013"); Bayern Wiesn-Trikot 2021/22
  grün (nur 21/22 bzw. 2021, **2023 war auch grün**; "third/fourth/special" zählen nur mit
  Farbangabe, sonst käme das reguläre Third 21/22; Vereinsfilter nur "bayern", sonst träfe es
  1860-Wiesn-Trikots); Stichwörter seit 05.10.2026 auch "octoberfest", "wiesntrikot". **Check 05.10.2026:**
  FYJ hat das 21/22-Trikot in keiner einzigen Größe, nur 2013/14 (Thiagos erste Bayern-Saison!), 2024/25 und
  2025/26 als Oktoberfest-Trikot. Es ist also selten, kein Suchbegriff-Problem. Thiago war 21/22 schon in Liverpool; seit 05.10.2026 deshalb zusätzlich das Oktoberfest-Trikot 2013/14 (Thiagos erste
  Bayern-Saison), beide unter dem Label "Bayern Wiesn-Trikot" (zwei Einträge, gleicher Name); Liverpool Away 21/22; ~~Liverpool Third 22/23~~ (dunkelgrün, am 20.10.2026 auf Wunsch des Nutzers entfernt,
  mit Thiago-Flock kommt es weiter über den Spieler Thiago; Tests nutzen den Eintrag noch über `M_LFC`); Spanien 2010/2011 und 2014
  jeweils Home und Away
- Varianten-Logik: erlaubtes Wort im Titel → ok; anderes Variantenwort → nein; gar keins → nur ok,
  wenn "home" erlaubt ist
- Größe: XL, XXL, 2XL, X-Large, XX-Large, Extra Large; Kinder- und Damengrößen raus (YXL, XLB, boys,
  "young xl", damska, feminina, infantil …)
- Trainingsshirts raus, auch "treino", "entrenamiento", "allenamento", "trening" usw.
- Sondertrikots: fremd beflockt = Rückennummer (#10, No. 10) oder Name aus `fremdflock.namen`,
  außer Thiago/Alcantara steht drin. Pro Sondertrikot abschaltbar mit `fremdflock: egal`
- Labels werden bei jeder ersten Sichtung im Lauf **neu berechnet** (früher nur ergänzt, dadurch
  blieben alte Labels nach Regeländerungen hängen); Treffer ohne Label fallen nach 36 h raus
- **Nachbauten** (`nachbau` in watchlist: reissue, remake, repro, score draw, nameset …) sind raus,
  **außer Repro-Flock bei Thiago** (Nutzer 04.10.2026): Original-Trikot mit nachgedrucktem Flock
  (`repro_flock.muster`, z. B. "repro flock", "flocage reproduction", "nameset: remake") bzw. FYJ
  `isReissue` bei Thiago-Label → Treffer mit `repro: true`, Dashboard-Kennzeichen "REPRO-FLOCK".
- Beschreibung spricht nur von T-Shirt/Jacke (`desc_not_jersey`, z. B. VFA "Le t-shirt en détail") → raus,
  außer der Titel nennt ausdrücklich ein Trikot (Shirt, Jersey, Maillot …)
- Früher: Reissues (FYJ `isReissue`) wurden gar nicht erst erfasst. **Achtung, FYJ-Flag ist ein Sammelbecken**
  (Recherche 01.10.2026): (a) Original-Trikot mit nachgedrucktem Flock ("Repro Flock", "flocage
  reproduction récente", "Nameset: Remake", z. B. 089kits.de, footballshirtvintage.fr,
  sundayfootballshirts.com), (b) reine Repro-Flocksätze (first11shirts.com "Name Set (Repro)"),
  (c) offizielle Neuauflagen (adidas Originals, Score Draw, "Reedition"), (d) inoffizielle Kopien
  ("Retro Remake"). Nutzer entscheidet noch, ob (a) mit Kennzeichnung angezeigt werden soll.
  "Replica" bedeutet in UK das normale Fan-Trikot (Gegenteil von Player Issue), kein Fake
- Shopify `product_type` wird gegen `produkt_ausschluss` geprüft (nicht fürs Matching): fängt z. B.
  "Tracktop" bei "2010/11 - Espagne (XL)" (VFA), "Reissue" (Cult Kits), "Goal Keeper", "Shirt - Training"
- `hersteller_ausschluss` (watchlist): Marke aus JSON-LD der Shop-Seite, z. B. classic-shirts.com
  "Producer: Official" = inoffizielles Fan-Produkt → `aussortiert`. `ausschluss_urls`: einzelne vom
  Nutzer gemeldete Fehltreffer. `min_zustand` (shops.yaml, aktuell CFS 7): schlechtere Noten raus.
  "Barcelona SC" (Ecuador) und Nachbau-Begriffe (repro, score draw, nameset) in `produkt_ausschluss`.
  Nicht per Text erkennbar: z. B. Nike-Trainingsshirt "2010-11 BARCELONA SHIRT XL" (classic-shirts),
  nur per `ausschluss_urls` (Bilderkennung verworfen, soll kostenlos bleiben)
- `CHECK_VERSION`: erhöhen, wenn die Seitenprüfung mehr auswertet, dann wird alles neu geprüft
- **Seitenprüfung gebremst** (06.10.2026): nach `HOST_FAIL_LIMIT` (3) Fehlschlägen in Folge ist ein Shop für den Run
  raus, nach `ENRICH_DEADLINE_MIN` (Gesamt-Run 140 Min. ab Start) startet keine Prüfung mehr, der Rest kommt im
  nächsten Run (Fehler-Log "übersprungen"). Anlass: Classic-Shirts nachts nicht erreichbar, 75 Seiten x 3 Versuche x
  25 s = 100 Min., Gesamt-Run lief 176 von 180 Min. (bei Timeout wäre der ganze Run verloren). Gesamt-Run sonst ca.
  70 Min. für die Shops (Shopify-Bremse: VFA 65, Vintage Football Shirts 57, Saturdays 44 Min., Topbinz 38 Min.)
- "Manufacturer: In-House"/"NA" in der Beschreibung = kein Original (Golaço Kits, Meldung #39, 08.10.2026)
- Nutzer 08.10.2026: Juninho nur Lyon, Vidal nicht Barça und nicht Leverkusen
- Torwarttrikot nur in der Beschreibung ("Maillot gardien", VFA) → `desc_excluded` (06.10.2026)
- 06.10.2026 außerdem: Mäntel/Jacken ("coat", "bench coat", "anorak", "parka" …) in `produkt_ausschluss` (CFS Barça
  "Reversible Padded Bench Coat" kam als Sondertrikot-Push); Shop-Kontext im Vereinsfilter zählt nur, wenn der Titel
  keinen bekannten Verein nennt (`Matcher.all_clubs`; "Henry Barcelona … Away" mit Schlagwort "Arsenal")
- Nach Regeländerungen verschwinden schon angezeigte Fehltreffer erst mit dem nächsten Gesamt-Run (`weg`), Meldungen
  in der Zwischenzeit sind also oft schon erledigt (z. B. #35/#36 vom 05.10.2026 abends)
- **Preisgrenze** (`preisgrenze` in watchlist.yaml): über 150 € kein Push, im Dashboard standardmäßig
  ausgeblendet (Schalter "auch über 150 €"). Ausnahmen mit eigener Grenze (`ausnahmen: {Label: Euro}`, 0 = ohne):
  Thiago bis 200 € (Nutzer 09.10.2026, auch Matchworn/Player Issue; vorher 199, davor ohne Grenze; Sondertrikots
  ausdrücklich nicht, Nutzer 02.10.2026). **Seit 09.10.2026 hart:** über der Grenze nicht mehr im Dashboard (Export
  überspringt `teuer`, Schalter "auch über 150 €" entfernt), keine Push, bei eBay gar nicht erst gespeichert. Fällt der
  Preis unter die Grenze, kommt der Treffer als Push "📉 Jetzt unter der Preisgrenze" (`unter_grenze`).
  `preise.price_limit`, Dashboard rechnet mit `limitFor` nach, eBay auf Endpreis plus Versand
- **Mindestnote für alle Shops** (watchlist `min_zustand: 7`, seit 15.10.2026 nach sechs Meldungen "Zustand schwach";
  je Shop überschreibbar, Thiago ausgenommen). eBay: Damen/Kinder über Merkmal "Abteilung" raus (`ebay.bad_department`)
- **Dortmund/BVB grundsätzlich raus** (eBay-Meldung 09.10.2026 "BVB NEIN" bei Perišić); Spanien-Sondertrikots ohne
  spanische Vereine und Inseln ("Lanzarote Trikot")
- **England grundsätzlich raus** (Nutzer 08.10.2026, `produkt_ausschluss`: england, anglia, inglaterra …), betraf
  vor allem WM 2006 (41 Treffer). eBay bewertet gespeicherte Treffer bei jedem Run neu
- Shopify: gibt es Größen-Varianten, zählen nur **verfügbare** XL/XXL-Varianten; sonst Größe aus
  Titel oder Größen-Tag
- Vertragstests der Anbindungen: `tests/test_quellen.py` (FakeHttp mit Beispieldaten je Plattform, ohne Netz)
- Paketversionen fest in `requirements.txt` (pytest im Workflow ebenfalls fest)
- Testfälle: `tests/test_matching.py` (pytest, `python -m pytest tests/`), vor jeder Änderung an
  Matching, Zustand oder Rhythmus erweitern und laufen lassen. Wichtige Fälle: Thiago Silva ≠ Thiago,
  Ferran ≠ Fernando Torres, Marcos ≠ Xabi Alonso, Wiesn 2023 grün = nein, 1860 Wiesn = nein,
  Liverpool 21/22 ohne "away" = nein, "Hamburger SV" = HSV, 3XL/XXXL = nein, "Short Sleeve" darf
  nicht als Shorts ausgeschlossen werden

## Wunschtrikots ohne Flock (09.11.2026)

- Nutzer: Inter 04/05 Heim, Auswärts, Third und 05/06 Heim, Third (Third 04/05 = 05/06), Label "Inter 2004-06";
  Inter Away 2021/22; Holland Heim 2010/11 (WM-2010-Trikot). **Nur ohne Flock** (Standard-Fremdflock-Regel), Priorität
  normal (gebündelt), Preisgrenze 150 €. Beflockte Inter 04/05 laufen weiter über T90. Inter ohne Miami, Turku, Baku …;
  Holland nur Jahr 2010 (FYJ-Probe: "2011-13" ist das EM-2012-Trikot), nicht 2008-10. eBay-Gruppen "Inter" und "Holland".
  FYJ-Probe: Holland ca. 10 passende in XL/XXL (viele bei VFA, 30 bis 60 €), Inter kaum etwas

- Nachtrag 09.11.2026 abends: **Inter Third 2019/20** (Flock egal), **Bayern Away 2018/19** (mintgrün, hoch, nur ohne Flock
  oder Thiago). **Barça: Zweijahres-Angaben fehlten** ("2009-11 … Away" orange, "2008-10 … Away" gelb wurden nie gefunden,
  weil nur Einzelsaisons eingetragen waren), jetzt "2008/10" bis "2011/13" ergänzt. Bei neuen Sondertrikots mit `saisons`
  immer auch die Zweijahres-Schreibweise prüfen (HSV ist über `jahre` abgedeckt). Holland Heim: Titel mit Weiß/Schwarz raus
  (eBay-Meldungen #123/#124 "Ist auswärts", eBay-Titel nennen die Variante oft nicht). FYJ-Probe Inter 2004-06: fast alles
  mit Adriano-/Figo-Flock und über 150 €, unbeflockt in XL/XXL nichts, nur L (Topbinz £266) und M (RetrOriginal 122 €)
- Shops 09.11.2026: 2nd Season Kits (2ndseasonkits.ch, Shopify, CHF, ca. 50 Artikel, Schweiz = Zoll) neu. Vintage Sports
  Fashion (Magento): Cloudflare sperrt nach fünf Suchabrufen, bleibt über FYJ. Wave Memorabilia: neue Seite ohne die alte
  Suche (404 seit 06.11.), jetzt `plattform: fyj`. 1Klopp Shop: TLS-Fehler des Shops seit 09.11. morgens, beobachten
- Stabilitäts-Check 09.11.2026: 999 von 1.000 Runs seit 25.10. erfolgreich (einer "workflow file issue" ohne Job, einmalig
  bei GitHub), keine Lücke über 45 Min. tagsüber, Gesamt-Run 78 bis 84 Min. von 180, eBay ca. 1.600 von 4.500 Abrufen,
  seen.json 1,1 MB. Schwachstellen bleiben außerhalb des Codes: Shops ändern ihre Seiten (Wave), Push-Abo erlischt still
  auf dem iPhone (08.11.), GitHub Pages hing (07.11.), Token bei cron-job.org läuft ca. 04.10.2027 ab

## Kategorie Nike Total 90 (2004-06)

- Wunsch des Nutzers (04.10.2026): Nike-T90-Template (runde Brustnummer), Priorität normal (gebündelte
  Pushes). **Seit 05.10.2026 für alle T90-Teams nur beflockt** (`fremdflock: pflicht`). Flock ohne
  Rückennummer ("BRASILE 2004 - RONALDO - HOME") wird über `flock_erkennung` (T90-Spieler 2004-06)
  erkannt; die Liste gilt bewusst nur für "pflicht", nicht für den Fremdflock-Ausschluss der
  Thiago-Sondertrikots ("park", "lee", "blanco" wären dort gefährlich). Fünf Sondertrikot-Einträge mit gleichem
  Namen (je Team einer, damit FYJ jedes Team abfragt): Brasilien, Holland, Portugal mit Saisons
  2004/05, 2005/06, 2004/06 bzw. Jahren 2004/2005 (Nationalteams EM 2004 bis vor WM 2006),
  Inter und Juventus nur 2004/05. Ausschlüsse: Zeiträume 2002-2004/2003-2004, Griechenland
  (EM 2004 fand in Portugal statt). Nike-Neuauflagen von 2025 laufen über `nachbau` raus
- Live-Test 04.10.2026 über FYJ: 78 Treffer in XL/XXL, viele über 150 €. **Preisgrenze 150 € gilt
  auch hier** (Nutzer). **Neuauflagen erwünscht** (`nachbau_erlaubt_fuer`), Dashboard-Kennzeichen
  "NEUAUFLAGE" (`reissue` am Treffer)
- Seit 04.10.2026 zusätzlich: Südkorea, Mexiko, Kroatien (2004-06), Barcelona 2004/05, Arsenal
  2004/05 und 2004-06, Porto 2004/05 (ohne "Porto Alegre"). Weitere mögliche T90-Teams: USA,
  Türkei, Russland (EM 2004), Australien; Man United, Valencia, PSG, PSV, BVB, Corinthians.
  Nicht Chelsea (damals Umbro, eine Quelle irrt)
- `has_flock()`: Rückennummer, Sternchen-Name, Name aus fremdflock/flock_erkennung/Spielerliste oder
  alleinstehende Nummer (nicht Saison, Note, Alter). Seit 05.10.2026 auch Valencia, Australien, PSV
- `season_rxs` versteht echte Bereiche: "2004/06" = 2004-06 (vorher fälschlich wie 2004/05)
- Neue Kategorien werden beim ersten Gesamt-Run still übernommen (`known_labels` in status.json)
- Still übernommene Treffer (neue Shops/Kategorien) lösen **eine** Sammelnachricht aus ("🆕 N Treffer
  aus neuen Shops/Kategorien", Link auf `#eingaenge`)

## Kategorie HSV 1990-2016

- Seit 05.10.2026: HSV-Trikots der Saisons 1990/91 bis 2016/17, **nur beflockt**, Priorität normal,
  Preisgrenze gilt. Vorab-Check über FYJ: ca. 10 beflockte Trikots in XL/XXL, etwa die Hälfte unter 150 €.
  Verein "hamburger sv", "hsv", "hamburg", "hambourg"; Ausschluss Victoria, St. Pauli, Altona, Freezers …
  Flock ohne Nummer über `flock_namen` **am Sondertrikot-Eintrag** (gilt nur für diesen Eintrag, nicht global
  wie `flock_erkennung`; kurze Namen wie "son", "berg", "rost" wären global zu riskant)

## Kategorie WM 2006

- Seit 05.10.2026: alle 32 Teilnehmer (Ländernamen mehrsprachig), **nur beflockt**, Priorität normal,
  Preisgrenze gilt. Saisons 2006/07, 2006/08, 2005/07 (Deutschland, England, Argentinien brachten das
  WM-Trikot schon 2005) und Jahr 2006; nicht "2004-2006"/"2005/2006" (Vorgänger), nicht "Coupe de
  France", Jugendturniere (U17 …) und "New England". Flock ohne Nummer über `flock_erkennung`
  (WM-2006-Stars ergänzt). Live-Test über FYJ: 161 Treffer, fast alle plausibel

## Zustand, Verfügbarkeit, Drop-Rhythmus

- **Zustand** (`zustand`, `zustand_notiz` in seen.json): Note wie "8/10" aus Titel (CFS: "- 8/10 -")
  oder Beschreibung (Shopify `body_html`, Woo `description`), sonst BNWT, sonst Wort nach
  "Condition:", sonst FYJ-Feld `condition` ("Very Good"). Notiz = Text ab "Condition:", 160 Zeichen
- **FYJ-Treffer werden auf der Shop-Seite geprüft** (`enrich`): JSON-LD Product liefert
  `offers.availability` (OutOfStock → `verkauft`, fliegt raus) und `description` (Zustand).
  Neue Treffer zuerst und vor den Pushes, dann alle 3 Tage erneut; max. 150 Seiten pro Gesamtlauf,
  25 pro Schnellcheck. Beispiel: von zwei Thiago-Trikots bei classic-shirts war eins laut FYJ
  verfügbar, laut Shop ausverkauft
- eBay über FYJ: Angebote mit `lastSyncedAt` älter als 10 Tage gelten als weg (FYJ aktualisiert
  eBay teils seit Monaten nicht). Nutzer will langfristig prüfen, ob eBay überhaupt sinnvoll ist
- **Drop-Rhythmus** (`rhythm()`, nur Shopify): aus `published_at` des ganzen Katalogs, 90 Tage
  rückwirkend. Schub = mind. 8 Artikel mit max. 90 Min. Abstand; "drops" wenn mind. 2 Schübe und
  60 % der Artikel in Schüben und Abstand im Median mind. 3 Tage, sonst "laufend" (an mind. 8 von
  30 Tagen neu), "unregelmäßig" oder "ruhig". Steht im Quellen-Status des Dashboards.
  Seit 02.10.2026 minutengenau: pro Wochentag mit mind. 3 Drops und 25 % der Schübe ein Termin
  (`termine`, mehrere möglich, z. B. Football Finery Di und Fr 10:59), Median-Uhrzeit, Streuung,
  Verschiebung erkannt, wenn die letzten 4 Drops über 60 Min. abweichen. Wird bei jedem
  Gesamt-Run neu berechnet, Drop-Kalender im Dashboard.
  Messung 02.10.2026: first11shirts Do 18:29 (±8, nicht Fr wie vom Nutzer vermutet), First Street
  Do 10:56, Football Finery Di+Fr 10:59, Fodbold Fr 15:36 alle 14 Tage, Jersely So 20:00, Offside
  Boys Di 18:00 alle 14 Tage, The Football Temple Sa 13:00, The Kitman 97 Sa ca. 16:52 (±72),
  Kickoff Vintage Do ca. 17 Uhr (wandert seit August von 13:24 auf ca. 18 Uhr).
  Erste Messung 01.10.2026, klare Drop-Shops: Kickoff Vintage Do 16 bis 18 Uhr wöchentlich (12/12),
  Trikotparadies Fr 19 Uhr wöchentlich (14/15), Fodbold Shoppen alle 14 Tage Fr 15 Uhr (6/6),
  Kick It Vintage ca. alle 3 Wochen Sa 18 Uhr, Nostalgic Football Shirts ca. alle 3 Wochen Sa 11 bis 12 Uhr
- Plattform-Erkennung: ist ein Shop schon bekannt und die Erkennung schlägt einmal fehl, bleibt die
  bekannte Plattform (RB-Jerseys fiel am 01.10.2026 sonst wegen eines Aussetzers raus)

## Bildprüfung

Mit Claude (Vision) gebaut und am 03.10.2026 auf Wunsch des Nutzers wieder entfernt: **alles soll
komplett kostenlos bleiben**, also keine kostenpflichtigen APIs einbauen. Fehltreffer, die nur
auf dem Foto erkennbar sind (z. B. Trainingsshirt ohne Hinweis im Titel), über `ausschluss_urls`.

## Meldungen aus dem Dashboard

- Fähnchen an jeder Kachel → Grund (unpassend, ausverkauft, falsche groesse, kein original, sonstiges)
  + Kommentar → vorausgefülltes GitHub-Issue mit Label `flag` (Body-Zeilen `grund:`, `id:` = Schlüssel
  aus seen.json, `kommentar:`). Dashboard blendet lokal sofort aus (localStorage)
- `apply_flags()` in jedem Run (auch Drop-Run, der dafür nicht früh abbricht): nur Issues des
  Repo-Inhabers (öffentliches Repo!), speichert in `status.json` → `flags`, kommentiert und schließt
  das Issue. ausverkauft → `verkauft`, sonst → `aussortiert`; gemeldete URLs werden nie wieder aufgenommen
- `apply_flags()` liest **alle** Flag-Issues (auch geschlossene) und baut `flags` daraus auf. Grund: am
  04.10.2026 schloss ein Run 12 Issues, konnte dann aber wegen Git-Konflikt nicht speichern
- Workflow checkt `ref: main` aus: ein wartender Run nutzt sonst den Stand vom Auslösezeitpunkt
  (Konflikt beim Speichern, mögliche Doppel-Pushes)
- Meldungen vom 05.10.2026: VFA-Hose (Produktart "Short" → `type_excluded`), VFA-Trainingsshirt ("Maillot d'entrainement" in der Beschreibung → `zustand.desc_excluded`), VFA "(L)" mit falschem Schlagwort "Taille XL" (ausdrückliche Größe im Titel schlägt Schlagwort, `TITLE_SIZE_RX`), "Chamarra" = Jacke, Originaltrikot ganz raus (`sperren: ja`, Treffer gesperrter Shops werden sofort ausgeblendet), Classic-Shirts "Producer: Official" (Seite war nie geprüft, siehe Prüfen vor dem Push). Neu: trikotcult.de (Shopify), "drittes Trikot" = third
- Meldungen vom 04.10.2026 und Folgen: Trainingsjacken als Wortzusammensetzung ("Trainingsjacke") und
  italienisch/spanisch/französisch ("giacca", "chaqueta", "veste" …), "Espanyol" ist nicht Barça,
  Kroos niemals Leverkusen, "N°7" ist eine Rückennummer, "*university*"/"*academy*" kein Spielername,
  The Football Market deaktiviert (Zustand). Nicht per Text lösbar: VFA-Barça-Trainingsshirts, die der
  Shop "Maillot" nennt (nur über Meldungen)
- Casual Football Shirts, Football Finery und Football Shirt Kingdom teilen ihren Bestand (gleiche
  Bilddateien mit Kennung "ff30…"). Dashboard fasst gleiche Titel (ab 25 Zeichen) und Größe auch
  shopübergreifend zusammen ("auch bei …")
- **Für Claude:** gemeldete Fehltreffer regelmäßig mit `gh issue list --label flag --state all` lesen
  und daraus Matching-Regeln ableiten (mit Testfall), statt nur einzeln auszublenden

## Stufe 3 (05.10.2026): Push aus der App, Melden mit einem Tipp

- **Push direkt aus der Dashboard-App** (Web Push, iPhone ab iOS 16.4, nur App vom Homebildschirm): `docs/sw.js`
  zeigt Pushes an. Einstellungen → "Push aktivieren": App abonniert mit dem öffentlichen VAPID-Schlüssel
  (`VAPID_PUBLIC` in docs/index.html), verschlüsselt das Abo (ECDH + HKDF + AES-GCM, Salt "trikot-tracker-1") und
  schickt es als Issue Label `push`. `issues.collect_push_abos()` legt das verschlüsselte Abo in `status.json` →
  `push_abos` (öffentlich, aber nur mit dem Secret lesbar) und schickt eine Bestätigung nur an dieses Abo
  (`nur_abo`). Versand in `--mode senden` (`melden.send_outbox`): nur noch an die App (bis 05.10.2026 zusätzlich ntfy); 404/410 = Abo erloschen, wird
  ausgetragen. Eigene Umsetzung `trikot/webpush.py` (RFC 8291/8292, nur `cryptography` + `http_ece`, kein pywebpush
  wegen aiohttp & Co.). Geheimer Schlüssel nur im Secret `VAPID_PRIVATE_KEY` (nie ausgeben, nur im Schritt
  "Pushes senden"). ntfy wurde am 05.10.2026 abgeschaltet, nachdem die App-Push ankam
- **Melden mit einem Tipp**: fein-granularer GitHub-Schlüssel nur für Issues dieses Repos, legt der Nutzer selbst an
  und trägt ihn in der App ein (localStorage `tt:token`, bleibt auf dem Gerät). Dann legen Melden, Preisalarm,
  "Aufnehmen" und Push-Abo die Issues direkt über die GitHub-Schnittstelle an (`createIssue`), sonst wie bisher
  über die vorausgefüllte GitHub-Seite. **"Juckt nicht"** wird mit Schlüssel nach der Rückgängig-Frist als Flag
  `grund: juckt nicht` verschickt → auf allen Geräten ausgeblendet, nie wieder Push. **Beim Ableiten von Regeln
  aus Flags `juckt nicht` ignorieren** (keine Fehlermeldung, nur Geschmack)

## Shop wieder offen, Preissenkungen (05.10.2026)

- **Shop wieder offen**: Shops mit Shopify-Passwortseite (HTTP 401, oft vor einem Drop) merkt sich `status.json` → `geschlossen` (`lauf.reopened`); ins Fehler-Log nur beim ersten Mal. Liefert der Shop wieder Artikel (Radar prüft Shopify-Shops alle 30 Min.), kommt eine Push "🔓 … ist wieder offen". Anlass: Kick It Vintage, Oh Calcio
- **Preissenkungen bei allen Treffern** (`lauf.price_drop`, nur direkte Quellen, gleiche Währung, mind. 5 % und 1 Einheit): `preis_runter` am Treffer, Dashboard-Badge "↓ x %" (Nutzer 24.11.2026: Wort "Preis" raus), Push nur bei Thiago/Sondertrikots (hoch). Favoriten-Preisalarm (unten) bleibt zusätzlich

## Neukunden-Rabatte (15.10.2026)

- Nutzerwunsch: bei Shops festhalten, ob es Neukunden-Codes gibt (wichtig für den Preis). `rabatt:` in shops.yaml
  (Text laut Shop-Seite), Export `rabatte` in treffer.json (Name + Domain, damit auch FYJ-Treffer passen), Kachel zeigt
  nur "🏷 10 %" in der Shopzeile (Nutzer 15.10.2026, ganzer Text als title). Erste Prüfung 15.10.2026 per Skript über alle 99 aktiven Shops (Startseite nach "% off", "first order",
  "newsletter", "welcome" …): 14 Shops eingetragen. Unklar (kein Prozentwert): First Class Football Shirts, Football Finds.
  Fehltreffer der Suche: RetrOriginalFootball (Bundle), Nostalgic, Modeziege. 21 weitere Shops haben ein Newsletter-Popup
  ohne erkennbaren Rabatt (Inhalt oft erst per Skript geladen, also nicht ausgeschlossen). Bei neuen Shops mitprüfen,
  Rabatte nicht automatisch übernehmen (Codes ändern sich, Angaben selten belastbar)

## Preisalarm für Favoriten

- Glocke in der Favoriten-Ansicht → GitHub-Issue mit Label `alarm` (`grund: alarm`, `id:`). `check_alarms()`
  in jedem Run (nicht bei `--only`): Startpreis merken (`status.json` → `alarme`), Push bei Preissenkung,
  bei verkauft/weg Push und Issue schließen. Nutzer beendet Alarm, indem er das Issue schließt

## Benachrichtigungslogik

- **Postausgang** (seit 05.10.2026): `push()` sammelt nur, `save_outbox()` schreibt am Ende des Runs, verschickt wird
  erst nach dem Speichern im Workflow (`--mode senden`). Das ntfy-Thema steht nie in Dateien. Beschädigte
  `seen.json`/`status.json` brechen den Run ab (`DatenFehler`), statt still einen Erstlauf zu machen
- **Ehrliche Quellenwerte**: `Http.codes` zählt Antworten außer 200; 403/401 ohne Produkte = "gesperrt", sonst
  "keine Produkte erhalten (HTTP …)" bzw. Hinweis in `info`. **Bestandseinbruch** (Gesamt-Run, unter 50 % des
  letzten Bestands ab 100 Produkten) zählt als Fehler (Treffer bleiben, FYJ springt ein), nach 3 Gesamt-Runs in
  Folge gilt der kleinere Bestand als echt (`stock_collapse`, `status.json` → `einbruch`)
- Erstlauf (leeres seen.json): genau **eine** Zusammenfassung
- Neue Quelle oder Bestandssprung (>30 % und >200 Produkte mehr als beim letzten Gesamtlauf):
  Treffer still übernehmen, keine Pushes
- Thiago/Sondertrikots: einzeln mit Priorität 5, max. 5 pro Lauf; alles andere gebündelt in einer
  Nachricht. Hintergrund: Der erste echte Lauf schickte 17 Pushes, das fand der Nutzer zu viel
- `via` eines Treffers springt auf "direkt", sobald ein direkt abgefragter Shop ihn liefert
  (wichtig für die FYJ-Fundgrube und das Ausblenden nicht mehr gelieferter Treffer)
- Gesamtlauf mit 76 Shops dauerte am 01.10.2026 ca. 57 Min. (Timeout jetzt 180 Min.)
- Gleicher Artikel über FYJ und direkt: Deduplizierung über kanonische URL
  (ohne www, Query, Slash; Shopify-Pfade auf `/products/<handle>` gekürzt)

## Quellen und technische Details

**05.10.2026: 34 weitere Shops** aus der Recherche direkt angebunden (Abschnitt "Neu seit 05.10.2026"
in shops.yaml, alle `schnellcheck: nein`), damit 115 Shops. Bewusst nicht: originaltrikot.de (Gambio),
wavememorabilia, classicfootballcollectibles, fancyfootballshirts, kitmenapparel, theshirttemple
(Mehraufwand/unklar), 44trikots (passwortgeschützt), Marktplätze und Nachbau-Shops

**Nur Europa (Nutzer 08.10.2026: "alles aus US bzw. non-Europe kann weg"):** 25 Shops außerhalb Europas gesperrt
(Abschnitt am Ende von shops.yaml, `sperren: ja`): Land per Shopify `/meta.json` (country), bei Wix über die Shop-Währung.
US: Golaço (auch viele Eigenprodukte "In-House"), Saturdays Football, Forever Soccer, Philly, Euromex, Football Shirt
Union, Kit Collector, Retro Screamers, STA, Tiffozi, The Football Boutique, Rare and Retro, Galactic, Original 11vs11;
AU: First Street, Iconic Jersey, The Kit Dealer, Vintage Authentic Retro; CA: FTBL HVN, Offside Boys; MX: Es de Época,
The Football Room; MY: Sunday Football Shirts; ID: Lockerhaus; NZ: Throwback Jerseys. FYJ: nur Zeilen mit europäischer
Währung (`FYJ_EUROPE_CURRENCIES`), damit fallen z. B. brechodofutebol.com (BRL) und US-Shops weg. Bulishirts ist deutsch,
Football Legends Kits portugiesisch. Neue Shops vor der Aufnahme mit `/meta.json` prüfen. Achtung: Shopify zeigt mit dem
Cookie localization=DE auch bei US-Shops Euro, die Währung allein sagt dort nichts

**Recherche 08.10.2026** (Nutzer: renommierte Shops aus Europa mit sicheren Originalen): neu Secondhalf (NL),
TrikotTrader (Bayern, Woo), Shorty Football Shirts, Vintage Kit Co (UK), Football & Vintage Amsterdam (Woo), dazu
Your Vintage Football Kit (DK, Nutzer 07.10.). Zweite Runde (Schwerpunkt DE, PL, NL, plus FYJ-Händlerliste
abgeglichen): The Shirt Collectors (UK), Vintagescore (Moers), Het Shirthuis (NL, .com), Legit Football Shirts (Stettin,
Woo), The Football Idiots (Oslo, NOK), Top Vintage Football Shirts (IT, Storeden, `plattform: html`). Außerdem verworfen:
devoetbaltempel.nl (identischer Bestand wie The Football Temple), mercatofootballshirt.com (keine Echtheitsangabe),
originalfootballshirts.nl (Lovable-App ohne Schnittstelle), retrokoszulka.pl (Next.js, Premium-Matchworn),
vintage-trikots.de (Repliken), jerseysgala.com (Fake-Verdacht), bettertimesclothing/retromarche/greatesthits (allgemeine
Vintage-Kleidung), vintsoccer.com und greatestkits.co.uk (nicht erreichbar), subsidesports/casualcouture (Bot-Schutz). Verworfen: lebonmaillot (Mystery-Boxen), vintagefootball.shop ("retro kit",
wirkt nach Nachbauten), Vintage Football Club IT und TOFFS (offizielle Nachbauten), 3retro (Nachbauten), A Store Like 94
(Bootlegs), retrofootball.eu (Magento, auch Neuauflagen), vintagefootballstore.com (Cloudflare-Challenge),
forzashirts.com (blockt Skripte, 406). Woo: ausdrückliche Größe im Titel (auch "Large 8/10" am Ende, `END_SIZE_RX`)
schlägt das Größen-Merkmal (TrikotTrader: Titel "Large", Merkmal "XL")

**Strategie (entschieden 01.10.2026): direkt zuerst, FYJ nur als Lückenfüller und Fundgrube.**
FYJ-Daten sind oft tagelang alt, teils fehlerhaft, Zustand nur grob. Deshalb: 31 Shopify-Shops,
die vorher nur über FYJ kamen, direkt (`schnellcheck: nein`, nur nachts), classic-shirts.com per
`idosell`. FYJ ignoriert Domains, die direkt abgefragt werden, und Marktplätze (eBay, Depop, Vinted,
Etsy) komplett. `status.json` → `fyj_shops` listet Shops, die nur noch über FYJ Treffer liefern
(im Dashboard unter Quellen-Status), daraus Kandidaten für direkte Anbindung vorschlagen.
Bewusst über FYJ gelassen: first11shirts.com und footballshirtvintage.fr (ca. 20 % Nachbauten laut
FYJ, die FYJ per `isReissue` aussortiert), Wix-Shops (Lineup Vintage, Original 11vs11, Bulishirts,
Rare and Retro), unklare Systeme (kitts.de, Topbinz, The Shirt Collectors, Full90 Prints, Wave).
Ziel: FYJ irgendwann ganz abschalten

**FindYourJersey** (inoffizielle API, Nutzer sollte die Betreiber noch um Erlaubnis fragen):
- `isReissue` kommt als **Text** `"false"`/`"true"`, nicht als Boolean (bis 01.10.2026 deshalb alles als Reissue markiert)
- `GET https://www.findyourjersey.org/api/jerseys?search=<wort>&sizes=XL&limit=200&page=N`
- `limit` > 200 ergibt HTTP 400; Paginierung über `page`; `sizes` filtert zuverlässig, "2XL" läuft unter XXL
- Mehrwort-Suche wirkt nicht wie UND, daher nur einzelne markante Wörter, Feinfilter lokal
- Felder: description, size, year (Saisonbeginn), team, player (oft leer), sourceType, sourceUrl,
  currentValue, currency, imageUrl, createdAt, isReissue
- `/api/retailers` liefert ~125 Händler; Neuzugänge hatten Zeitstempel um 02:40 UTC, vermutlich
  nächtlicher Abgleich, daher für Drops zu langsam
- Classic Football Shirts fehlt bei FYJ komplett

**Shopify** (Großteil der Shops): `products.json?limit=250&page=N` (max. 100 Seiten, `SHOPIFY_PAGE_CAP`),
Fallback `/collections/all/products.json`, dann Suche. Suche (Schnellcheck, gekappte Kataloge)
über die Suchseite `/search?q=…&type=product&page=N`, Vorfilter über den Handle, dann
`/products/<handle>.js` für Varianten. **Nicht** `suggest.json`: max. 10 unscharfe Treffer, bei VFA
lieferte "thiago" nur T. Silva. Shops mit Ziffern-Handles (The Football Temple) findet die Suche
nicht, die laufen nur über den Gesamtlauf
**products.json enthält keine Währung.**

**WooCommerce:** Store API `/wp-json/wc/store/v1/products` (Fallback ohne `v1`), Preise in
Minor Units mit `currency_code`.

**Classic Football Shirts (`cfs`):** Magento, Suche serverseitig gerendert unter
`/catalogsearch/result/?q=<begriff>&p=N`; `.product-item`, Titel im `img alt` inkl. Zustand und
Größe, z. B. "2013-14 Bayern Munich Away Shirt Thiago #6 - 5/10 - (L)"; Cloudflare davor.

**Classic-Shirts (`idosell`):** `/search.php?text=<begriff>&counter=N` (0-basiert, 50 je Seite),
zeigt **nur Verfügbares**; Kacheln `div.product[data-product_id]`, Titel `a.product__name`, Preis
`strong.price`; Sammelangebote ("Multiple Sizes") → Produktseite, `.projector_sizes__name` listet nur
verfügbare Größen. Zustand per Seitenprüfung (JSON-LD description "CONDITION: 8/10 …")

**Wix (`wix`, seit 04.10.2026):** anonymer Besucher-Schlüssel aus `/_api/v1/access-tokens` →
`apps["1380b703-ce81-ff05-f115-39571d94dfcd"].instance` (Wix Stores), dann POST
`/_api/wix-ecommerce-storefront-web/api` (GraphQL `catalog.category("00000000-000000-000000-000000000001")
.productsWithMetaData(limit:100, offset)`), Header `Authorization: <instance>`. Das ist die Schnittstelle,
die der Shop selbst für "Mehr laden" nutzt, keine Bot-Sperre. Felder: name, urlPart (`/product-page/<urlPart>`),
price, currency, isInStock, media[0].url (`static.wixstatic.com/media/<id>`), options (Größe: "Size",
"Taille", "Mens size"; "Youth size" = Kinder; "Condition"). Shops: Lineup Vintage, Original 11vs11,
Rare and Retro, The Football Boutique, Throwback Jerseys NZ. Bulishirts liefert 0 (bleibt FYJ).
kitts.de ist **kein** Wix, sondern ein Sharetribe-Marktplatz (bleibt FYJ). Lineup nennt neuere Trikots
"Rétro", ältere "Vintage" (vermutlich beides Originale, nicht geprüft)

**Wix, neuer Katalog V3** (089kits, vintage-football.com, Bulishirts): Standard-Kategorie liefert 0,
dann `{ catalog { categories(limit: 100) { list { id name } } } }` und Kategorie "All Products" bzw.
alle Kategorien zusammen (Bulishirts: 67 Anfragen). Beschreibung (`description`) kommt als Rich-Text-JSON,
`wix_text()` holt den Text raus

**Repro-Flock in der Beschreibung** (z. B. 089kits "Repro Flock", sundayfootballshirts "Nameset: Remake"):
bei direkt abgefragten Shops wie FYJ-Reissue behandelt, zählt also nur für Thiago (Kennzeichen REPRO-FLOCK)
und Kategorien aus `nachbau_erlaubt_fuer`

**Sitemap-Shops (15.10.2026):** `plattform: html` mit `sitemap: "/sitemap.xml"` (Shops ohne Suche, z. B. Webador): alle
Produkt-Adressen (`produktpfad`, Standard `/product/`) aus der Sitemap, Titel aus der Adresse fürs Vorfiltern, Produktseite
nur für passende, Name aus JSON-LD bzw. og:title. Erster Shop: Mr.Skully (mrskully.de, 144 Produkte, viele BNWT, "XXL-Drop
am 01.11.2026"). **Drop-Termine mit Datum** in shops.yaml: `drop: ["2026-10-17 06:00"]` (deutsche Zeit, `rhythmus.dated_drop`,
Fenster 3 Std., im Drop-Kalender als "Termin laut Shop"). Drop-Runs laufen über cron-job.org nur 9 bis 23 Uhr. Seit 15.10.2026 schiebt der
Gesamt-Run (Schritt "Drop-Run nachschieben") selbst einen Drop-Run an, wenn danach vor 9 Uhr schon ein Drop fällig ist (z. B.
Nostalgic 17.10. 6 Uhr). Termine zwischen Ende des Gesamt-Runs und 9 Uhr bräuchten weiter einen cron-job.org-Auftrag

**Eigene Shopsysteme (`html`, seit 05.10.2026):** allgemeine Anbindung über die Such-Ergebnisseite,
pro Shop in shops.yaml konfiguriert (`suche` mit {q}, `link` CSS-Selektor, optional `groessen`). Produktseite
nur für passende Titel (JSON-LD für Preis/Bild/Verfügbarkeit, Größe aus Auswahl oder "Size:/Taglia:").
originaltrikot.de (Gambio, Suchseiten ca. 2 MB; Größen-Auswahl zeigt nur verfügbare; Shop bietet
Beflockung auf Wunsch nachträglich an), wavememorabilia.com (IT, Matchworn/Player Issue).
classicfootballcollectibles.com bewusst nicht: griechische Titel, bleibt über FYJ

**Lightspeed (`lightspeed`, seit 02.11.2026, We Love Football Shirts, NL):** jede Seite liefert mit `?format=json` ihre
Daten; Kollektion seitenweise über `/en/collection/page<N>.ajax?format=json&limit=100` (max. 100 je Seite, `?page=` wirkt
nicht), neueste zuerst, nur Verfügbares. Titel nennt nur Verein und Größe ("FC Barcelona (XL) *BNWT"), alles andere steht
im Artikelcode ("FC_Barcelona_Nike_Away_2012-2013_#11_Thiago_XL(*BNWT)"), der deshalb mit in den Abgleich geht (Sternchen
entfernt, sonst gälte "*BNWT … (*" als Sternchen-Flock). Größe aus der Variante ("Size XL"): der Titel irrt manchmal
("Senegal (XL)" bei Variante und Code M). "3th" = Third (Wortliste). Radar: erste Seite mit 40 Artikeln. Erster Probelauf:
4.484 Artikel, 766 in XL/XXL, 2 Treffer (T90 Niederlande EURO 2004 mit Flock)

**ReShirt (`smartweb`):** `/json/products?currencyIso=DKK&field=search&filter={}&id=<begriff>&limit=48&orderBy=-Id&page=N`;
Größe steht im Titel ("… - XL"); Felder `Stock`/`Online` wirken unzuverlässig, nur `Soldout` wird genutzt.
**Gegen den echten Shop noch nicht getestet.**

**Swiat Koszulek (`prestashop`):** `/szukaj?controller=search&s=<begriff>` mit
`Accept: application/json` + `X-Requested-With: XMLHttpRequest` liefert JSON; Größe nur auf der
Produktseite (`.product-variants .radio-label`); Cloudflare-Challenge-Skript auf der Seite,
eventuell werden GitHub-IPs geblockt. **Noch nicht live getestet.**

## Architektur-Review 05.10.2026

**Stufe 2 umgesetzt am 05.10.2026 (Nutzer: "weiter mit Stufe 2"):** Prüfen vor dem Push (`pruefung.needs_check`, `hold_unchecked`: FYJ- und Such-Shop-Treffer warten auf eine erfolgreiche Seitenprüfung, `push_offen`, max. 24 Std., 401/403 sofort mit Hinweis, 404 = verkauft, gescheiterte Prüfungen je Host ins Fehler-Log; Anlass: 46 von 62 Prüfungen im Gesamt-Run still gescheitert, darunter Classic-Shirts "Producer: Official"), Vereinsfilter der Spieler mit Shop-Kontext (`ctx`: Schlagwörter, Produktart, Handle, Woo-Kategorien), gekappte Kataloge zusätzlich über die Kollektionen der Thiago-Vereine (`shopify_collections`, `high_team_terms`; ganz auf Kollektionen umstellen lohnt nicht: VFA hätte 80.000 Artikel in passenden Kollektionen), "warum Treffer" (`Matcher.labels(..., why=)`, `warum` je Label in seen.json, im Dashboard im Fähnchen-Fenster) und Markierung PRÜFEN (`berichte.doubt`: Größe nur aus Schlagwort, Seite ungeprüft). Artikelcodes: nur belegte eingetragen (Barça Heim 11/12 419877-486, 12/13 478323-410, Spanien Heim 2010/11 P47902); für Liverpool Away 21/22 und die Wiesn-Trikots nichts Belastbares gefunden. Nutzen begrenzt, weil VFA und Classic-Shirts keine Codes in den Beschreibungen nennen. Flock aus der Beschreibung (`zustand.desc_flock`: "Flock:", "Beflockung:", "Flocage:", nicht Spielerlisten wie VFA "Joueurs:") seit 05.10.2026, Anlass trikotcult.de (Flock nur in der Beschreibung).

**Umgesetzt am 05.10.2026 (Nutzer: "fang gern an"):** Stufe 1 komplett (Module, feste Paketversionen, Vertragstests,
sicheres Speichern, Postausgang, ehrliche Quellenwerte, Bestandseinbruch, Daten-Zweig, Pages über Actions,
Lebenszeichen im Dashboard, Token-Erinnerung) und das Neuheiten-Radar aus Stufe 2. **Noch offen:** Kollektionen statt
Suche bei gekappten Katalogen, Prüfen vor dem Push für alle Quellen + "warum Treffer"/Sicherheit, Vereinsfilter mit
Tags/Kategorie, Artikelcodes der Thiago-Sondertrikots; Stufe 3 (eBay will der Nutzer erst besprechen, Vinted und
Kleinanzeigen deckt er selbst über App-Suchaufträge ab, Web Push statt ntfy, Ein-Tipp-Aktionen)

Befunde (geprüft, nicht geschätzt):
- 04.10.2026: 69 Runs, 63 sauber, 2 Abbrüche beim Speichern (git-add-Fehler, behoben; Rebase-Konflikt
  "could not apply ... Tracker-Lauf", Run 37187015515), 4 verdrängt (verspäteter Rückfall-Run, behoben)
- Pushes gehen vor dem Speichern raus (main: push() vor SEEN_FILE.write_text, Commit erst im Workflow) →
  scheitert das Speichern, ist der Run verloren und Pushes können doppelt kommen. `load_json` wertet kaputtes
  JSON still als leer (→ Erstlauf). `Http.get` liefert bei 403/404 nur None (Sperre sieht aus wie "leer")
- Thiago-Abgleich: FYJ kennt in 128 Shops 41 Thiago-Artikel (alle Größen), davon 3 in Herren-XL/XXL, alle 3
  bei uns (2 Kindergrößen korrekt raus). CFS-Suche "thiago" (per Diagnose-Run aus GitHub, lokal 403): nur 5
  Artikel, keiner in XL/XXL. Matchworn (bcbootsuk.com, Shopify) = Spielergrößen (Thiago LFC: M), für XL egal
- Von 128 FYJ-Händlern fehlen direkt 23 (Druckereien, Dubletten, Kleinstshops), laufen über FYJ/Fundgrube
- eBay-Suchseiten liefern 403 (nicht umgehen). Offizielle Browse API: kostenlos, 5.000 Abrufe/Tag
- VFA-Kollektionen (`/collections.json`): Barça 6.847, Bayern 3.572, Liverpool 1.580, Spanien 1.577 Artikel,
  also vollständig abrufbar statt Suche bei gekapptem Katalog (VFA braucht im Gesamt-Run über 1 Std.)
- `GITHUB_TOKEN` darf `workflow_dispatch` auslösen (Doku), trotzdem bleibt eine externe Uhr sinnvoll
  (GitHub-Zeitpläne bis über 6 Std. verspätet). GitHub-Nutzungsbedingungen: Actions für Softwareprojekte,
  geringe Last wird toleriert → keine Dauer-Runner, Last niedrig halten
- Drelife: offizielle Barça-Second-Hand-Plattform (angekündigt 04/2026), noch kein Shop gefunden, beobachten

Vorgeschlagener Plan: Stufe 1 Fundament (Daten-Branch, erst speichern dann pushen, ehrliche Quellenwerte inkl.
403/Bestandseinbruch, Vertragstests für Anbindungen, feste Paketversionen, Lebenszeichen im Dashboard,
Token-Ablauf-Erinnerung cron-job.org ca. 04.10.2027, Module). Stufe 2 Neuheiten-Radar (alle 30 Min. neueste
Artikel aller Shopify-/Woo-Shops über die bestehenden cron-job.org-Starts), Kollektionen statt Suche,
Prüfen vor dem Push + "warum Treffer"/Sicherheit, Vereinsfilter mit Tags/Kategorie. Stufe 3 eBay Browse API
(Nutzer legt Entwicklerkonto an), Web Push aus der Dashboard-App statt ntfy (erst parallel), Ein-Tipp-Aktionen
per GitHub-Schlüssel nur auf dem Handy; cron-job.org bleibt. Vinted/Kleinanzeigen/Depop: nur App-Suchaufträge (15.10.2026 erneut geprüft: robots.txt von vinted.de und kleinanzeigen.de
sperren alle Bots mit `Disallow: /`, keine offene Such-Schnittstelle, also weiterhin nicht automatisch)

## Offene Punkte (Priorität von oben nach unten)

1. ~~Quellen-Status prüfen~~ erledigt mit dem Gesamtlauf am 01.10.2026 10:27 Uhr (ca. 22 Min. mit
   Drosselung, kein einziges 429): 41/44 Shops ok, CFS 1.532, ReShirt 5, Swiat 111, FYJ 3.777.
   House of Football Shirts deaktiviert: laut Startseite "In-store only in The Hague", alle
   Shopify-Endpunkte leer. Saturdays Football, Vintage Football Area und
   Vintage Football Shirts enden bei 25.000 Produkten (Shopify liefert max. 100 Seiten, neueste zuerst).
   **Nicht unkritisch:** ältere, noch verfügbare Artikel fehlen (z. B. Thiago Bayern 19/20 bei VFA,
   eingestellt 02/2024). Früher fing FYJ das auf. Seit 01.10.2026: bei gekapptem Katalog zusätzlich
   `shopify_search` für alle Suchbegriffe
2. **Feedback des Nutzers** zu den Erstlauf-Treffern einholen (Fehltreffer? Verpasstes?) und
   Matching nachschärfen. Bekannte Schwächen: "de Jong" ohne Vornamen kann Luuk/Nigel sein;
   "Llorente" + Spanien kann Fernando sein; Reissues werden mitgenommen und nur markiert
3. **Währungen**: größtenteils umgesetzt (01.10.2026). Shopify-Währung per `/cart.js` je Shop im
   Gesamtlauf, gemerkt in `status.json` unter `currencies` (überschreibbar mit `waehrung:` in
   shops.yaml); EZB-Kurse über `api.frankfurter.dev`, zuletzt bekannte Kurse als Fallback;
   `parse_price()` erkennt Codes und £/€/zł/$. Offen: "$" wird pauschal als USD gelesen;
   CFS zeigt Preise je nach Abruf-Standort in anderer Währung, im Blick behalten.
   **Shopify Markets:** der GitHub-Server (USA) bekam US-Preise in USD (VFA: 93 $ statt 79,99 €).
   Deshalb Cookie `localization=DE` in jeder Session (`BUY_COUNTRY`), `/cart.js`-Währung wird
   in jedem Lauf neu gelesen
4. ~~Dashboard per GitHub Pages~~ umgesetzt (01.10.2026): Nutzer hat entschieden, das Repo
   öffentlich zu machen (Pages wäre auch mit Pro öffentlich erreichbar, öffentliches Repo spart
   außerdem Actions-Minuten). Push-Links zeigen per `DASHBOARD_URL` aufs Dashboard
5. **Wix-Shops anbinden:** The Football Boutique und Throwback Jerseys NZ (beide `plattform: aus`).
   Throwback NZ droppt **jeden Freitag 20:00 NZ-Zeit** (aktuell Fr 07:00 UTC wegen NZDT, ab April
   08:00 UTC). Danach Extra-Lauf kurz nach dem Drop einplanen, Zeitzonenwechsel beachten
6. Optional direkte Anbindung der FYJ-gedeckten Shops (We Love Football Shirts seit 02.11.2026 über
   Lightspeed; Classic-Shirts ist IdoSell, angebunden), weil FYJ nur
   nächtlich aktualisiert
7. **Adaptiver Zeitplan** aus dem Drop-Rhythmus: Drop-Shops nur kurz nach ihrem typischen Drop
   gezielt prüfen, "laufend"-Shops im Schnellcheck, "ruhig" nur nachts. Erst ein paar Gesamtläufe
   Rhythmus-Daten ansehen und mit dem Nutzer abstimmen. Für Woo/CFS/FYJ gibt es keine
   Zeitstempel, dort müsste man neue Produkt-IDs selbst mitzählen
8. Backlog: Social-Media-Accounts der Shops auf Drop-Ankündigungen beobachten (Nutzer: eher später)
9. **eBay gebaut (08.10.2026)**, `trikot/ebay.py`, eigener Bereich (Reiter "eBay" in der App, `#ebay`), Tests
   `tests/test_ebay.py`. Nutzer: Standorte EU und Ukraine, Auktionen mit Sofort-Kaufen erlaubt (Kennzeichen), nur XL/XXL.
   **UK seit 03.11.2026 raus** (Nutzer: teils 50 € Trikot plus 40 € Versand und Steuern, "No-Go"): `WHERE` ohne UK, gemerkte
   UK-Treffer löscht der nächste eBay-Run, Standort GB wird auch in der EU-Suche nicht aufgenommen. Gilt nur für eBay, die
   direkt angebundenen UK-Shops bleiben. Angaben zu UK weiter unten sind Historie.
   Suchen als Oder-Gruppen in `watchlist.yaml` → `ebay.suchen` (Kategorie DE 179288 "Fußball-Trikots", UK 53597 "Football
   Shirts"), Verkäufer ab 10 Bewertungen und 97 %. Größe aus Titel oder Merkmal "Größe/Size" (Einzelabruf, gemerkt).
   Radar alle 30 Min. im Drop-Run (neueste je Gruppe und Standort, ca. 24 Abrufe), Gesamt-Run komplett (bis 20 Seiten),
   seit 09.10.2026 tagsüber zusätzlich komplett alle 5 Std. (`EBAY_FULL_H`, ca. 500 Abrufe), weil das alle Treffer auf
   einmal bestätigt (Probelauf: 654 Treffer, einzeln wäre fast das Tageslimit weg). Erste komplette Suche übernimmt still
   (`status.json` → `ebay.voll` fehlt). Einzelbestätigung nur noch nach 5,5 Std. ohne Bestätigung, beendete gelöscht.
   **09.10.2026 Tageslimit gerissen (4.641 Abrufe, App danach leer):** `ebay.voll` wurde nur bei vollständiger Suche
   gesetzt, "2004 bis 2006" hat aber mehr als 20 Seiten, also lief bei jedem Drop-Run erneut eine komplette Suche.
   Jetzt: `voll` immer vermerken, Vollständigkeit je Gruppe (`gruppe` am Treffer, `done_groups`; nur deren fehlende
   Treffer werden einzeln geprüft), Kontingent vor jeder Suche bei eBay abfragen (`Ebay.quota`, Analytics
   rate_limit, sonst eigene Zählung), Tag nach Pazifik-Zeit (`EBAY_TZ`, so zählt eBay), unter 700 übrig nur Radar,
   unter 80 Pause, Einzelbestätigungen begrenzt auf das, was übrig ist Zustand `state/ebay.json` verschlüsselt (Schlüssel
   aus `EBAY_CLIENT_SECRET`, neuer Secret = Neustart mit stiller Übernahme), App-Daten `ebay.json` je Gerät verschlüsselt
   (Geräteschlüssel per Issue Label `ebay`, `status.json` → `ebay.geraete`), Dashboard-Workflow kopiert sie mit. Die App
   zeigt nur Treffer, die vor höchstens 6 Std. bestätigt wurden. Pushes: Thiago/Sondertrikots einzeln mit eBay-Link, Rest
   gebündelt (#ebay). UK/Ukraine mit geschätztem Endpreis (`landed`), Preisgrenze auf Endpreis plus Versand.
   Abrufe pro Tag in `status.json` → `ebay.abrufe` (Grenze 4.500). In Logs nie eBay-Inhalte ausgeben, nur Zahlen.
   Melden/Ausblenden im eBay-Reiter: Issue ohne Titel, Link, Preis (öffentlich!), nur `id: ebay:<Hash>`, Grund, Kommentar,
   Labels; `ebay.run` löscht den Eintrag und sperrt Titel+Preis gegen Neueinstellen (`gemeldet`). Neues Gerät:
   `rewrite_app` schreibt die App-Daten sofort. App lädt eBay-Daten beim Öffnen neu (spätestens nach 2 Min., im
   Wartezustand nach 15 s), "Schlüssel erneut schicken" nutzt den vorhandenen Schlüssel. `#ebay` hat eine Mindesthöhe
   (iPhone verschob die untere Leiste, wenn die Seite kürzer als der Bildschirm wurde)
   Filter und Sortierung im eBay-Reiter (10.10.2026): dieselbe Steuerung wie bei den Shops (Suche, Wichtig/Neueste/
   Preis, Größe, nur neu), eigene Kategorie-Chips (`st.ebLabels`, `buildChips`/`chipState`), Standort statt Shop
   (`st.ebLand`: EU, UK, Ukraine), Preis-Sortierung nach Endpreis plus Versand (`gesamt`)
   **Aus Meldungen vom 08.10.2026** (6x Fälschung, v. a. Henry/Arsenal T90 und Fake-Flocks, 2x schlechter Zustand,
   1x "verschickt nicht nach DE"): `fake_suspect` (Saison bis 2016, Zustand neu 1000/1500, unter 120 €) fliegt raus,
   bei Thiago nur Kennzeichen "FAKE?" (`verdacht`); neue Treffer vor der Push per getItem geprüft (`still_available`,
   `ships_to_de` über shipToLocations), Einzelabruf für die Größe wird dafür wiederverwendet. Zustand ist per Text
   nicht verlässlich filterbar
   Vorher, der Plan: Browse API `item_summary/search` (Application
   Token per client credentials, Secrets `EBAY_CLIENT_ID`/`EBAY_CLIENT_SECRET`), zwei Suchen je Begriff: EBAY_DE mit
   `buyingOptions:{FIXED_PRICE},itemLocationRegion:EUROPEAN_UNION,deliveryCountry:DE` und EBAY_GB mit
   `itemLocationCountry:GB,deliveryCountry:DE` (UK markiert, Zoll/MwSt. geschätzt: bis 150 € eBay-MwSt. + 3 € Pauschalzoll
   seit 01.07.2026, darüber 12 % Zoll + 19 % EUSt.). Auktionen raus (auch mit Sofort-Kaufen-Option). `sort=newlyListed`
   im Radar, nachts komplett; vor dem Push `getItem` (getItems ist Limited Release). Weg = nicht mehr in der Komplettsuche
   bzw. getItem 404/nicht verfügbar. Keine Verkäufernamen speichern (Opt-out der Account-Deletion-Benachrichtigung).
   **Test 08.10.2026 (Run 37770484213): Token, search und getItem laufen in Produktion ohne Partner-Antrag.** Befunde:
   EUROPEAN_UNION liefert nur EU-Standorte (DE, PL, FR, IT, ES …), CONTINENTAL_EUROPE enthält auch GB und UA (nicht
   nutzen); EBAY_GB mit itemLocationCountry:GB liefert GBP-Preise; "AUCTION+FIXED_PRICE" kommt trotz Filter vor (im Code
   raus); "thiago trikot" und "thiago shirt" liefern verschiedene Mengen (Begriffe je Sprache nötig); getItem hat
   estimatedAvailabilities und localizedAspects (Größe), kein itemEndDate bei Festpreis. Budget ca. 3.000 von 5.000 Abrufen/Tag
   **Lizenz (API License Agreement, gelesen 08.10.2026), daraus Pflichten:** angezeigte Angebotsdaten höchstens 6 Std. alt
   (§8.1c, nachts zwischen den Runs beachten), nicht mehr öffentliche Inhalte löschen (§8.1b), Zwischenkopien löschen,
   sobald unnötig (§3.1b), öffentliche Anzeige nicht mit Nicht-eBay-Inhalten mischen (§8.1b), eBay-Inhalte nicht
   verbreiten/veröffentlichen (§9.7, §17 vertraulich), keine Statistiken daraus (§8.1d), keine Nutzer-IDs speichern (§8.2.1),
   kein KI-Training (§9.10), keine öffentlichen Aussagen über das Developer Program (§18), Schlüssel geheim (§3.2).
   Plan deshalb: eBay-Daten nie im Klartext im öffentlichen Repo (verschlüsselt, Schlüssel nur als Secret und auf dem
   Handy des Nutzers), eigener eBay-Bereich in der App, Anzeige nur bis 6 Std. nach letzter Bestätigung, beendete
   Angebote löschen (nur Hash der Artikelnummer gegen Doppel-Pushes)
10. **Backlog (Nutzer 05.10.2026): eBay** über die offizielle Browse API (kostenlos, 5.000 Abrufe/Tag, Nutzer bräuchte
   ein eBay-Entwicklerkonto). Eine eigene "bequeme" Lösung später finden. eBay-Suchseiten blocken (403), nicht umgehen

## Bekannte Rahmenbedingungen

- **GitHub-Cron ist sehr unzuverlässig**: am 02.10.2026 startete der Gesamt-Run für 03:30 UTC erst
  um 09:58 UTC, der Schnell-Run 07:45 UTC fiel ganz aus. Für Drops externer Trigger nötig
  (cron-job.org → `workflow_dispatch` mit Fine-grained Token: Repository access "Only select
  repositories" → trikot-tracker, Permission "Actions: Read and write", Ablauf 1 Jahr mit
  Erinnerung). Einrichtung macht der Nutzer selbst (Token nie in Chat, Code oder Logs)
- The Third Kit liefert seit 02.10.2026 aus GitHub heraus nichts mehr (lokal ok), vermutlich Sperre
  für Rechenzentrums-IPs. Allgemein: Shops mit Fehler im letzten Gesamt-Run deckt FYJ wieder ab
- **Stabilität (08.10.2026)**: `git push` im Workflow mit 5 Versuchen (`.github/pushen.sh` über `BASH_ENV`; am
  07.10.2026 scheiterten zwei Runs an "Internal Server Error" von GitHub beim Push). Netzaussetzer (Timeout,
  Verbindung) in Drop-/Radar-Runs erst ins Fehler-Log, wenn derselbe Shop auch im Run davor ausfiel
  (`lauf.net_error`, `status.json` → `netzfehler`), Wiederholung nach 3 und 10 s. Woo bis 300 Seiten
  (`WOO_PAGE_CAP`, vorher 60: Maglie Calcio Vintage hat 6.458 Artikel). 404 der Shopify-Probe bei Woo-Shops
  nicht mehr als Auffälligkeit. Concurrency je Daten-Zweig (`trikot-tracker-daten`), Probeläufe auf `daten-test`
  laufen parallel
- GitHub-Störung bei Actions am 05.10.2026 21:11 bis 0:49 Uhr: Jobs bekamen keinen Rechner, wurden nach 15 Min.
  abgebrochen (Runs "failure"/"cancelled" ohne Schritte, deshalb nicht im Fehler-Log). Bei solchen Ausfällen zuerst
  githubstatus.com prüfen
- **04.11.2026:** Trikot Store (trikotstoremsz.de, Karlsruhe, Shopify, Nutzer) aufgenommen. Versandkosten von UK-Shops: `versand:` in
  shops.yaml (nur was der Shop selbst nennt, Nutzer: "wenn du eine Info hast"), Kachel "🚚 £20". Bisher: Football Finery £20
  (Deutschland unter 1 kg), Cult Kits ab £14.95, Vintage Football Shirts £9.99. Zoll/EUSt. nicht eingerechnet, nur im Hinweis.
  First 11 und Legacy versenden aus den Niederlanden, also ohne Zoll
- **Recherche 02.11.2026** (Nutzer: "Portfolio erweitern"): neu Studio Football Shirts (NL, Shopify), Classic Football Kit
  (UK, Chesterfield, Shopify, ca. 17.000 Artikel), Memoria (FR, Shopify, auch Neuauflagen, die `nachbau` aussortiert), Saving
  Football Shirts (London, Wix, viel unter £50, 4.700 Artikel); Retro Football Shirt Store von FYJ auf `wix` umgestellt
  (2.600 Artikel). Topbinz seit 23.10.2026 aus GitHub 403 (lokal 200), daher `plattform: fyj`. Geprüft und verworfen:
  fodboldshoppen.dk (allgemeiner Sportshop), retrotrojer.dk (= Retrotrøjer), legendsfootballshirts.com (Ägypten),
  vintagesportsfashion.com (allgemeine Vintage-Sportmode), 201retrokits (US). We Love Football Shirts seit 02.11.2026 direkt
  (siehe Lightspeed). Noch offen: ClassicShirts-FC (Ecwid), The Hoff Classics (System unklar). FYJ-Händler, die nicht bei uns
  sind und nicht taugen: 7sorelle.it und essexdesignerbrands.co.uk (offline), yaelitomix.com (Shop geschlossen)
- **Push-Diagnose 02.11.2026:** Nutzer bekam scheinbar keine Pushes, obwohl alle Runs verschickten ("Postausgang: N
  verschickt") und Apples Dienst annahm. `send_outbox` schreibt seitdem je Versand Dienst und Antwort ins Log
  ("App-Push: web.push.apple.com HTTP 201 ×2"), nie die Abo-Adresse. Ursache lag also auf dem Gerät (Mitteilungen, Fokus)
- trikotwahnsinn.de (Nutzer 20.10.2026): Cloudflare sperrt jeden automatischen Abruf (403 "Attention Required", sogar
  robots.txt), nicht bei FYJ, also nicht anbindbar
- Nostalgic Football Shirts: Artikel stehen vor dem Drop schon mit `published_at` im Katalog, der Shop ist aber per Passwort
  zu (401) und öffnet erst zur Drop-Zeit (17.10.2026: eingestellt 11:33, offen kurz vor 16 Uhr, Treffer 16:08). Der gemessene
  Rhythmus (Sa ca. 11:40) zeigt also das Einstellen, nicht die Öffnung; das Radar fängt die Öffnung trotzdem
- footballcat.eu (Drop Sa 16 Uhr laut Nutzer): JS-Bot-Schutz ("challenge_passed"-Cookie), wird
  **bewusst nicht umgangen**, nicht bei FYJ. Nur per Instagram/Newsletter verfolgbar
- **Topbinz seit 05.10.2026 direkt** (vorher 403): ShopWired, `plattform: html` mit Suche, Zustand aus "Condition rating - GOOD" (seit 06.10.2026), Neuheiten-Seite `/new-in` (Radar und Drop-Run lesen nur diese), `pause: 10` (robots.txt Crawl-delay 10), `schnellcheck: nein` (Schnell-Run dauerte 14 Min.). Drop Fr 19 Uhr laut Nutzer. first11shirts.com laut Nutzer ebenfalls Fr 19 Uhr (feste Drop-Zeit),
  letzte Neuzugänge aber Do 01.10. gegen 21 Uhr, Rhythmus beobachten
- Geplante Workflows werden nach 60 Tagen ohne Repo-Aktivität deaktiviert; die Commits des
  Trackers zählen als Aktivität
- Höflich bleiben: 2 Sekunden Pause pro Shop, max. 8 Shops parallel. Nutzer will lieber langsame
  Läufe (auch über Stunden, nachts) als Sperren riskieren. Schnellcheck deshalb nur 3x täglich,
  er ist mit ca. 400 Shopify-Anfragen pro Lauf (13 Begriffe x 27 Shops) der größere Lastfaktor
- **Shopify drosselt pro IP über alle Shops hinweg** (Cloudflare davor, festgestellt 01.10.2026):
  8 Shops parallel ergaben nach ca. 1 Min. flächendeckend HTTP 429, danach blieb der
  Python-Client an der IP minutenlang gesperrt (curl nicht). Deshalb `SHOPIFY_GATE`: gemeinsamer
  Mindestabstand `SHOPIFY_INTERVAL` für alle Shopify-Abrufe, bei 429 pausieren alle. Bleibt es bei
  429, gilt der Shop als "unvollständig" (früher wurde das still als Katalogende gewertet)
  und eine bekannte Plattform wird nicht mit "unbekannt" überschrieben
- Marktplätze (eBay-Händler, Depop) werden bewusst nicht abgefragt; dem Nutzer wurde empfohlen,
  dort in den Apps Verkäufern zu folgen bzw. gespeicherte Suchen anzulegen

## Gesamtprüfung 10.11.2026 (Code, Sicherheit, Abläufe, App)

- Behoben: (1) Mindestnote griff nicht, wenn die Note nur auf der Shop-Seite stand (Classic-Shirts, FYJ): Push kam trotzdem,
  Eintrag wurde vergessen und beim nächsten Fund erneut gemeldet. Jetzt `aussortiert` = `lauf.WORN`, Eintrag bleibt gemerkt
  (`mark_worn`). (2) eBay-Pushes standen zwischen Speichern und Versand im Klartext im öffentlichen `postausgang.json`:
  jetzt verschlüsselt (`push(..., geheim=True)`, `webpush.VAPID_PUBLIC`, lesbar nur im Schritt "Pushes senden"), im
  Probelauf nicht im Log. (3) Nur http(s)-Adressen kommen in die Daten und als Link in die App (`web()` in index.html).
  (4) Unvollständiges Push-Abo stoppt den Versand nicht mehr. (5) `parse_price` nimmt nur echte Währungscodes ("Von 45 €"
  wurde Währung "VON", Preisgrenze griff nicht). (6) Leverkusen grundsätzlich raus (Meldung #130)
- Neu `tests/test_ablauf.py`: spielt ganze Runs durch (`main`), vorher waren nur die Bausteine getestet
- Offen, bewusst nicht geändert: Push-Abo oder Geräteschlüssel geht verloren, wenn der Run nach dem Schließen des Issues
  scheitert (neu aktivieren); `aussortiert` durch Shop-Sperre bleibt nach Entsperren hängen; App lädt treffer.json doppelt
  (Pages und Daten-Zweig, je ca. 360 kB); keine Content-Security-Policy möglich ohne Umbau der Inline-Skripte; kleine Schrift
  (10,5 bis 11 px bei Badges, Zustand, Größe); Handy-Layout in dieser Prüfung nicht getestet (Fenster ließ sich nicht
  schmal stellen); Meldungen #125/#127 (eBay, Flock nicht erkannt bzw. Spieler ohne Flock) ohne Regel

## Zweite Prüfung 11.11.2026

- Korrekturen vom 10.11. laufen im Betrieb (eBay-Push verschlüsselt im Postausgang gesehen). 3 Runs am 11.11. 21:20 bis
  21:45 Uhr "startup_failure" ohne Job (GitHub-seitig, danach wieder normal)
- **Abbruch beim Blättern** (`quellen.gemeinsam.page_failed`, `Http.abgebrochen`): Woo, Shopify, Lightspeed werteten eine
  Fehlerseite (403, 429, 5xx) als Katalogende. Football & Vintage Amsterdam: Seite 2 mit 403, 100 statt 657 Produkte. Jetzt
  im Gesamt-Run Fehler "unvollständig, Abruf brach nach N Produkten ab", damit nichts fälschlich als "weg" gilt
- **Flock-Pflicht braucht einen Namen** (Meldungen #131 "Flick blöd", #133 "Kein Name beim Flock"): `Matcher.has_name`,
  Nummer allein zählt bei `fremdflock: pflicht` (T90, WM 2006, HSV) nicht mehr. Name = Sternchen, Namenslisten oder
  unbekanntes Wort direkt an der Nummer (`NUM_RX`, `NO_NAME`)
- **Fremdflock auch ohne #** ("Away 5 Hummels" kam als Bayern Away 18/19): `_name_at_number` in `foreign_flock`; Kader
  von Bayern 18/19, Inter 04-06 und 19-22, Holland 2010 in `fremdflock.namen`. "(2XL)" ist keine Rückennummer
  (Vergleich über alle 1.325 gespeicherten Treffer: nur passende fallen raus, kein Thiago- oder Barça-Treffer)
- Handy-Layout getestet (App in einem Rahmen mit 390 x 844, so greifen die Handy-Regeln): kein seitliches Scrollen, Leiste
  bleibt beim Scrollen und in allen Reitern unten, Eingaben 16 px, keine Skriptfehler. Knopf "gesehen" hat jetzt eine
  größere Tippfläche

## Meldungen und Recherche 19.11.2026

- Henry nur bis 2007 (Ausschluss 2011/12, Leihe mit der 12; Meldung #135), Juventus-T90 ohne "Juve Stabia" (#141),
  Valencia-T90 nur Heim (Auswärts 04/05 ohne T90-Design, #136, Aimar). Einzelfälle ohne Regel: #134 Classic-Shirts
  "2010-11 NETHERLANDS SHIRT XL" ist Auswärts (Seite nennt nur Nike-Code 376907-105, Endung 105 = weiß), #137 falscher
  Flock (CFS), #138 schiefer Flock, #143 eBay-Fälschung, #144 eBay doppelt
- **shirt-scout.com** (NL, Aggregator): 240 von 240 Stichproben sind eBay-Angebote (EU, UK, USA, über Partnerlinks),
  keine Shops. Nichts zu übernehmen, eBay läuft bei uns über die offizielle Schnittstelle
- **thosedays.com**: seit 24.11.2026 angebunden, siehe Abschnitt "Those Days" unten

## Black Friday, neue Shops, Meldungen 24.11.2026

- **Aktionen** (`aktion: {text, bis}` in shops.yaml, `berichte.active_deals`, Export `aktionen`, App-Badge "🔥 −20 %" bzw.
  "🔥 BIS −50 %" auf dem Bild, ganzer Text im Melde-Fenster; nach "bis" automatisch weg, App prüft das Datum zusätzlich).
  Preise in der App sind ohne Abzug, die Preisgrenze rechnet ohne Aktion. Scan 24.11. über alle 111 Startseiten
  (Skript im Verlauf: Startseite laden, "black friday|black week|cyber" suchen): 20 Shops mit Aktion, 18 eingetragen (meist
  bis 01.12.2026). Nicht eingetragen: Topbinz (kündigt nur an), To The Jersey (Aktion lief am 02.11. eine Woche),
  Football Legends Kits (nur für Newsletter-Abonnenten vorab), Kickoff Vintage (Pop-up in Berlin). Codes: Football Second
  Hand BLACKWEEK (27. bis 29.11.), Buy Sell BLACKFRIDAY20, Retrotrøjer BLACK, Vintagescore BLACK20
- **Neue Shops** (Recherche über Suche und das Shop-Verzeichnis footyheadlines.com/stores): Secondfootballshirts (DK,
  Shopify, 1.700+ Originale), Mezek (HU, Shopify, HUF), Football Shirt Paradise (NL, Shopify), Kultkits (DE, Shopware 6,
  `plattform: html`, Suche `/search?search={q}`, Links `a.product-name`; Titel ohne Saison, also nur Spieler-Treffer).
  Verworfen: Matchwinner (Geschenkartikel), Retro NUFC/EH Retro Kits (UK, ein Verein), Tacchettee (Merch), Eternal Pitch und
  Retrofootball.co.uk (Neuauflagen), Foot & Loot/Mystique (Mystery-Boxen), vintagefootballshop92 ("Replica Kits"),
  Le Parc à Maillots (Neuware). Lokal antworten Shopify-Shops nach ein paar Abrufen mit 429 (eigene IP), aus GitHub ok
- Meldung #145: "youths" ist Kindergröße. Inter-Probe über FYJ 24.11.: weiterhin kein unbeflocktes Inter 2004-06 in XL/XXL
  (nur L: Topbinz £262), Inter Away 21/22 bei CFS in XL (7/10, £79.99) ist in der App

## Those Days (24.11.2026)

- Nutzer: "glaub da geht einiges, probier bitte intensiv". Marktplatz für Sammler aus Europa (4.873 Trikots, davon 1.684 in
  XL/XXL, Echtheit laut Seite von Those Days geprüft, viele Verkäufer versenden nur in EU/Norwegen). Seiten nur per Skript
- **Unsichtbarer Browser** (`plattform: thosedays`, `trikot/quellen/thosedays.py`, Playwright 1.64.1, Chromium Headless
  Shell): Übersicht `/browse?size=XL,XXL&sort=newest` (Filter "Men's"), scrollen bis alles geladen ist (24 Karten je
  Nachladen, `MAX_FULL` 120), Karten per JS lesen: Titel (Flock als "[#10 TOTTI]", wird zu "TOTTI #10"), Größe, Zustand,
  Preis (reduziert eine Ebene tiefer: `<div><p>€75 .96</p> €94.95 -20%</div>`). Bilder/Schriften werden nicht geladen.
  Gesamt-Run alles (lokal ca. 2 Min.), Schnell-Run nur die neuesten (`MAX_FAST` 4 Nachladungen), Drop-Run/Radar nicht.
  Workflow-Schritt "Browser für Those Days" (nur full/priority, `continue-on-error`); fehlt der Browser, Fehler im
  Fehler-Log, Run läuft weiter. Nicht `pruefen` setzen: die Produktseite hat im HTML keine Daten, die Seitenprüfung würde
  scheitern und die Push 24 Std. zurückhalten. Die interne Datenschnittstelle (Supabase) bewusst nicht nutzen
- Erste Probe 24.11.: 14 Treffer, u. a. Barça 08/09 Away XL 50 € (Spanien), Inter 04/05 Home ohne Flock XL, Barça 12/13
  Away, 11/12 Home, Henry Arsenal 02/03, Xabi Alonso Real 10/11. Beim ersten Gesamt-Run still übernommen (neue Quelle)

## Fehlende Produktbilder (26.11.2026)

- Nutzer: "immer häufiger fehlen die Produktbilder". Alle 354 Treffer hatten eine Bildadresse, 14 davon lieferten 404 (alle
  Shopify: Secondhalf 6, First 11 3, Cult Kits 2, Football Finery 2), die App zeigte dort den Platzhalter 👕. Ursache: das
  Bild wurde nur bei der ersten Sichtung gespeichert, Shops tauschen aber Fotos aus. Seitdem erneuert jede Sichtung aus
  derselben Quelle das Bild (`lauf`, gleiche Stelle wie der Titel), Favoriten-Kopien übernehmen das neue Bild aus den
  aktuellen Daten. In Chrome mit Handy-Maßen luden sonst alle Bilder (310 von 320, die 10 übrigen = die kaputten Adressen).
  Bulishirts (Wix) liefert Bilder als `application/octet-stream`, Browser zeigen sie trotzdem an (nicht auf dem iPhone geprüft)

## Shop-Recherche 26.11.2026

- Neu: Le Maillot Vintage (FR, Shopify), Vintage Football Jerseys (UK, Shopify). FYJ-Händlerliste ausgeschöpft (alle 14
  fehlenden schon früher verworfen). Geprüft und verworfen: classicfootballkit.fr (gleicher Bestand wie Classic Football
  Kit UK), Trincamp (FR, fast nur Saint-Étienne), Friptadium (Kleiderboxen für Wiederverkäufer), boutique.so (So-Foot-Merch),
  borisshirts.hemsida24.se (privater Sammler, Baukasten-Seite). Suchen in PL, PT, ES, SE/DK, IT lieferten nur eBay-Verkäufer,
  Neuware (Decathlon/COPA, Futbol Emotion) oder Shops, die wir schon haben. Der Markt ist mit gut 120 Shops weitgehend abgedeckt
- Quellen vom 24.11. laufen: Those Days 1.861, Secondfootballshirts 2.024, Mezek 2.213, Football Shirt Paradise 467, Kultkits 31
- Trikotlab (trikotlab.de, DE, Shopify) auf Wunsch des Nutzers am 26.11.2026 aufgenommen: kleiner Händler, ca. 90 gebrauchte
  Trikots (30 bis 55 €), viel Bundesliga/DFB, Größe im Titel, beim Aufnehmen kein passender Treffer

## Black Friday, Teil 2 (26.11.2026)

- **Zeitweise Preisgrenze** (Nutzer: "zeig mal temporär alle für bis zu 175 euro"): `preisgrenze.zeitweise: {max_eur: 175, bis:
  "2026-12-01"}` in watchlist.yaml, `preise.effective_pg` rechnet sie beim Laden ein (gilt für Shops, eBay und App gleich),
  danach automatisch wieder 150 €. Ändert sich die Grenze selbst, gibt es keine "Jetzt unter der Preisgrenze"-Pushes
  (`status.json` → `preisgrenze`, sonst eine Push je Trikot zwischen 150 und 175 €). eBay speichert Angebote über der Grenze
  nicht, die zwischen 150 und 175 € kommen dort also als neue Treffer (gebündelte Push möglich). Nach dem 01.12. den Eintrag
  `zeitweise` löschen
- Aktion 20 % bei Classic Football Shirts und Topbinz laut Nutzer (bis 01.12.)
- **"Alle Shops"** in der App (aufklappbarer Bereich unten über dem Quellen-Status, Export `shops` in treffer.json: alle
  nicht gesperrten, nicht abgeschalteten Shops mit Link): erst "Gerade mit Aktion" (🔥 Text), dann alle alphabetisch, Neukunden-
  Rabatt mit 🏷
- 26.11. abends: "Alle Shops" war leer, weil die App-Seite sofort neu war, die Daten aber erst mit dem nächsten Run (Code-Push
  21:36, erster Run mit neuem Code 21:50). Leere Liste zeigt jetzt "Die Liste kommt mit dem nächsten Run". Aktion mit Startdatum
  (`aktion.ab`, App blendet ab dem Tag ein): Mr.Skully 25 % ab 27.11. laut Nutzer. Fehlende Bilder bei First 11, Secondhalf, Cult
  Kits: zuletzt im Gesamt-Run 26.11. 5:38 gesehen, also vor der Bild-Korrektur, der Gesamt-Run 27.11. tauscht sie aus. The 12th Man
  Retro: neuer Artikel ohne Fotos ("…-copy"), kommt mit, sobald der Shop Fotos ergänzt

## Rabatte im Preis (27.11.2026)

- Nutzer: "rechne die alle direkt rein auf die preise". `aktion.prozent` (fester Wert, gilt zwischen `ab` und `bis`) und der
  erste Prozentwert aus `rabatt:` (Neukunden/Newsletter, abschaltbar je Shop mit `rabatt_einrechnen: nein`) werden vom
  Euro-Preis abgezogen, nicht addiert, der höhere zählt (`preise.shop_discounts`, `discount_for`, `net_eur`; Zuordnung per
  Shopname und Domain, also auch FYJ-Treffer). Gilt für Preisgrenze (Backend `too_expensive`, App `limitFor`), Sortierung und
  App-Preis. Export: `eur` = nach Rabatt, `eur_voll` = laut Shop, `abzug` {prozent, art: aktion|neukunden, text}. App zeigt
  den Shop-Preis durchgestrichen mit 🔥/🏷 und Prozent. `preis` und Preissenkungen bleiben roh (keine Fehl-Pushes "Preis
  gesenkt"). Favoriten merken den Preis ohne Rabatt. Staffeln und "bis zu" ohne `prozent` werden nicht eingerechnet
  (First 11, Legacy, Secondhalf, Shorty, Trikotstoff); RetrOriginal 15 % und Football Idiots 10 % = Wert für ein Trikot
- Liste des Nutzers vom 27.11.: Classic11 20, Cult Kits 20, Your Vintage Football Kit 20 (plus 10 Newsletter), Football
  Finery 15, Football Legends Kits 25, Football Shirt Collective 20, Football Shirt Paradise 10 Newsletter, Football Thrift
  Shop 20, Full Time Fits 25 ("Full Time Futs"), Futmaniacos 25 (statt 15), Kit Launch 10, Kultkits 10, Le 7 Sorelle 15 (bis
  150 €, darüber bis 50 %), Memoria 25, Original Football Shop 20, The Soccer Archive 20, Top Vintage Football Shirts 25,
  Vintage Kit Co 20 ("Vintage co uk"), Vintage Football Area 20. "Devoetbal 10 % Newsletter" nicht eingetragen
  (devoetbaltempel.nl ist kein eigener Shop bei uns, gleicher Bestand wie The Football Temple)
- **Push-Welle behoben:** nach der zeitweisen Grenze 175 € kamen am 26.11. abends 63 und am 27.11. früh 18 "Jetzt unter der
  Preisgrenze", obwohl still gedacht. Grund: `grenze_neu` wurde im ersten Run nach der Änderung vermerkt (Drop-Run), die
  Trikots sah aber erst der Gesamt-Run. Jetzt werden bei geänderter Grenze oder geänderten Rabatten (Fingerabdruck in
  `status.json` → `preisgrenze`) alle gemerkten Treffer still neu eingeordnet
- Vintage Football Jerseys stand doppelt in shops.yaml (seit 26.11.), entfernt; Test gegen doppelte Namen und Domains
- Nach dem 01.12.: `prozent`-Aktionen laufen von selbst aus (Preise springen zurück, Trikots über der Grenze verschwinden still)
- 27.11. nachmittags: zeitweise Grenze 175 € auf Wunsch des Nutzers wieder raus (zurück auf 150 €, Rabatte bleiben
  eingerechnet). Zählung auf den Daten: 364 Treffer bis 150 € ohne Rabatt, 395 mit Rabatt (+31, v. a. Classic Football Shirts 9,
  Classic11 6), 480 bei 175 € mit Rabatt

## Status 18.12.2026

- Neu: Trikolinis (trikolinis.com, Heinsberg, Shopify, seit 11/2026, ca. 200 Originale, 65 in XL/XXL, Probelauf ohne Treffer).
  Websuche nach weiteren Shops ergab nur eBay-Verkäufer und bekannte Shops
- 1Klopp Shop (TLS-Fehler seit 09.11., 600 Einträge im Fehler-Log), Vintage Kit Co (TLS seit 27.11.) und The Third Kit
  (HTTP 202 seit Oktober) auf `plattform: fyj`. Beide TLS-Fehler auch lokal ("handshake failure"), also beim Shop
- **Classic Football Shirts aus GitHub gesperrt (403) seit 15.11.2026**, aktuell 0 CFS-Treffer in der App, CFS fehlt bei FYJ.
  Cloudflare wird nicht umgangen; Nutzer muss CFS selbst im Blick behalten (App/Newsletter des Shops)
- Meldungen #148 bis #160 fast nur Zustand/Flock (VFA, Kick It, Trikotparadies, Those Days), nicht per Text lösbar. #149
  Those Days "Fan Shirt" (Barça 09/10) als unpassend gemeldet, Einzelfall. Push-Abo am 14.12. erloschen, Nutzer hat neu
  aktiviert (#154). 44Trikots über die Fundgrube aufgenommen (#158), läuft mit 740 Artikeln


## Prüfung 27.12.2026 (CFS, Drops, Push, Laufzeit)

- **CFS endgültig aus** (`plattform: aus`, `nur_link: ja` = bleibt mit Link in "Alle Shops"): 403 auch lokal, auf der Startseite und
  auf der in robots.txt genannten Produkt-Sitemap; robots.txt verbietet zudem `/catalogsearch/`, also genau unsere Suche. Nicht
  umgehen. Saubere Wege: Partnerprogramm (Awin, Produktliste) oder CFS um Zugang bitten, beides muss der Nutzer anstoßen.
  Aktion 20 % laut Nutzer, Ende unbekannt, geschätzt bis 03.01.2027
- **Push:** "Erneut aktivieren" schickte immer das alte Abo noch einmal (`getSubscription`), ein totes blieb also tot. Jetzt erst
  `unsubscribe`, dann neu. App prüft beim Öffnen selbst (`checkPush`): Mitteilungen aus, Abo weg, oder letzter Versand
  (`push_zuletzt` in status.json/treffer.json) nach dem letzten Empfang (`sw.js` → Cache `ttt-push` → `empfangen`), dann Hinweis
  mit Knopf. Echtes iPhone nicht getestet
- **Radar bei großen Schüben:** nur die ersten 120 neuen Artikel, Casual Football Shirts stellt oft Hunderte auf einmal ein
  (19.12.: 13 Treffer erst 12 Std. später im Gesamt-Run). Jetzt große Seiten bis zur letzten Prüfung (`RADAR_BULK_PAGES`)
- **Gesamt-Run 66 → 97 Min.:** jeder Shop hinter der Passwortseite wurde trotzdem mit allen Suchbegriffen abgefragt (90 Abrufe,
  ca. 20 Min. hinter der Shopify-Bremse, zuletzt vier Shops). Bei 401 ist jetzt sofort Schluss
- **Drop-Kalender:** `published_at` ist das Einstellen, nicht die Öffnung. First 11 und Kickoff öffnen Do 20 Uhr, Nostalgic Sa
  16 Uhr (aus den Fundzeiten), feste Angaben eingetragen (First 11 Fr 19 Uhr war falsch). Bei fester Angabe am selben Tag und bei
  Streuung über 2 Std. zeigt der Kalender die Messung nicht mehr
- Tempo gemessen (94 Shopify-Treffer seit 08.12.): meist 3 bis 30 Min. nach dem Einstellen gefunden
- Those Days: am 26.12. nach 24 von 2.006 Schluss (3 leere Versuche). Mehr Geduld (`GEDULD`), unter 80 % = Fehler
- Kick and Rush, 3kots: liefern lokal alles, an GitHub 200 ohne JSON (vermutlich Prüfseite). Steht jetzt so im Fehler-Log, FYJ
  springt ein. Beobachten
- Devoetbaltempel ist seit der Fundgrube (#139) eigener Shop, die 10 % Newsletter des Nutzers vom 27.11. jetzt eingetragen
- Ribéry ohne Galatasaray (#163). #161 (VFA Kindergröße) und #162 (Zustand) nicht per Text lösbar
- App lokal im echten Safari-Unterbau testen: Playwright `webkit` mit Gerät "iPhone 13", Kopie von docs/ plus treffer.json
