# Tally

Offline-Einsatzleiter für gemischte Teams aus Robotern und Menschen. Läuft ohne Internet auf einem normalen
Rechner und koordiniert selbstständig: Ziel in normaler Sprache rein, Aufgaben an Roboter verteilen, bei
Ausfällen neu verteilen, Menschen eine geführte Aufgabe geben, wo nur ein Mensch helfen kann, jede
Entscheidung mit Grund ins Logbuch schreiben, bei riskanten Schritten vorher fragen.

Gedacht für Orte ohne verlässliches Netz: eine Mars-Basis (4 bis 24 Minuten Funkverzögerung je Richtung),
auf der Erde Minen, Schiffe, Bohrinseln und große Lager.

**Stand: Die erste Version (MVP) ist fertig und abgenommen. Seit Phase 7 bekommen Menschen geführte Aufgaben
statt bloßer Meldungen; seit Phase 10 bekommt ein fremder Roboter über einen echten MQTT-Vermittler eine
Aufgabe.** Alles ist weiterhin Simulation: Auch der fremde Roboter ist ein simulierter, nur aus fremder Hand.
Einen echten Roboter hat Tally noch nie geführt. Was Produkt ist und was bis zum ersten zahlenden Kunden fehlt,
steht im [Abschlussbericht](docs/abschlussbericht.md).

## Was die erste Version kann

| Der Auftrag verlangte | Stand | Beleg |
|---|---|---|
| 5 simulierte Roboter und 2 simulierte Menschen laufen auf einer Karte | erfüllt | [Phase 5](docs/phasen/phase-5-ergebnis.md) |
| Ein Ziel in normaler Sprache wird eingegeben, zerlegt und verteilt | erfüllt | [Phase 3](docs/phasen/phase-3-ergebnis.md), [Phase 5](docs/phasen/phase-5-ergebnis.md) |
| Ein zufällig ausgefallener Roboter wird erkannt und seine Aufgabe neu vergeben | erfüllt | [Phase 5](docs/phasen/phase-5-ergebnis.md) |
| Jede Entscheidung steht im Logbuch | erfüllt | [Phase 2](docs/phasen/phase-2-ergebnis.md), [Phase 5](docs/phasen/phase-5-ergebnis.md) |
| Alles läuft ohne Internet und ist im Virtual-Time-Modus reproduzierbar | erfüllt | [Phase 5](docs/phasen/phase-5-ergebnis.md) |
| Tests prüfen genau diese Punkte automatisch | erfüllt | `tests/test_phase5_acceptance.py` |
| Bildschirm mit Karte, Aufgabenliste und Logbuch | erfüllt | [Phase 4](docs/phasen/phase-4-ergebnis.md) |
| Erlaubnis bei riskanten Schritten | erfüllt | [Phase 3](docs/phasen/phase-3-ergebnis.md) |

## Was du wissen solltest, bevor du es jemandem zeigst

- **In 33 von 100 Läufen mit Ausfall muss ein Mensch eingreifen.** 29-mal, weil die Ladung schon auf dem
  ausgefallenen Roboter liegt (das löst keine Software), 4-mal, weil der Roboter im Abholort selbst
  liegen bleibt. Kein einziger Eingriff geht auf eine Entscheidung des Einsatzleiters zurück.
- **Die 29 sind seit Phase 7 geführte Aufgaben und werden gelöst, bleiben aber Eingriffe.** Der nächste
  freie Mensch bekommt einen Satz wie "Mira: Geh zum Fahrweg bei H1-A, nimm K4 von Atlas 2, bring sie nach
  L-A (Lager)." In der Messung kamen 29 von 29 Kisten an, im Median 111 s nach dem Erkennen des Ausfalls
  (längstens 187 s). Vorher blieb die Kiste liegen. Die Kennzahl zählt sie weiter als "Eingriff nötig".
