# Phase 1 – Welt: Ergebnis

- Datum: 2026-11-29
- Vorab-Festlegung: [phase-1-vorab.md](phase-1-vorab.md) (Commit `5db00df`, vor der Umsetzung)
- Gemessen in einer Linux-Cloud-Umgebung (4 CPU-Kerne, keine Grafikkarte), Python 3.12

## Kurzfassung

Alle sechs Hypothesen sind bestätigt. Es gibt eine simulierte Anlage mit 5 Robotern von 3 erfundenen Herstellern
und 2 Menschen. Die Roboter sprechen ausschließlich Nachrichten nach VDA 5050 3.0.0. Ein Einsatzleiter fehlt
noch; ein Zufallsfahrer bewegt die Roboter.

## Ergebnis je Hypothese

| Nr. | Kriterium | Gemessen | Urteil |
|---|---|---|---|
| H1.1 | Gleicher Startwert, 3 getrennte Prozesse, verschiedene `PYTHONHASHSEED`: gleicher SHA-256 | 3 von 3 gleich, identisch mit dem Lauf im Testprozess; anderer Startwert liefert anderes Protokoll | bestätigt |
| H1.2 | 100 Startwerte je 600 s: 0 Doppelbelegungen | 0 Verstöße bei 16 656 Fahrten zwischen Knoten. Der Prüfer rechnet nur aus den Bewegungen im Protokoll und erkennt eine absichtlich eingebaute Doppelbelegung. | bestätigt |
| H1.3 | 100 % der Nachrichten bestehen die offiziellen Schemas 3.0.0 | 3 Läufe vollständig geprüft, 0 Fehler. Je Lauf rund 1 350 `state`, 2 400 `visualization`, 40 `order`, 5 bis 6 `connection`. | bestätigt, mit Einschränkung unten |
| H1.4 | Ausfall sichtbar: stumm höchstens 8 s, gemeldet höchstens 1 s | 100 von 100 sichtbar. Stumm (64 Fälle): 6,5 bis 7,5 s, Median 7,0 s. Gemeldet (36 Fälle): 0 s. | bestätigt |
| H1.5 | Jeder Roboter und Mensch legt mindestens 50 m zurück | Roboter 412 bis 615 m, Menschen 310 und 474 m in 600 s | bestätigt |
| H1.6 | 600 simulierte Sekunden in unter 5 s echter Zeit | 0,41 s im Mittel über 100 Läufe (rund 1 500-fache Echtzeit) | bestätigt |

Testsuite gesamt: 84 Tests grün, 1 übersprungen (Live-Vergleich mit Kortyn, braucht einen Kortyn-Checkout).

## Einschränkungen und Abweichungen

- **H1.3, Sofort-Aktionen:** Der Zufallsfahrer sendet keine `instantActions`. Diese Nachrichtenart ist deshalb
  nicht im 600-s-Lauf, sondern in einem eigenen Test (Auftrag abbrechen) gegen das Schema geprüft. Das
  Kriterium "in einem 600-s-Lauf" ist für diese eine Nachrichtenart also nur sinngemäß erfüllt.
- **Schema-Prüfung ist nicht Konformität.** Die Schemas prüfen Aufbau und Feldnamen, nicht das Verhalten. Tally
  bleibt "angelehnt an VDA 5050": kein MQTT-Vermittler, keine Selbstauskunft (`factsheet`), keine stufenweise
  Freigabe, keine Zonen. Details in der Vorab-Festlegung.
- **Zwei Plausibilitäts-Schwellen in den Tests waren zu hoch geraten** (erwartete Mindestzahl an Fahrten und
  Aufträgen) und wurden nach der ersten Messung gesenkt. Sie waren keine vorab festgelegten Kriterien, sondern
  Schutz gegen leere Läufe. Die Kriterien selbst wurden nicht angefasst.
- **Stau nach Ausfall, wie erwartet:** Ohne Ausfall macht die Flotte rund 350 Fahrten in 600 s, mit Ausfall im
  Mittel 167 und im schlechtesten Lauf 74. Ohne Einsatzleiter warten Roboter für immer hinter einem
  liegengebliebenen. Das ist die Aufgabe von Phase 2 und war ausdrücklich kein Kriterium dieser Phase.
- **Ein Testfall war falsch gedacht** (ein Mensch war vor dem Roboter im Stellplatz, was der Test nicht
  vorsah). Korrigiert wurde der Test, nicht das Verhalten.

## Nebenbefund zu VDA 5050

Im offiziellen Tag `3.0.0` sind die Schema-Dateien `order`, `factsheet` und `visualization` kein gültiges JSON
(überzähliges Komma). Im Hauptzweig des Repositories ist das behoben. Tally lädt die unveränderten Dateien und
entfernt das Komma beim Laden.

## Was es jetzt gibt

| Baustein | Datei | Aufgabe |
|---|---|---|
| Karte | `src/tally/world/sitemap.py`, `sites.py` | Wegenetz "Basis Alpha": zwei Einbahn-Spuren, 10 Stellplätze, 5 Parkplätze, Fußwege |
| Physische Welt | `src/tally/world/world.py` | Wer steht wo, wer trägt was. Nur für Roboter, Menschen und Tests lesbar. |
| Nachrichten | `src/tally/vda5050/` | Aufbau nach VDA 5050 3.0.0, offizielle Schemas liegen bei |
| Vermittler | `src/tally/bus.py` | Verteilt Nachrichten wie MQTT, inklusive "letztem Willen" |
| Roboter | `src/tally/sim/robot.py` | Führt Aufträge aus, hält Abstand, meldet Zustand, kann ausfallen |
| Mensch | `src/tally/sim/human.py` | Läuft zwischen Arbeitsplätzen, belegt Stellplätze |
| Prüfer | `src/tally/audit.py` | Rechnet unabhängig aus dem Ereignisprotokoll nach |

## Nachprüfen

```bash
uv run pytest tests/test_phase1_acceptance.py
```

## Folgen für Phase 2

- Die Verzögerung bis zur Erkennung eines stummen Ausfalls liegt bei 6,5 bis 7,5 s. Das vorab festgelegte
  Limit von 8 s für den Einsatzleiter ist damit knapp, aber erreichbar.
- Ein Roboter, der beim Fahren ausfällt, blockiert zwei Knoten. Der Einsatzleiter muss beide sperren.

## Nachtrag vom 2026-11-29: Nachmessung auf der neuen Karte

In Phase 2b bekam jeder Stellplatz eine zweite Zufahrt und Ausfahrt, und der Zufallsfahrer eine einfache
Reservierungsregel. Alle sechs Kriterien dieser Phase wurden mit denselben 100 Startwerten neu gemessen und
gelten weiter (0 Doppelbelegungen bei 18 244 Fahrten). Die Gegenüberstellung steht in
[phase-2b-ergebnis.md](phase-2b-ergebnis.md). Die Zahlen oben beschreiben die alte Karte.
