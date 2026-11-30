# Phase 7 – Aufgaben für Menschen: Ergebnis

- Datum: 2026-11-30
- Vorab-Festlegung: [phase-7-vorab.md](phase-7-vorab.md) (Commit `127a5b8`, vor Umsetzung und Messung)
- Messung: `uv run python -m tally.experiments.phase7`, dieselben 100 Startwerte (0 bis 99) wie in Phase 2b
  und Phase 5, Rohdaten in [`daten/phase7-aufgaben-fuer-menschen.json`](daten/phase7-aufgaben-fuer-menschen.json)
- Gemessen in einer Linux-Cloud-Umgebung (4 CPU-Kerne, keine Grafikkarte), Python 3.12

## Kurzfassung

**Alle acht Hypothesen sind bestätigt.** Aus den 29 Meldungen "Ladung liegt auf dem ausgefallenen Roboter"
werden 29 geführte Aufgaben für einen Menschen, und alle 29 werden gelöst: Die Kiste steht im Median nach
**130 s** im Lager (längstens 203 s). Vorher blieb sie bis zum Ende des Laufs auf dem Roboter liegen.

Zwei Dinge gehören gleich dazu gesagt:

- **Die Kennzahl "Eingriff nötig" bleibt bei 29.** Ein Mensch muss weiterhin hin. Neu ist, dass er weiß, wohin,
  und dass die Sache danach erledigt ist.
- **Der Mensch läuft über die Fahrspur, und in der Simulation bremst kein Roboter für ihn.** In 4 der 100 Läufe
  kam ein fahrender Roboter näher als 2 m an den Menschen heran, einmal auf 0,3 m. Das war vorab als Lücke
  benannt und ist jetzt gezählt. Vor einem echten Einsatz muss es gelöst sein.

## Was Tally jetzt tut

Beispiel aus Startwert 0, wörtlich aus dem Logbuch:

```
06:02:47 Ausfall:           Atlas 1 gilt als ausgefallen, weil die Verbindung zu ihm abgebrochen ist.
06:02:47 Aufgabe an Mensch: T7 (K7 von H2-C nach Lager) geht an Jonas: „Jonas: Geh zu L-C, nimm K7 von
                            Atlas 1, bring sie nach L-B (Lager).“, weil K7 auf dem ausgefallenen Atlas 1
                            liegt, kein Roboter sie ihm abnehmen kann und Jonas der nächste freie Mensch ist
                            (4 m Fußweg; Mira wäre 23 m entfernt).
06:02:56 Antwort:           Jonas hat T7 angenommen.
06:03:43 Erledigt:          T7 erledigt: Jonas hat K7 in L-B abgestellt.
```

Die drei Antworten und was Tally daraus macht:

| Antwort des Menschen | Was Tally tut |
|---|---|
| **angenommen** | Stand "Mensch arbeitet", Eintrag im Logbuch |
| **erledigt** | Aufgabe erledigt, Bestand auf den gemeldeten Stellplatz gesetzt; die Abschlusskontrolle kann laufen |
| **geht nicht** | Aufgabe geht an den nächsten freien Menschen, mit Grund im Logbuch |
| keine Antwort binnen 120 s | Angebot wird zurückgezogen, weiter wie bei "geht nicht" |
| niemand übernimmt | Aufgabe blockiert, Meldung an den Leitstand (`kein_mensch_uebernimmt`) |
| angenommen, aber 900 s lang kein "erledigt" | Aufgabe entzogen und blockiert, Meldung an den Leitstand (`bergung_ueberfaellig`) |

Am Bildschirm erscheint dafür der Kasten "Aufgaben für Menschen" mit dem Satz und den Knöpfen. "Erledigt" lässt
sich erst drücken, wenn die Kiste in der Simulation wirklich abgestellt ist; "Geht nicht" nicht mehr, sobald
die Kiste in der Hand ist.

## Vorher und nachher

**C** = Aufbau von Phase 2b (Standard-Flotte) · **Abnahme** = Aufbau von Phase 5 (zwei Kontroll-Roboter, Ziel
als Satz). "Vorher" ist der Stand von `main`, "nachher" derselbe Aufbau mit Aufgaben für Menschen.