- **Auch die 4 Läufe mit blockiertem Abholort sind seit Phase 9 geführt und gelöst.** Ein Mensch trägt die
  Kisten in den Nachbar-Stellplatz, ein Roboter fährt sie weiter. In 100 von 100 Läufen kommen jetzt alle 8
  Kisten an, und es gibt keine bloße Meldung mehr. Vermieden ist damit nichts: Die 4 Läufe zählen weiter als
  "Eingriff vermeidbar", weil die Ursache in der Halle liegt.
- **Der Mensch läuft dafür über die Fahrspur, und die Simulation lässt Roboter nicht für ihn bremsen.** In 2
  von 100 Läufen kam ein fahrender Roboter näher als 2 m an den Menschen heran (im anderen Aufbau in 4 Läufen,
  einmal auf 0,3 m). Vor jedem echten Einsatz muss das gelöst sein; siehe
  [Phase 7](docs/phasen/phase-7-ergebnis.md).
- **"Temperatur 0 und fester Seed" macht das Sprachmodell nicht reproduzierbar.** Gemessen auf CPU: 29 von 30
  Antworten gleich bei zweiter Anfrage. Auf der RTX 3060 Ti waren 30 von 30 über 20 Durchläufe gleich, aber 2
  von 30 anders als auf der CPU: Wiederholbar sind die Antworten höchstens auf derselben Hardware.
  Reproduzierbar ist Tally nur über gespeicherte Antworten. Tests, Virtual-Time-Modus und aufgezeichnete
  Sitzungen nutzen ausschließlich diese.
- **Tempo des Sprachmodells:** auf der RTX 3060 Ti im Median 1,06 s je Ziel (95. Perzentil 1,81 s), auf 4
  CPU-Kernen rund 18 s. Der Kaltstart auf der Grafikkarte dauerte 87 s. Seit Phase 8 lädt der Leitstand das
  Modell beim Start und zeigt dabei einen Ladebalken; geprüft ist das nur gegen ein nachgebautes Ollama, nicht
  auf der Grafikkarte. Auf einem Jetson ist nichts gemessen.
- **Unter Linux entwickelt.** Unter Windows ist nur die Messung aus Phase 6 belegt. `Tally starten.bat`,
  Leitstand und Testsuite sind dort nicht gelaufen. Der Jetson ist ungetestet.
- **Ob ein Fremder den Bildschirm versteht, ist offen.** Phase 8 hat Namen, Legende und Alltagswörter
  gebracht; der Test mit einer Person ohne Vorwissen (2 Minuten, 5 Fragen) steht noch aus.
- **Angelehnt an VDA 5050 Version 3.0.0, nicht konform oder zertifiziert.** Die Nachrichten bestehen die
  offiziellen Schemas, und seit Phase 10 versteht sie ein fremder Roboter über einen echten MQTT-Vermittler.
  Beim ersten Versuch lehnte er Tallys Auftrag ab; vier Unverträglichkeiten mussten behoben werden. Es fehlen
  weiter: ältere Fassungen der Norm (2.0, 2.1), die stufenweise Freigabe von Fahrwegen, die Selbstauskunft
  der Roboter, Verschlüsselung. Siehe [Phase 10](docs/phasen/phase-10-ergebnis.md).
- **Drei vorab festgelegte Kriterien sind verfehlt** und bleiben als solche in den Tests stehen: Neuvergabe
  binnen 2 Sekunden (Phase 2), gleiche Modell-Antwort bei Wiederholung (Phase 3) und die Zeit, bis eine
  umgelagerte Kiste im Lager steht (Phase 9: Median 468 s statt höchstens 420 s). Das dritte ist mit einer
  neuen Regel in Phase 9b nachgebessert (jetzt 353 s); das Kriterium von Phase 9 bleibt trotzdem als verfehlt
  stehen. Ein weiteres ist wörtlich verfehlt (Phase 4, Adressen im gebauten Bildschirm).

