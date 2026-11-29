# Tally

Offline-Einsatzleiter für gemischte Teams aus Robotern und Menschen. Läuft ohne Internet auf einem normalen
Rechner und koordiniert selbstständig: Ziel in normaler Sprache rein, Aufgaben an Roboter verteilen, bei
Ausfällen neu verteilen, jede Entscheidung mit Grund ins Logbuch schreiben.

Gedacht für Orte ohne verlässliches Netz: eine Mars-Basis (4 bis 24 Minuten Funkverzögerung je Richtung),
auf der Erde Minen, Schiffe, Bohrinseln und große Lager.

**Stand: Phase 0 abgeschlossen** (von 0 bis 5). Bisher gibt es das Fundament (die künstliche Uhr), noch keine
Roboter, keinen Einsatzleiter und keine Oberfläche. Alles ist reine Simulation, es gibt keine Hardware-Anbindung.

## Phasen

Vor jeder Phase werden Hypothesen und Erfolgskriterien schriftlich festgelegt, danach das Ergebnis ehrlich
dokumentiert, auch wenn es negativ ist.

| Phase | Inhalt | Vorab-Festlegung | Ergebnis |
|---|---|---|---|
| 0 Fundament | Künstliche Uhr aus Kortyn als Paket `simclock` herauslösen | [vorab](docs/phasen/phase-0-vorab.md) | [Ergebnis](docs/phasen/phase-0-ergebnis.md) |
| 1 Welt | Karte, 5 Roboter, 2 Menschen, Nachrichten angelehnt an VDA 5050 | offen | offen |
| 2 Einsatzleiter | Zuteilung, Ausfallerkennung, Neuvergabe, Logbuch | offen | offen |
| 3 Sprache | Ziel in normaler Sprache zerlegen (lokales Modell über Ollama), Erlaubnis bei riskanten Schritten | offen | offen |
| 4 Bildschirm | Karte, Aufgabenliste, Logbuch | offen | offen |
| 5 Abnahme | Ein Test je MVP-Kriterium, Beweis für Offline-Betrieb | offen | offen |

## Aufbau

| Pfad | Inhalt |
|---|---|
| `packages/simclock/` | Künstliche Uhr (Discrete-Event-Simulation), herausgelöst aus Kortyn, ohne Abhängigkeiten. Siehe [README](packages/simclock/README.md). |
| `src/tally/` | Der Einsatzleiter (ab Phase 1). |
| `docs/phasen/` | Vorab-Festlegungen und Ergebnisse je Phase. |
| `docs/kortyn/` | Vorbereiteter, nicht angewendeter Patch, mit dem Kortyn später `simclock` nutzen könnte. |

## Entwickeln

Voraussetzung: [uv](https://docs.astral.sh/uv/) (installiert Python 3.12 und alle Pakete selbst).

```bash
uv sync
```

```bash
uv run pytest
```

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

## Verhältnis zu Kortyn

[Kortyn](https://github.com/erithy25/Kortyn-Robotics) bleibt ein eigenes Forschungsprojekt und wird von Tally
nicht verändert. Tally übernimmt daraus nur den Kern der künstlichen Uhr und die Arbeitsweise (Hypothesen
vorab, ehrliche Reports). Kortyns Roboter-Simulation behandelt Roboterarme und ist für eine fahrende Flotte
nicht verwendbar.