| | C vorher | C nachher | Abnahme vorher | Abnahme nachher |
|---|---:|---:|---:|---:|
| Läufe mit Ladung auf ausgefallenem Roboter | 29 | 29 | 29 | 29 |
| davon bloße Meldung | 29 | **0** | 29 | **0** |
| davon geführte Aufgabe für einen Menschen | 0 | **29** | 0 | **29** |
| davon gelöst (Kiste steht laut Simulation im Lager) | 0 | **29** | 0 | **29** |
| Zeit vom Erkennen bis Kiste im Lager, Median | nie | **130 s** | nie | **111 s** |
| Zeit vom Erkennen bis Kiste im Lager, längste | nie | **203 s** | nie | **187 s** |
| Kisten im Lager, Mittel von 8 | 7,56 | **7,85** | 7,56 | **7,85** |
| Läufe mit allen 8 Kisten im Lager | 67 | **93** | 67 | **93** |
| **Läufe "Eingriff nötig"** (Kennzahl) | 29 | 29 | 29 | 29 |
| Läufe "Eingriff vermeidbar" | 26 | 26 | 4 | 4 |
| Läufe ohne Eingriff | 45 | 45 | 67 | 67 |

Lesart: Die Kennzahl bewegt sich nicht, und das soll sie auch nicht. Was sich ändert, ist die Zeile darunter:
Aus "jemand muss irgendwann nachsehen" wird "Mira holt die Kiste, in zwei Minuten steht sie im Lager".

Die 7 Läufe ohne alle 8 Kisten sind die mit blockiertem Abholort (Phase 9).

## Ergebnis je Hypothese

| Nr. | Kriterium | Gemessen (C / Abnahme) | Urteil |
|---|---|---|---|
| H7.0 | Mit abgeschalteten Aufgaben für Menschen derselbe Fingerabdruck wie auf `main`, alle 100 Läufe, beide Aufbauten | 100 von 100 / 100 von 100 identisch | bestätigt |
| H7.1 | In genau den 29 Läufen je eine Aufgabe für einen Menschen, 0 bloße Meldungen mit dieser Ursache, jeder Satz vollständig | 29 Aufgaben in denselben 29 Läufen, 0 bloße Meldungen, 29 von 29 Sätzen vollständig / ebenso | bestätigt |
| H7.2 | 29 von 29 gelöst; Kisten im Mittel 7,85 (mindestens 7,80); 93 Läufe mit allen 8 (mindestens 90) | 29 von 29; 7,85; 93 / 29 von 29; 7,85; 93 | bestätigt |
| H7.3 | Zeit bis zur Lösung: Median höchstens 180 s, längste höchstens 420 s | 130,3 s und 202,8 s / 111,3 s und 187,4 s | bestätigt |
| H7.4 | Jede Zuteilung mit Grund; nach den wahren Positionen war der gewählte Mensch in 100 % der nächste freie (Toleranz 2 m) | 29 von 29 / 29 von 29; kein näherer freier Mensch übergangen | bestätigt |
| H7.5 a | Erster sagt "geht nicht": Aufgabe geht mit Grund an den anderen, 29 von 29 gelöst | 58 Angebote, 29-mal "geht nicht", 29-mal angenommen, 29 von 29 gelöst | bestätigt |
| H7.5 b | Beide sagen "geht nicht": 29 Meldungen `kein_mensch_uebernimmt`, alles blockiert, kein Lauf hängt | 29 Meldungen, 29 blockiert, 29 von 29 Läufen enden | bestätigt |
| H7.5 | Einzeltests "nicht reagiert" (120 s) und "überfällig" (900 s) | beide bestanden (`tests/test_menschen_aufgaben.py`) | bestätigt |
| H7.6 | 0 Doppelbelegungen; jede Aufgabe endet; jede Nachricht an Roboter und Menschen verweist auf einen Eintrag mit Grund; vermeidbare Läufe unverändert; 0 ungeklärt; gleicher Fingerabdruck in 3 Prozessen | 0; 100 von 100; 0 Lücken; 26 / 4 unverändert; 0; identisch | bestätigt |
| H7.7 | Antworten über die Schnittstelle des Leitstands; "erledigt" erst nach dem Abstellen; "geht nicht" gibt weiter; Nachspielen liefert denselben Fingerabdruck; derselbe Ablauf im Browser | alle Schritte bestanden, Fingerabdruck identisch; Browser-Test hier bestanden | bestätigt |

