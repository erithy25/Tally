# Phase 5 – Abnahme des MVP: Ergebnis

- Datum: 2026-11-30
- Vorab-Festlegung: [phase-5-vorab.md](phase-5-vorab.md) (Commit `dd65bdf`, vor den Abnahmetests und vor jeder
  Messung mit der Abnahme-Flotte)
- Messung: `python -m tally.experiments.phase5`, 100 Startwerte, Rohdaten in
  [`daten/phase5-abnahme.json`](daten/phase5-abnahme.json)
- Gemessen in einer Linux-Cloud-Umgebung (4 CPU-Kerne, keine Grafikkarte), Python 3.12

## Kurzfassung

**Alle sechs Punkte des Auftrags sind erfüllt**, jeder durch mindestens einen eigenen automatischen Test. Die
Vorhersage zur Kennzahl "Eingriffe" trifft in allen vier Teilen zu.

Abnahme-Aufbau: 5 Roboter (3 Transporter, 2 Kontroll-Roboter), 2 Menschen, das Ziel als Satz "Halle 2 bis heute
Abend leer räumen", ein zufälliger Ausfall je Lauf.

## Die sechs Punkte

| Nr. | Punkt im Auftrag | Gemessen | Urteil |
|---|---|---|---|
| H5.1 | 5 simulierte Roboter und 2 simulierte Menschen laufen auf einer Karte | Alle 7 stehen mit Position auf der Karte des Einsatzleiters. Im Fahrbetrieb legt jeder mindestens 50 m zurück. 0 Doppelbelegungen in 100 Läufen. | erfüllt |
| H5.2 | Ein Ziel in normaler Sprache wird eingegeben, zerlegt und verteilt | Der Satz wird zu 8 Transportaufgaben und 1 Kontrolle. In der ersten simulierten Sekunde gehen Aufträge an 3 Roboter. Das Logbuch nennt den Satz wörtlich und wie er verstanden wurde. | erfüllt |
| H5.3 | Ein zufällig ausgefallener Roboter wird erkannt und seine Aufgabe neu vergeben | 100 von 100 Ausfällen erkannt (stumm 6,5 bis 7,5 s, gemeldet 0,02 s), 0 Fehlalarme. 32 Läufe mit Neuvergabe (verlangt: mindestens 15); alle 32 neu vergebenen Aufgaben wurden erledigt. Keine Aufgabe ohne Ende. | erfüllt |
| H5.4 | Jede Entscheidung steht im Logbuch | 1 329 Aufträge und Sofort-Aktionen, 0 ohne Eintrag. 0 Statuswechsel ohne Eintrag. 0 Entscheidungen ohne Grund. Von 921 Zuteilungen weichen 2 von der Wahrheit ab (0,22 %), beide während eines noch unerkannten Ausfalls. | erfüllt |
| H5.5 | Alles läuft ohne Internet und ist reproduzierbar | (a) 0 Verbindungsversuche während der 100 Läufe (gezählt). (b) Der Bildschirm ruft im Browser-Test keine fremde Adresse auf. (c) Laufzeit-Abhängigkeiten: nur `pydantic` und das eigene `simclock`. (d) Gleicher Fingerabdruck in 3 getrennten Prozessen. | erfüllt |
| H5.6 | Es gibt Tests, die genau diese Punkte prüfen | `tests/test_phase5_acceptance.py`: 14 Tests, je Punkt mindestens einer, alle grün | erfüllt |

Was mit der Aufgabe des ausgefallenen Roboters geschah (100 Läufe):

| Lage beim Ausfall | Läufe | Was geschah |
|---|---:|---|
| Roboter hatte keine Aufgabe | 35 | Knoten gesperrt, sonst nichts nötig |
| Aufgabe verwaist, Ladung noch am Abholort | 36 | 32 neu vergeben und erledigt; 4 blockiert, weil der Roboter im Abholort selbst liegt |
| Roboter trug die Ladung bereits | 29 | Aufgabe blockiert, Mensch gefragt |

## Kennzahl "Eingriffe durch Menschen"

