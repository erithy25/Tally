# Phase 0 – Fundament: Ergebnis

- Datum: 2026-11-29
- Vorab-Festlegung: [phase-0-vorab.md](phase-0-vorab.md) (Commit `b73d6a8`, vor der Umsetzung)
- Kortyn-Stand: Branch `phase-5-publish`, Commit `a35cf7d7916eaa5216308f89a81f34907259106a`
- Gemessen in einer Linux-Cloud-Umgebung (4 CPU-Kerne, keine Grafikkarte)

## Kurzfassung

Alle vier Hypothesen sind bestätigt. Das Paket `simclock` enthält Kortyns Uhr wortgleich, braucht keine
Fremd-Pakete und verhält sich bitgleich zum Original. **An Kortyn wurde nichts geändert.**

## Was an Kortyn geändert wurde

Nichts. Kein Commit, kein Branch, keine Datei.

| Prüfung | Ergebnis |
|---|---|
| `git status` im Kortyn-Arbeitsverzeichnis | leer |
| Commit | unverändert `a35cf7d7` |
| Kortyns Testsuite (`pytest`, Kortyns eigene gesperrte Paketversionen) | **647 bestanden, 14 übersprungen, 0 fehlgeschlagen** (8 min 29 s) |

Die Testumgebung lag außerhalb des Kortyn-Ordners, damit dort nicht einmal Cache-Dateien entstehen.

## Ergebnis je Hypothese

| Nr. | Kriterium | Gemessen | Urteil |
|---|---|---|---|
| H0.1 | Leere Abhängigkeitsliste; Import in einer frischen Umgebung | `dependencies = []`. Als Wheel gebaut und in eine leere Umgebung **ohne Paketquelle** installiert (`--no-index`): Import klappt, installiert ist nur `simclock`. Zusätzlich Test mit abgeschalteten Fremd-Paketen (`python -I -S`). | bestätigt |
| H0.2 a | Quelltext zeichengleich | 10 von 10 Bausteinen zeichengleich mit Kortyn `a35cf7d7` | bestätigt |
| H0.2 b | Kortyns 7 Tests für Uhr und Zufallsströme laufen gegen `simclock` | 7 von 7 grün, nur die Import-Zeile geändert | bestätigt |
| H0.2 c | 200 erzeugte Abläufe bitgleich | 200 von 200 Protokolle bitgleich (Zeiten als Hex-Gleitkommazahl verglichen) | bestätigt |
| H0.3 | Kortyn unangetastet | siehe Tabelle oben | bestätigt |
| H0.4 | Gleicher Fingerabdruck über Prozesse und Python-Versionen | 3 getrennte Prozesse: gleicher SHA-256. 3 verschiedene Hash-Startwerte: gleicher SHA-256. Python 3.12 und 3.13: beide treffen den unter 3.12 gespeicherten Fingerabdruck. | bestätigt |

Tally-Testsuite: 30 Tests grün mit Kortyn-Checkout (`KORTYN_PATH` gesetzt), ohne Checkout 29 grün und 1
übersprungen (der Live-Vergleich). Die automatische Prüfung auf GitHub (Python 3.12 und 3.13) ist grün.

## Einschränkungen und Abweichungen

- **14 Kortyn-Tests wurden nicht ausgeführt, sondern übersprungen.** Das ist Kortyns eigenes Verhalten: 11
  brauchen die getrennte LIBERO-Umgebung, 3 ein nicht heruntergeladenes SmolVLA-Modell. "Alle Tests grün" heißt
  hier also: alle 647 ausführbaren. Diese 14 berühren die Uhr nicht.
- **Erster Kortyn-Testlauf brach ab**, bevor ein Test lief: Der Cloud-Maschine fehlte die Grafikbibliothek EGL,
  die MuJoCo braucht. Behoben durch Installation der Systembibliothek (`libegl1`) auf der Maschine. Kortyn
  selbst war nicht die Ursache und wurde dafür nicht angefasst.
- **Die 200 Abläufe stammen aus einem eigenen Generator**, nicht aus Kortyn. Damit der Vergleich nicht leer
  läuft, prüfen zwei Tests den Vergleich selbst: Ein absichtlich verändertes Zeichen und eine absichtlich
  umgedrehte Ereignisreihenfolge werden beide erkannt. Die Abläufe enthalten über 1 000 Ereignisse zur exakt
  gleichen Zeit.
- **"Beide Repos nutzen das Paket" ist nur halb erfüllt.** Tally nutzt es. Kortyn kann es nutzen, tut es aber
  nicht, weil das eine Änderung an Kortyn wäre.

## Zusatz (nicht vorab festgelegt): Probe-Umstellung von Kortyn

Um zu zeigen, dass Kortyn das Paket später wirklich nutzen kann, wurde eine **Wegwerf-Kopie** von Kortyn
außerhalb des Repos umgestellt: `kortyn/virtual_time.py` importiert die 10 Bausteine aus `simclock` und reicht
sie unter den alten Namen weiter (120 Zeilen weniger, 33 mehr). Kein anderer Kortyn-Code ändert sich.

| Prüfung auf der umgestellten Kopie | Ergebnis |
|---|---|
| Kortyns volle Testsuite | 647 bestanden, 14 übersprungen (identisch zum Original) |
| Kortyns Stilprüfung (`ruff check`, `ruff format --check`) | sauber |
| Kortyns Typprüfung (`mypy`) | 15 Meldungen in einer erzeugten Protokoll-Datei. Dieselben 15 erscheinen auch auf einer **unveränderten** Kopie, im Original-Ordner keine. Ursache ist also der Ort der Kopie, nicht die Umstellung. Im Original-Ordner ungeprüft. |

Der Patch liegt unter [`docs/kortyn/simclock-umstellung.patch`](../kortyn/simclock-umstellung.patch). Er ist
**nicht angewendet**. Zusätzlich nötig wäre in Kortyn ein Eintrag für die neue Abhängigkeit; siehe
[`packages/simclock/README.md`](../../packages/simclock/README.md).

## Nachprüfen

```bash
uv run pytest
```

```bash
uv run python -m simclock.provenance check --kortyn /pfad/zu/kortyn-robotics
```

## Folgen für Phase 1

- Die Uhr kann Ereignisse nicht abbrechen. Ein ausgefallener Roboter muss deshalb selbst prüfen, ob er noch
  lebt, wenn er geweckt wird. Falls das nicht reicht, kommt eine Erweiterung in ein eigenes Modul; `core.py`
  bleibt wortgleich.
- Die Prioritäten heißen wie in Kortyn (`DELIVERY`, `BRAIN`, `RESUME`, `TICK`). Für Tally bedeutet das:
  Nachricht kommt an, Einsatzleiter entscheidet, Prozess läuft weiter, Roboter-Takt.