Meine Erwartung zu H7.3 war ein Median zwischen 100 und 160 s; er liegt bei 130 s (C) und 111 s (Abnahme).
Die Vorhersage "7,85 Kisten und 93 Läufe" traf genau zu: Jede der 29 Kisten, die bisher liegen blieb, kommt
jetzt an, und sonst ändert sich nichts.

## Weitere Zahlen (beschreibend)

| | C | Abnahme |
|---|---:|---:|
| Zeit vom Erkennen bis "angenommen", Median / längste | 10,2 s / 13,9 s | 8,4 s / 13,9 s |
| Zeit bis zur Lösung, kürzeste / 90 %-Wert | 55,7 s / 191,3 s | 47,6 s / 162,4 s |
| Fußweg des Menschen bis zum Roboter, Median / längster | 39 m / 94 m | 38 m / 93 m |
| Gelöst von Mira / von Jonas | 20 / 9 | 19 / 10 |
| Mensch musste auf einen anderen Stellplatz ausweichen | 2 von 29 | 1 von 29 |
| Größte Abweichung der Entfernung im Logbuch von der wahren | 1,4 m | 1,3 m |
| Läufe, in denen ein fahrender Roboter näher als 2 m am Menschen war | **4** | **2** |
| kleinster Abstand dabei | **0,30 m** | **1,27 m** |
| Dauer bis zum Ende des Laufs in den 29 Läufen, Median vorher / nachher | 595 s / 575 s | 610 s / 610 s |
| Dauer bis zum Ende des Laufs in den 29 Läufen, längste vorher / nachher | 720 s / 745 s | 720 s / 720 s |

In den 29 Läufen mit "erster sagt geht nicht" dauerte die Lösung im Median 164 s (längstens 215 s), also rund
eine halbe Minute länger, weil der zweite Mensch weiter weg ist. Dort kam ein Roboter in 5 Läufen näher als
2 m an den Menschen, einmal auf **0,08 m**.

Vorab hatte ich erwartet, dass die Läufe länger dauern, weil die Abschlusskontrolle auf den Menschen wartet.
Das trat nicht ein: Der Mensch ist meist fertig, bevor die Roboter die übrigen Kisten geräumt haben.

## Was beim Bauen auffiel und behoben wurde

- **Die Entfernung im Logbuch war in 2 von 58 Zuteilungen um rund 8,5 m zu klein**, die Wahl des Menschen
  aber jedes Mal richtig. Ursache: War ein Mensch gerade von einem Wegpunkt losgegangen, riet der Einsatzleiter
  die Richtung aus der Position, und die lag noch genau auf dem Punkt. Jetzt nimmt er das gemeldete Ziel des
  Menschen dazu. Danach größte Abweichung 1,4 m. Gefunden hat das der Prüfer aus H7.4, bevor die Abnahmetests
  geschrieben waren; H7.4 selbst (der nächste freie Mensch wird gewählt) war davor und danach erfüllt.
- **Der Mensch geht zu dem Fußweg-Punkt, der dem Roboter am nächsten liegt, nicht zu dem mit dem kürzesten
  Gesamtweg.** In einem Lauf (Abnahme) lag der Roboter fast genau zwischen zwei Punkten, und die bis zu 1 s alte
  Position entschied für den Punkt, der 21 m mehr Fußweg bedeutete. So war es vorab festgelegt; ich habe es
  nicht nachträglich geändert. Besser wäre: den Punkt mit dem kürzesten Gesamtweg nehmen. (Mein Prüfer rechnete
  in diesem Fall zuerst mit dem anderen Punkt und meldete 21 m Abweichung; das Logbuch nannte den Weg, den der
  Mensch wirklich ging. Der Prüfer vergleicht jetzt mit dem angewiesenen Weg.)

## Angepasste ältere Tests

Vier vorhandene Tests prüften das alte Verhalten oder die alte Regel. Kein Erfolgskriterium einer früheren
Phase wurde dafür geändert.