Einteilung nach [kennzahl-eingriffe.md](../kennzahl-eingriffe.md).

| Läufe von 100 | Phase 2 | Phase 2b | **Abnahme** | Vorhersage |
|---|---:|---:|---:|---|
| **Eingriff nötig** (Ladung auf ausgefallenem Roboter) | 29 | 29 | **29** | 25 bis 40: trifft zu |
| **Eingriff vermeidbar** | 33 | 26 | **4** | höchstens 12: trifft zu |
| davon durch den Testaufbau | 22 | 22 | **0** | 0: trifft zu |
| davon durch die Anlage | 11 | 4 | 4 | |
| davon durch den Einsatzleiter | 0 | 0 | **0** | 0: trifft zu |
| Kein Eingriff | 38 | 45 | **67** | |

Lesart: Mit der zweiten Zufahrt und dem zweiten Kontroll-Roboter bleiben 4 vermeidbare Läufe, alle aus
demselben Grund (der Roboter stirbt im Abholort; kommt laut Absprache nach dem MVP). **Kein einziger Eingriff
geht auf eine Entscheidung des Einsatzleiters zurück.** Die 29 nötigen Eingriffe sind Ladung auf einem toten
Roboter; das löst keine Software.

## Weitere Zahlen (beschreibend)

| | Abnahme, mit Ausfall | Abnahme, ohne Ausfall (20 Läufe) |
|---|---:|---:|
| Kisten im Lager, Mittel von 8 | 7,56 | 8,0 |
| Läufe mit allen 8 Kisten im Lager | 67 von 100 | 20 von 20 |
| Dauer bis zum Ende, Median | 615 s | 545 s |
| Neuvergaben | 32 | 0 |
| Umleitungen | 72 | 0 |
| Wartezeit bis zur Neuvergabe, Median | 39 s | |

## Einschränkungen

- **Neuvergabe dauert jetzt länger.** Mit 3 Transportern für 3 Stellplätze ist niemand in Reserve. Eine
  verwaiste Aufgabe wartet im Mittel 39 s (längstens 185 s), bis ein Roboter frei wird. Nur 1 von 32
  Neuvergaben geschah binnen 2 s. Das in Phase 2 verfehlte 2-Sekunden-Kriterium wäre hier noch deutlicher
  verfehlt; es ist kein Kriterium dieser Phase, gehört aber gesagt.
- **Die 29 nötigen Eingriffe sind derselbe Wert wie vorher.** Das ist zum Teil Zufall der Startwerte: Die
  Flotte ist anders zusammengesetzt, die Zahl blieb trotzdem gleich. Ich hatte "25 bis 40" vorhergesagt und
  keine genaue Zahl.
- **Ein einziger Satz.** Alle 100 Läufe verwenden dasselbe Ziel. Wie gut das Sprachmodell andere Sätze
  versteht, zeigt Phase 3 (30 von 30 Test-Zielen), nicht diese Abnahme.
- **H5.5 a zählt Verbindungsversuche im Testprozess.** Das belegt, dass der Einsatzleiter nichts aufruft. Es
  ist kein Test mit gezogenem Netzwerkkabel.
- **Der Browser-Test (Teil von H5.5 b) läuft nicht in der automatischen Prüfung auf GitHub**, weil dort kein
  Browser installiert ist. Er wird dort übersprungen. Hier lief er durch.
- **Die Startwerte variieren nur den Ausfall und die Wege der Menschen.** 100 Läufe sind weniger verschieden,
  als die Zahl vermuten lässt.
- **Nicht auf Windows und nicht auf einem Jetson gelaufen.** Entwickelt und gemessen nur unter Linux.

## Was die Abnahme nicht zeigt

- Echte Hardware, echten Funk, einen echten MQTT-Vermittler.
- Tempo des Sprachmodells auf der RTX 3060 Ti oder dem Jetson.
- Ob Bediener den Bildschirm verstehen.
- Ob jemand dafür zahlt.

## Nachprüfen

```bash
uv run pytest tests/test_phase5_acceptance.py
```

```bash
uv run python -m tally.experiments.phase5
```