## Ausprobieren

**Unter Windows:** Doppelklick auf `Tally starten.bat`. Die Datei richtet alles ein, startet den Leitstand und
öffnet den Browser. Voraussetzung ist [uv](https://docs.astral.sh/uv/); fehlt es, sagt die Datei das. Ohne
Ollama startet sie mit gespeicherten Antworten. (Unter Windows noch nicht ausgeführt, siehe
[Phase 8](docs/phasen/phase-8-ergebnis.md).)

**Von Hand, auf jedem System.** Voraussetzung: [uv](https://docs.astral.sh/uv/). Es installiert Python 3.12
und alle Pakete selbst.

```bash
uv sync
```

### Leitstand im Browser

Ohne Sprachmodell, mit gespeicherten Antworten:

```bash
uv run tally serve --wiedergabe
```

Dann `http://127.0.0.1:8765` öffnen und zum Beispiel `Halle 2 bis heute Abend leer räumen` eingeben. In diesem
Modus gehen genau die aufgezeichneten Sätze (siehe `src/tally/planner/data/`), solange noch keine Kiste bewegt
wurde.

**Eine Aufgabe für einen Menschen auslösen:** Warten, bis in der Liste "Roboter und Menschen" bei einem
Roboter "trägt K…" steht, und bei diesem Roboter auf "Ausfall" klicken. Nach wenigen Sekunden erscheint der
Kasten "Aufgaben für Menschen" mit dem Satz für Mira oder Jonas und den Knöpfen "Angenommen" und "Geht nicht".
Nach "Angenommen" läuft die simulierte Person los; "Erledigt" geht erst, wenn die Kiste wirklich abgestellt
ist. Wer nicht selbst klicken will, startet mit `--menschen selbst`.

Mit eigenem Sprachmodell: [Ollama](https://ollama.com) installieren, einmal mit Internet das Modell laden,
danach läuft alles offline.

```bash
ollama pull qwen3:8b
```

```bash
uv run tally serve
```

Das Sprachmodell wird sofort beim Start geladen und bleibt geladen; solange zeigt der Bildschirm einen
Ladebalken. Mit `--oeffnen` öffnet sich der Browser von selbst. Für kleine Rechner wie einen Jetson:
`--modell qwen3:4b`. Die Flotte der Abnahme (zwei Kontroll-Roboter) bekommst du mit `--flotte abnahme`.

### Ein fremder Roboter über MQTT

Braucht [Mosquitto](https://mosquitto.org/download/) und Node (ab Version 22); einmal mit Internet
`cd gegenstelle && npm ci`. Danach in drei Fenstern:

```bash
mosquitto -p 1883
```

```bash
cd gegenstelle && node fremder-roboter.cjs --knoten P1 --x 10.713 --y 32.572
```

```bash
uv run tally fremd --roboter Gegenstelle/agv-1 --name "Fremd 1"
```

Tally gibt dem fremden Roboter die Aufgabe "K1 ins Lager" und schreibt mit, was geschieht. Mit
`uv run tally serve --wiedergabe --fremd Gegenstelle/agv-1` sieht man ihn auf dem Bildschirm fahren.

### Demo im Terminal

```bash
uv run tally demo --seed 7
```

Räumt Halle 2 ins Lager, ein Roboter fällt unterwegs aus. Ausgegeben werden Karte, Logbuch und
Zusammenfassung. Gleicher Startwert ergibt denselben Lauf. Mit `--seed 0` trägt der ausgefallene Roboter
gerade eine Kiste: Jonas bekommt die Aufgabe, sie zu holen.

### Eine Sitzung nachspielen

Im laufenden Leitstand `http://127.0.0.1:8765/api/sitzung` als Datei speichern, dann:

```bash
uv run tally replay sitzung.json
```

Das spielt die Sitzung ohne Wartezeit und ohne Sprachmodell nach und vergleicht den Fingerabdruck.

## Phasen

Vor jeder Phase wurden Hypothesen und Erfolgskriterien schriftlich festgelegt und committet, danach das
Ergebnis dokumentiert, auch wo es negativ war.

| Phase | Inhalt | Vorab | Ergebnis |
|---|---|---|---|
| 0 Fundament | Künstliche Uhr aus Kortyn als Paket `simclock` herauslösen | [vorab](docs/phasen/phase-0-vorab.md) | [4 von 4 bestätigt](docs/phasen/phase-0-ergebnis.md) |
| 1 Welt | Karte, 5 Roboter, 2 Menschen, Nachrichten angelehnt an VDA 5050 3.0.0 | [vorab](docs/phasen/phase-1-vorab.md) | [6 von 6 bestätigt](docs/phasen/phase-1-ergebnis.md) |
| 2 Einsatzleiter | Zuteilung, Ausfallerkennung, Neuvergabe, Logbuch | [vorab](docs/phasen/phase-2-vorab.md) | [5 bestätigt, 1 zur Hälfte widerlegt](docs/phasen/phase-2-ergebnis.md) |
| 2b Nachbesserung | Zweite Zufahrt je Stellplatz, Vorrang für verwaiste Aufgaben | [vorab](docs/phasen/phase-2b-vorab.md) | [6 von 6 bestätigt](docs/phasen/phase-2b-ergebnis.md) |
| 3 Sprache | Ziel in normaler Sprache (lokales Modell über Ollama), Erlaubnis | [vorab](docs/phasen/phase-3-vorab.md) | [5 bestätigt, 1 zur Hälfte widerlegt](docs/phasen/phase-3-ergebnis.md) |
| 4 Bildschirm | Karte, Aufgabenliste, Logbuch, Erlaubnis im Browser | [vorab](docs/phasen/phase-4-vorab.md) | [4 bestätigt, 1 zur Hälfte wörtlich verfehlt](docs/phasen/phase-4-ergebnis.md) |
| 5 Abnahme | Die sechs Punkte des Auftrags, je ein Test | [vorab](docs/phasen/phase-5-vorab.md) | [alle 6 erfüllt](docs/phasen/phase-5-ergebnis.md) |
| 6 Grafikkarte | Zeit je Ziel für das Sprachmodell auf der RTX 3060 Ti | [vorab](docs/phasen/phase-6-vorab.md) | [2 von 2 bestätigt](docs/phasen/phase-6-ergebnis.md) |
| 7 Aufgaben für Menschen | Geführte Aufgabe statt Meldung, Antworten am Bildschirm | [vorab](docs/phasen/phase-7-vorab.md) | [8 von 8 bestätigt](docs/phasen/phase-7-ergebnis.md) |
| 8 Bildschirm für Fremde | Namen auf der Karte, Legende, Modell vorladen, Start mit Doppelklick | [vorab](docs/phasen/phase-8-vorab.md) | [7 bestätigt, 1 offen (Test mit einer Person)](docs/phasen/phase-8-ergebnis.md) |
| 9 Blockierter Abholort | Ein Mensch lagert um, ein Roboter fährt weiter | [vorab](docs/phasen/phase-9-vorab.md) | [6 bestätigt, 1 zum Teil widerlegt](docs/phasen/phase-9-ergebnis.md) |
| 9b Nachbesserung | Vorrang für umgelagerte Kisten | [vorab](docs/phasen/phase-9b-vorab.md) | [5 von 5 bestätigt](docs/phasen/phase-9b-ergebnis.md) |
| 10 Echte Roboter-Sprache | Echter MQTT-Vermittler, fremder Roboter nach VDA 5050 | [vorab](docs/phasen/phase-10-vorab.md) | [7 von 7 bestätigt](docs/phasen/phase-10-ergebnis.md) |

Die Regel für die Kennzahl "Eingriffe durch Menschen" steht in
[docs/kennzahl-eingriffe.md](docs/kennzahl-eingriffe.md).

## Wie es gebaut ist

```
Mensch ──Satz──▶ Sprachmodell ──Plan──▶ Prüfung ──Schritte──▶ Einsatzleiter ──Aufträge──▶ Roboter
                 (lokal, Ollama)        (fester Code)         (fester Code)   ◀──Zustand──
                                                                   │  ▲
                                                          Aufgabe  │  │  angenommen · erledigt · geht nicht
                                                                   ▼  │
                                                                 Menschen
                                                                   │
                                                                   ▼
                                                    Logbuch · Aufgabenliste · Karte
```

- Das **Sprachmodell** übersetzt nur. Es wählt keine Roboter, plant keine Wege und kann keine Erlaubnis geben.
- Der **Einsatzleiter** entscheidet nach festen Regeln, die sich nachrechnen lassen. Er sieht die Welt nur
  über Nachrichten und kann nicht in die Simulation hineinschauen.
- Die **Roboter** sprechen ausschließlich Nachrichten nach VDA 5050. Ein echter Roboter könnte ihren Platz
  einnehmen.
- **Fremde Roboter** hängen an einem echten MQTT-Vermittler. Eine Brücke trägt ihre Nachrichten zum
  Einsatzleiter und zurück; der merkt keinen Unterschied.
- **Menschen** kommen in VDA 5050 nicht vor. Sie bekommen Aufgaben und antworten über Tallys eigene Themen
  (`tally/v1/human/<id>/task` und `…/response`). Wer die Aufgabe bekommt, ist eine feste Regel: der nächste
  freie Mensch.

| Pfad | Inhalt |
|---|---|
| `packages/simclock/` | Künstliche Uhr (Discrete-Event-Simulation), wortgleich aus Kortyn, ohne Abhängigkeiten. [README](packages/simclock/README.md) |
| `src/tally/world/` | Karte und physische Welt der Simulation |
| `src/tally/vda5050/` | Nachrichten nach VDA 5050 3.0.0, mit den offiziellen Schemas |
| `src/tally/sim/` | Simulierte Roboter und Menschen, Ausfälle |
| `src/tally/dispatch/` | Der Einsatzleiter: Aufgaben, Zuteilung, Ausfallbehandlung, Aufgaben für Menschen, Erlaubnis, Logbuch |
| `src/tally/mqtt/` | Eigener kleiner MQTT-Client und die Brücke zu Robotern, die nicht simuliert sind |
| `src/tally/fremd.py` | Beschreibung eines fremden Roboters und die Probe `tally fremd` |
| `gegenstelle/` | Ein fremder Roboter zum Ausprobieren: Startprogramm für die offene Bibliothek `vda-5050-lib`. Nicht Teil von Tally |
| `src/tally/planner/` | Übersetzer für Ziele in normaler Sprache, gespeicherte Modell-Antworten |
| `src/tally/web/` | Leitstand: lokaler Server und der gebaute Bildschirm |
| `src/tally/audit.py` | Unabhängiger Prüfer: rechnet aus dem Ereignisprotokoll nach |
| `src/tally/experiments/` | Messungen hinter den Phasen-Berichten |
| `ui/` | Quelltext des Bildschirms (React, TypeScript, Vite) |
| `docs/phasen/` | Vorab-Festlegungen, Ergebnisse und Rohdaten je Phase |
| `docs/kortyn/` | Vorbereiteter, nicht angewendeter Patch, mit dem Kortyn später `simclock` nutzen könnte |

## Entwickeln

```bash
uv run pytest
```

Die Testsuite braucht rund 17 Minuten, weil die Abnahmetests je Phase 100 Läufe messen. Der
Testprozess selbst öffnet keine Netzwerkverbindung. Der Browser-Test und der Test mit dem fremden Roboter
starten dafür eigene Prozesse; sie werden übersprungen, wo Browser, Mosquitto oder Node fehlen.

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

Am Bildschirm arbeiten (nur dafür braucht man Node und pnpm):

```bash
cd ui && pnpm install && pnpm build
```

## Wichtige Begriffe

| Begriff | Bedeutung |
|---|---|
| Einsatzleiter | Das Programm, das die Flotte führt. Bei VDA 5050 heißt die Rolle *Leitsteuerung*. |
| VDA 5050 | Offener Standard dafür, wie eine Leitsteuerung mit fahrenden Robotern verschiedener Marken redet. |
| Virtual-Time-Modus | Die Uhr springt von Ereignis zu Ereignis, statt echte Sekunden zu warten. Ein Tag läuft in Sekunden. |
| Startwert (Seed) | Zahl, aus der aller "Zufall" berechnet wird. Gleicher Startwert ergibt exakt denselben Lauf. |
| Ereignisprotokoll | Vollständige Liste von allem, was in einem Lauf passiert ist. Grundlage aller Prüfungen. |
| Fingerabdruck | Prüfsumme (SHA-256) über Logbuch und Ereignisprotokoll. Gleich heißt: bitgleich derselbe Lauf. |
| Gespeicherte Antwort (Kassette) | Aufgezeichnete Antwort des Sprachmodells auf genau eine Anfrage. |
| MQTT | Der Postbote: Programme geben Nachrichten unter einem Betreff ab, andere bekommen sie zugestellt. Die Poststelle heißt Vermittler (Broker). |
| Meldung | Der Einsatzleiter bittet einen Menschen einzugreifen, weil Roboter allein nicht weiterkommen. |
| Aufgabe für einen Menschen | Ein bestimmter Mensch bekommt einen Satz, der sagt, wohin er gehen, was er nehmen und wohin er es bringen soll. Er antwortet mit "angenommen", "erledigt" oder "geht nicht". |
| Erlaubnis | Vor riskanten Schritten fragt der Einsatzleiter; bis zum Ja fährt dafür nichts. |

## Nächste Schritte nach dem MVP

1. ~~Bergungsaufgaben für Menschen~~: erledigt in [Phase 7](docs/phasen/phase-7-ergebnis.md).
2. ~~Bildschirm für Fremde~~: umgesetzt in [Phase 8](docs/phasen/phase-8-ergebnis.md). Offen: der
   2-Minuten-Test mit einer Person ohne Vorwissen, der Start unter Windows und das Vorladen auf der RTX 3060 Ti.
3. ~~Blockierter Abholort~~: geführt und gelöst in [Phase 9](docs/phasen/phase-9-ergebnis.md). Wer die
   vermeidbaren Eingriffe ganz loswerden will, braucht eine zweite Andock-Stelle je Stellplatz (nicht gebaut).
4. ~~Echter MQTT-Vermittler und ein fremder VDA-5050-Simulator~~: gezeigt in
   [Phase 10](docs/phasen/phase-10-ergebnis.md). Der nächste Schritt ist ein echter Roboter; was dafür fehlt,
   steht dort und im [Abschlussbericht](docs/abschlussbericht.md).
5. Schutz für Menschen auf der Fahrspur: Roboter müssen bremsen oder die Stelle muss gesperrt werden, bevor
   ein Mensch dorthin geschickt wird (offen seit Phase 7).
6. Funkstörungen zwischen Leitstand und Robotern (das Störmodell liegt in Kortyn bereit).

## Verhältnis zu Kortyn

[Kortyn](https://github.com/erithy25/Kortyn-Robotics) bleibt ein eigenes Forschungsprojekt und wurde von Tally
nicht verändert. Tally übernimmt daraus nur den Kern der künstlichen Uhr und die Arbeitsweise (Hypothesen
vorab, ehrliche Berichte). Kortyns Roboter-Simulation behandelt Roboterarme und ist für eine fahrende Flotte
nicht verwendbar.