| Test | Was geändert wurde | Warum |
|---|---|---|
| `test_dispatcher.py`: Ladung auf ausgefallenem Roboter wird gemeldet | läuft jetzt ausdrücklich mit abgeschalteten Aufgaben für Menschen | prüft das Verhalten des MVP, das es weiter gibt |
| `test_cli.py`: Demo mit gewähltem Ausfall | erwartet jetzt die Aufgabe für Mira und 8 von 8 Kisten | die Demo zeigt das neue Verhalten |
| `test_eingriff.py`: nur eine Ursache ist "nötig" | jetzt drei, nach dem Nachtrag der Kennzahl-Regel | zwei neue Schlüssel für denselben körperlichen Zustand |
| `test_bildschirm.py`: Browser-Test | drei weitere Schritte für H7.7 | neuer Ablauf |

Die Messungen der Phasen 2, 2b und 5 laufen ausdrücklich ohne Aufgaben für Menschen weiter und liefern
bitgleich dieselben Läufe wie auf `main` (H7.0).

## Einschränkungen

- **Menschen auf der Fahrspur sind nicht abgesichert.** In 18 von 29 Fällen (C) liegt der Roboter auf der
  inneren Spur, der Mensch kreuzt die äußere. Die Knoten des toten Roboters sind gesperrt, der Weg dorthin
  nicht. In 4 Läufen (C) und 2 Läufen (Abnahme) fuhr ein Roboter näher als 2 m vorbei, einmal auf 0,3 m (in
  der Messung mit "geht nicht" einmal auf 0,08 m): Das wäre ohne Sicherheits-Scanner am Roboter ein Unfall. Echte Roboter haben solche Scanner; Tally verlässt sich
  hier auf etwas, das es nicht prüft.
- **Die Menschen der Messung sind ideal.** Sie antworten nach 3 bis 15 s, lassen ihre Arbeit sofort liegen,
  tragen jede Kiste und irren nie. "Geht nicht" kam nur, wo die Messung es vorgab. Echte Reaktionszeiten liegen
  eher bei Minuten; die 130 s sind deshalb eine Untergrenze, keine Zusage.
- **"Erledigt" wird geglaubt.** Am Leitstand nimmt die Simulation "erledigt" erst an, wenn die Kiste steht. Bei
  einem echten Menschen kann Tally das nicht prüfen; der Bestand wird nach seiner Meldung gesetzt.
- **Zwei Menschen, eine Aufgabe.** Mehrere Aufgaben gleichzeitig, Schichten, Pausen und Zuständigkeiten sind
  nicht gemessen. Bei einem Ausfall je Lauf gab es nie mehr als eine Aufgabe.
- **Die Messung beweist die Regel, nicht den Nutzen.** Ob ein echter Mensch den Satz versteht und ob 120 s
  Wartezeit bis zum Weitergeben passen, zeigt sie nicht. Das Erste prüft der 2-Minuten-Test nach Phase 8.
- **Ein Bildschirm für alle.** Die Knöpfe sitzen am Leitstand, nicht auf einem Gerät je Mensch, und es gibt
  keine Anmeldung: Jeder kann für jeden antworten.
- **Die Vorhersage zu H7.2 war nicht kühn.** Sie folgte aus der Auszählung der alten Läufe. Sie hätte nur
  scheitern können, wenn die Menschen auf dem Weg Roboter aufgehalten oder eine Kiste nicht erreicht hätten.
- **Der Browser-Test läuft nicht in der automatischen Prüfung auf GitHub** (dort ist kein Browser installiert).
  Der Ablauf über die Schnittstelle des Leitstands läuft dort.

## Was diese Phase nicht zeigt

- Echte Menschen, echte Geräte, echte Reaktionszeiten.
- Den blockierten Abholort (Phase 9) und Kontrollen durch Menschen.
- Ob jemand dafür zahlt.

## Nachprüfen

```bash
uv run pytest tests/test_phase7_acceptance.py tests/test_menschen_aufgaben.py tests/test_leitstand_menschen.py
```

```bash
uv run python -m tally.experiments.phase7
```

```bash
uv run tally demo --seed 0
```
