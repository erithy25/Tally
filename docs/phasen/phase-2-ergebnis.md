# Phase 2 – Einsatzleiter: Ergebnis

- Datum: 2026-11-29
- Vorab-Festlegung: [phase-2-vorab.md](phase-2-vorab.md) (Commit `5db00df`, vor der Umsetzung von Phase 1 und 2)
- Gemessen in einer Linux-Cloud-Umgebung (4 CPU-Kerne, keine Grafikkarte), Python 3.12
- Messung: `python -m tally.experiments.phase2`, 100 Startwerte, je ein zufälliger Ausfall

## Kurzfassung

Fünf von sechs Hypothesen sind bestätigt, **eine ist zur Hälfte widerlegt**. Der Einsatzleiter erkennt jeden
Ausfall, lässt keine Aufgabe hängen, begründet jede Entscheidung im Logbuch, und die Begründungen stimmen.
Durchgefallen ist das Zeitlimit für die Neuvergabe: Nur 10 von 17 Neuvergaben geschahen binnen 2 s.

Wichtigster Befund neben den Kriterien: **In 62 von 100 Läufen muss nach dem Ausfall ein Mensch eingreifen.**
Echte Neuvergabe an einen anderen Roboter gab es nur in 17 Läufen.

## Ergebnis je Hypothese

| Nr. | Kriterium | Gemessen | Urteil |
|---|---|---|---|
| H2.1 | 100 von 100 Ausfällen erkannt; stumm höchstens 8 s, gemeldet höchstens 1 s; kein Fehlalarm in 20 Läufen ohne Ausfall | 100 von 100 erkannt. Stumm (64): 6,5 bis 7,5 s, Median 7,0 s. Gemeldet (36): 0,02 s. Fehlalarme: 0 in den 100 Läufen und 0 in 20 Läufen ohne Ausfall. | bestätigt |
| H2.2 a | Jede Aufgabe endet als *erledigt* oder *blockiert mit Meldung* | 100 von 100 Läufen. Spätestes Ende nach 1 310 von 3 600 erlaubten Sekunden. | bestätigt |
| H2.2 b | Jede neu vergebbare verwaiste Aufgabe wird binnen 2 s neu vergeben | 17 Aufgaben wurden neu vergeben, davon 10 sofort (0 s) und **7 später (6 bis 189 s)** | **widerlegt** |
| H2.3 | Jede gesendete Nachricht und jeder Statuswechsel hat einen Logbuch-Eintrag, jede Entscheidung einen Grund | 1 302 Aufträge und Sofort-Aktionen, 0 ohne Eintrag. 0 Statuswechsel ohne Eintrag. 0 Entscheidungen ohne Grund. | bestätigt |
| H2.4 | Höchstens 1 % der Zuteilungen weicht von der Wahrheit ab, jede Abweichung erklärbar | 855 Zuteilungen, 2 Abweichungen (0,23 %). Beide in den Sekunden zwischen einem Ausfall und seiner Erkennung. | bestätigt, mit Einschränkung unten |
| H2.5 | Gleicher Startwert, 3 getrennte Prozesse: gleicher SHA-256 über Logbuch und Ereignisprotokoll | 3 von 3 gleich, identisch mit dem Lauf im Testprozess | bestätigt |
| H2.6 | 0 Doppelbelegungen in allen 100 Läufen | 0 | bestätigt |

Testsuite gesamt: 112 Tests grün, 1 übersprungen (Live-Vergleich mit Kortyn), 1 als "erwartet fehlschlagend"
markiert. Das ist H2.2 b: Der Test prüft das vorab festgelegte Kriterium unverändert und dokumentiert so
dauerhaft, dass es nicht erfüllt ist.

## Warum H2.2 b durchfällt

Der Einsatzleiter vergibt eine Aufgabe erst, wenn ein Roboter **frei** ist. Sind beim Ausfall alle fähigen
Roboter unterwegs, wartet die verwaiste Aufgabe, bis einer fertig wird. Die 7 späten Fälle warteten 6, 9, 17,
35, 49, 95 und 189 s; alle 7 wurden danach erledigt.

Das Kriterium verlangte "binnen 2 s, wenn ein fähiger Roboter mit Weg existiert". Ein fähiger Roboter existierte
in allen 7 Fällen, er war nur beschäftigt. Wie formuliert ist das Kriterium also verfehlt. Gemeint war "ein
*freier* fähiger Roboter"; das stand aber nicht da, und nachträglich umdeuten wäre unehrlich.

Zusätzlich bevorzugt die Zuteilung verwaiste Aufgaben nicht: Wird ein Roboter frei, bekommt er die Aufgabe mit
dem kürzesten Anfahrtsweg, nicht die älteste. Im längsten Fall (189 s) kamen deshalb andere Aufgaben zuerst.

## Was nach einem Ausfall passiert (100 Läufe)

| Lage beim Ausfall | Läufe | Was der Einsatzleiter tat |
|---|---:|---|
| Roboter hatte keine Aufgabe | 45 | Knoten gesperrt, sonst nichts nötig (22-mal war es der einzige Kontroll-Roboter: Kontrolle an Mensch gemeldet) |
| Roboter trug die Ladung bereits | 29 | Aufgabe blockiert, Mensch gefragt (Ladung muss geborgen werden) |
| Aufgabe verwaist, neu vergeben | 17 | anderer Roboter übernahm, alle 17 erledigt |
| Aufgabe verwaist, kein Weg mehr | 9 | Aufgabe blockiert, Mensch gefragt (Abholort gesperrt oder unerreichbar) |

Gründe aller 109 Meldungen an den Menschen:

