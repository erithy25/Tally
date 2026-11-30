# Phase 9b – Vorrang für umgelagerte Kisten: Ergebnis

- Datum: 2026-11-30
- Vorab-Festlegung: [phase-9b-vorab.md](phase-9b-vorab.md) (Commit `5f844cf`, vor Umbau und Messung)
- Messung: `uv run python -m tally.experiments.phase9b`, dieselben 100 Startwerte (0 bis 99), Rohdaten in
  [`daten/phase9b-vorrang-umgelagerte-kisten.json`](daten/phase9b-vorrang-umgelagerte-kisten.json)
- Gemessen in einer Linux-Cloud-Umgebung (4 CPU-Kerne, keine Grafikkarte), Python 3.12

## Kurzfassung

**Alle fünf Hypothesen sind bestätigt.** Bekommt eine umgelagerte Kiste Vorrang, sobald ein Roboter frei wird,
steht sie im Abnahme-Aufbau im Median nach **353 s** im Lager statt nach 468 s. Die Grenze von 420 s aus H9.3
ist damit eingehalten. Die Läufe dauern insgesamt nicht länger.

**H9.3 selbst bleibt für Phase 9 als verfehlt stehen.** Das Kriterium wurde nicht geändert; geändert wurde
Tallys Regel, mit einer neuen Hypothese vor dem Umbau. Die Messungen von Phase 9 laufen ohne die neue Regel
weiter und liefern bitgleich dieselben Läufe.

## Vorher und nachher

"Vorher" ist Phase 9 (umgelagerte Kisten reihen sich ein), "nachher" mit Vorrang.

| | C vorher | C nachher | Abnahme vorher | Abnahme nachher |
|---|---:|---:|---:|---:|
| Zeit bis ins Lager, Median | 374 s | 371 s | **468 s** | **353 s** |
| Zeit bis ins Lager, längste | 555 s | 514 s | 686 s | 594 s |
| Zeit bis in den Nachbar-Stellplatz, Median | 118 s | 118 s | 109 s | 109 s |
| Umgelagerte Kisten im Lager angekommen | 15 von 15 | 15 von 15 | 15 von 15 | 15 von 15 |
| Läufe mit allen 8 Kisten | 100 | 100 | 100 | 100 |
| Dauer bis zum Ende in den 7 Läufen, Median | 695 s | 695 s | 805 s | 805 s |

## Ergebnis je Hypothese

| Nr. | Kriterium | Gemessen (C / Abnahme) | Urteil |
|---|---|---|---|
| H9b.0 | Mit abgeschaltetem Vorrang derselbe Fingerabdruck wie nach Phase 9, alle 100 Läufe | 100 von 100 / 100 von 100 identisch | bestätigt |
| H9b.1 | Bis ins Lager: Median höchstens 420 s, längste höchstens 900 s, in beiden Aufbauten | 371 s und 514 s / 353 s und 594 s | bestätigt |
| H9b.2 | 100 Läufe mit allen 8 Kisten, 15 von 15 angekommen, 0 Doppelbelegungen, jede Aufgabe endet, jede Nachricht begründet, 29 Bergungen gelöst; Nachbar-Stellplatz in den Grenzen | alles erfüllt / alles erfüllt | bestätigt |
| H9b.3 | Dauer bis zum Ende in den 7 Läufen im Median höchstens 30 s länger; nur diese 7 Läufe ändern sich | 0 s länger, genau die 7 Läufe / 0 s länger, genau die 7 Läufe | bestätigt |
| H9b.4 | Jede Zuteilung einer umgelagerten Kiste nennt den Vorrang; höchstens 1 % Abweichungen beim Prüfer aus H2.4 | Grund genannt; 0,22 % / 0,21 % | bestätigt |

Meine Erwartung für den Abnahme-Aufbau war ein Median zwischen 320 und 400 s; gemessen sind 353 s.

## Was sich im Logbuch ändert

Wörtlich aus dem Abnahme-Aufbau, Startwert 25:

```
Neu vergeben: T1 (K1 von H2-B nach Lager) neu vergeben an Atlas 1, vorher Atlas 2, weil umgelagerte Kisten
              Vorrang haben und er als einziger freier Roboter mit der Fähigkeit Transport die Aufgabe gerade
              ausführen kann (71 m, 59 s bis H2-B).
```

## Einschränkungen

- **Die Vorhersage war nicht blind.** Ich kannte Ursache und Zahlen aus Phase 9, bevor ich die Regel schrieb.
  Die Hypothese hätte scheitern können, war aber keine kühne.
- **Andere Kisten kommen später.** Der Vorrang nimmt den übrigen Aufgaben einen Roboter weg. Für den Lauf als
  Ganzes ist das gleichgültig (Ende unverändert); welche einzelne Kiste wie viel später ankommt, ist nicht
  ausgewertet.
- **15 Kisten in 7 Läufen.** Der Median stützt sich auf 15 Werte je Aufbau.
- **Im Aufbau C bringt die Regel fast nichts** (374 s auf 371 s). Dort war nie ein Roboter knapp.
- Es bleibt bei Eingriffen: Die Kennzahl (29 nötig, 4 vermeidbar im Abnahme-Aufbau) bewegt sich auch hier
  nicht.

## Nachprüfen

```bash
uv run pytest tests/test_phase9b_acceptance.py
```

```bash
uv run python -m tally.experiments.phase9b
```
