# Tally

Offline-Einsatzleiter für gemischte Teams aus Robotern und Menschen. Läuft ohne Internet auf einem normalen
Rechner und koordiniert selbstständig: Ziel in normaler Sprache rein, Aufgaben an Roboter verteilen, bei
Ausfällen neu verteilen, jede Entscheidung mit Grund ins Logbuch schreiben.

Gedacht für Orte ohne verlässliches Netz: eine Mars-Basis (4 bis 24 Minuten Funkverzögerung je Richtung),
auf der Erde Minen, Schiffe, Bohrinseln und große Lager.

**Stand: Phase 0 bis 2b abgeschlossen** (von 0 bis 5). Es gibt die simulierte Anlage mit 5 Robotern und
2 Menschen und den Einsatzleiter mit Ausfallerkennung, Neuvergabe und Logbuch. Es fehlen noch: Eingabe in
normaler Sprache, Erlaubnis-Abfrage und der Bildschirm. Alles ist reine Simulation, es gibt keine
Hardware-Anbindung.

## Ausprobieren

Voraussetzung: [uv](https://docs.astral.sh/uv/) (installiert Python 3.12 und alle Pakete selbst).

```bash
uv sync
```

```bash
uv run tally demo --seed 7
```

Die Demo räumt Halle 2 ins Lager. Ein Roboter fällt unterwegs aus. Ausgegeben werden die Karte zu drei
Zeitpunkten, das vollständige Logbuch und eine Zusammenfassung. Gleicher Startwert ergibt denselben Lauf.

```bash
uv run tally demo --ausfall atlas-2@60:fatal
```

Damit legst du den Ausfall selbst fest (Roboter, Sekunde, `silent` oder `fatal`).

## Phasen

Vor jeder Phase werden Hypothesen und Erfolgskriterien schriftlich festgelegt, danach das Ergebnis ehrlich
dokumentiert, auch wenn es negativ ist.

| Phase | Inhalt | Vorab-Festlegung | Ergebnis |
|---|---|---|---|
| 0 Fundament | Künstliche Uhr aus Kortyn als Paket `simclock` herauslösen | [vorab](docs/phasen/phase-0-vorab.md) | [Ergebnis](docs/phasen/phase-0-ergebnis.md): 4 von 4 bestätigt |
| 1 Welt | Karte, 5 Roboter, 2 Menschen, Nachrichten angelehnt an VDA 5050 3.0.0 | [vorab](docs/phasen/phase-1-vorab.md) | [Ergebnis](docs/phasen/phase-1-ergebnis.md): 6 von 6 bestätigt |
| 2 Einsatzleiter | Zuteilung, Ausfallerkennung, Neuvergabe, Logbuch | [vorab](docs/phasen/phase-2-vorab.md) | [Ergebnis](docs/phasen/phase-2-ergebnis.md): 5 bestätigt, 1 zur Hälfte widerlegt |
| 2b Nachbesserung | Zweite Zufahrt je Stellplatz, Vorrang für verwaiste Aufgaben | [vorab](docs/phasen/phase-2b-vorab.md) | [Ergebnis](docs/phasen/phase-2b-ergebnis.md): 6 von 6 bestätigt; Eingriffe durch Menschen 62 → 55 von 100 |
| 3 Sprache | Ziel in normaler Sprache zerlegen (lokales Modell über Ollama), Erlaubnis bei riskanten Schritten | offen | offen |
| 4 Bildschirm | Karte, Aufgabenliste, Logbuch | offen | offen |
| 5 Abnahme | Ein Test je MVP-Kriterium, Beweis für Offline-Betrieb | offen | offen |

## Aufbau

| Pfad | Inhalt |
|---|---|
| `packages/simclock/` | Künstliche Uhr (Discrete-Event-Simulation), herausgelöst aus Kortyn, ohne Abhängigkeiten. Siehe [README](packages/simclock/README.md). |
| `src/tally/world/` | Karte und physische Welt der Simulation. |
| `src/tally/vda5050/` | Nachrichten nach VDA 5050 3.0.0, mit den offiziellen Schemas. |
| `src/tally/sim/` | Simulierte Roboter und Menschen, Ausfälle. |
| `src/tally/dispatch/` | Der Einsatzleiter: Aufgaben, Zuteilung, Ausfallbehandlung, Logbuch. |
| `src/tally/audit.py` | Unabhängiger Prüfer: rechnet aus dem Ereignisprotokoll nach. |
| `src/tally/experiments/` | Messungen hinter den Phasen-Berichten. |
| `docs/phasen/` | Vorab-Festlegungen und Ergebnisse je Phase. |
| `docs/kortyn/` | Vorbereiteter, nicht angewendeter Patch, mit dem Kortyn später `simclock` nutzen könnte. |

## Entwickeln

```bash
uv run pytest
```

Die Testsuite braucht rund 4,5 Minuten, weil die Abnahmetests je Phase 100 Läufe messen.

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

## Wichtige Begriffe

| Begriff | Bedeutung |
|---|---|
| Einsatzleiter | Das Programm, das die Flotte führt. Bei VDA 5050 heißt die Rolle *Leitsteuerung*. |
| VDA 5050 | Offener Standard dafür, wie eine Leitsteuerung mit fahrenden Robotern verschiedener Marken redet. Tally ist daran angelehnt, nicht zertifiziert. |
| Startwert (Seed) | Zahl, aus der aller "Zufall" berechnet wird. Gleicher Startwert ergibt exakt denselben Lauf. |
| Ereignisprotokoll | Vollständige Liste von allem, was in einem Lauf passiert ist. Grundlage aller Prüfungen. |
| Meldung | Der Einsatzleiter bittet einen Menschen einzugreifen, weil Roboter allein nicht weiterkommen. |

## Verhältnis zu Kortyn

[Kortyn](https://github.com/erithy25/Kortyn-Robotics) bleibt ein eigenes Forschungsprojekt und wird von Tally
nicht verändert. Tally übernimmt daraus nur den Kern der künstlichen Uhr und die Arbeitsweise (Hypothesen
vorab, ehrliche Reports). Kortyns Roboter-Simulation behandelt Roboterarme und ist für eine fahrende Flotte
nicht verwendbar.