| Grund | Anzahl |
|---|---:|
| Kein freier Weg mehr (Zufahrt oder Ausfahrt eines Stellplatzes gesperrt) | 41 |
| Ladung liegt auf dem ausgefallenen Roboter | 29 |
| Einziger Kontroll-Roboter ausgefallen | 22 |
| Abholort durch den ausgefallenen Roboter gesperrt | 15 |
| Roboter kommt zu keinem Parkplatz mehr | 2 |

## Nutzen der Ausfallbehandlung (beschreibend, ohne Bestehen oder Durchfallen)

| | Mit Ausfallbehandlung | Ohne (Einsatzleiter ignoriert Ausfälle) | Ohne Ausfall (20 Läufe) |
|---|---:|---:|---:|
| Kisten im Lager, Mittel von 8 | 7,18 | 5,52 | 8,0 |
| Läufe mit allen 8 Kisten im Lager | 60 von 100 | 44 von 100 | 20 von 20 |
| Läufe, in denen jede Aufgabe ein Ende fand | 100 von 100 | 22 von 100 | 20 von 20 |
| Dauer bis zum Ende, Median | 558 s | nicht beendet (Abbruch nach 1 800 s) | 570 s |

Die Erwartung "mit Neuvergabe deutlich mehr Kisten" trifft zu (+1,66 Kisten im Mittel). Der Gewinn kommt aber
überwiegend vom **Sperren und Umleiten** (72 Umleitungen), nicht von der Neuvergabe (17).

## Einschränkungen und Abweichungen

- **H2.4, andere Erklärung als vorab genannt.** Vorab stand als zulässige Erklärung "veraltete
  Positionsmeldungen". Die 2 Abweichungen haben eine verwandte, aber andere Ursache: Ein Roboter war bereits
  ausgefallen, der Einsatzleiter konnte es noch nicht wissen (Erkennung dauert bis 7,5 s) und rechnete mit einem
  Weg über den blockierten Knoten (81,7 m statt tatsächlich 85,0 m). Die Wahl des Roboters war in beiden
  Fällen trotzdem richtig. Ich werte das als bestanden, weise aber darauf hin, dass die Erklärung nicht
  wörtlich die vorab genannte ist.
- **Ein Logikfehler wurde durch einen Test gefunden und vor der Messung behoben.** Ein Roboter, dessen eigener
  Parkplatz durch den Ausfall unerreichbar wurde, galt fälschlich als für alle Aufgaben unbrauchbar. Jetzt
  weicht er auf einen freien Parkplatz aus. Die Zahlen oben stammen vom Stand nach der Korrektur.
- **Eine Begründung im Logbuch war zunächst unwahr** ("der einzige freie Roboter mit der Fähigkeit Transport",
  obwohl ein zweiter frei, aber ohne freien Abstellplatz war). Der Satz lautet jetzt "als einziger freier
  Roboter ... die Aufgabe gerade ausführen kann". H2.4 hätte diesen Fehler nicht gefunden, weil es nur
  Entfernungen nachrechnet, nicht den Wortlaut.
- **Der vierte Transporter steht meist.** Es gibt nur 3 Abstellplätze im Lager, und ein Abstellplatz wird schon
  bei der Zuteilung reserviert. Der vierte Roboter kommt deshalb erst zum Zug, wenn einer ausfällt. Das kostet
  Durchsatz, liefert aber die Reserve für sofortige Neuvergaben.
- **Menschen bekommen keine Aufgaben.** Eine "Meldung an den Menschen" ist ein Logbuch-Eintrag, kein
  zugewiesener Arbeitsschritt.
- Die Startwerte variieren nur den Ausfall und die Wege der Menschen. Die Roboter verhalten sich sonst in jedem
  Lauf gleich; 100 Läufe sind deshalb weniger verschieden, als die Zahl vermuten lässt.

## Bewertung

Die Technik trägt: Erkennen, Sperren, Umleiten, Begründen funktionieren verlässlich und nachprüfbar.

Die Produktaussage "fällt ein Roboter aus, verteilt das System neu, ohne zu fragen" stimmt in dieser
Simulation aber nur für rund ein Sechstel der Ausfälle. In 62 % der Fälle muss ein Mensch ran. Zwei Ursachen:

1. **Die Karte.** Jeder Stellplatz hat genau eine Zufahrt und eine Ausfahrt. Ein liegengebliebener Roboter
   sperrt bis zu zwei Stellplätze (41 Meldungen).
2. **Die Physik.** Ladung auf einem toten Roboter kann kein anderer Roboter holen (29 Meldungen). Das ist
   in echten Anlagen genauso.

## Folgen für die nächsten Phasen

- Phase 3 (Sprache) ändert an diesen Zahlen nichts; die Erlaubnis-Abfrage kann die vorhandenen Meldungen nutzen.
- Nach dem MVP lohnen sich, in dieser Reihenfolge: zweite Zufahrt je Stellplatz, Bergungsaufgaben für Menschen,
  verwaiste Aufgaben bevorzugen, Abstellplatz erst beim Aufladen reservieren.

## Nachprüfen

```bash
uv run pytest tests/test_phase2_acceptance.py
```

```bash
uv run python -m tally.experiments.phase2
```

```bash
uv run tally demo --seed 7
```

## Nachtrag vom 2026-11-29: Phase 2b

Die beiden ersten Punkte aus "Folgen für die nächsten Phasen" sind umgesetzt und gemessen: zweite Zufahrt je
Stellplatz und Vorrang für verwaiste Aufgaben. Läufe mit Eingriff: 62 → 55. Siehe
[phase-2b-ergebnis.md](phase-2b-ergebnis.md). Die Zahlen oben beschreiben den Stand davor; er lässt sich mit
`build_mission(..., second_access=False, prefer_orphans=False)` weiterhin exakt nachstellen.
