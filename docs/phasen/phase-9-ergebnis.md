# Phase 9 – Blockierter Abholort: Ergebnis

- Datum: 2026-11-30
- Vorab-Festlegung: [phase-9-vorab.md](phase-9-vorab.md) (Commit `87c8fe4`, vor Umsetzung und Messung)
- Messung: `uv run python -m tally.experiments.phase9`, dieselben 100 Startwerte (0 bis 99), Rohdaten in
  [`daten/phase9-blockierter-abholort.json`](daten/phase9-blockierter-abholort.json)
- Gemessen in einer Linux-Cloud-Umgebung (4 CPU-Kerne, keine Grafikkarte), Python 3.12

## Kurzfassung

**Sechs von sieben Hypothesen sind bestätigt, eine ist zum Teil widerlegt.**

Bleibt ein Roboter im Abholort liegen, trägt jetzt ein Mensch die dort stehenden Kisten in den
Nachbar-Stellplatz, und ein Roboter fährt sie von dort ins Lager. **In 100 von 100 Läufen kommen alle 8 Kisten
an**, in beiden Aufbauten. Im Abnahme-Aufbau gibt es in 100 Läufen keine einzige bloße Meldung und keine
blockierte Aufgabe mehr.

Was dazu gesagt werden muss:

- **Widerlegt ist ein Teil von H9.3:** Im Abnahme-Aufbau steht die Kiste im Median erst nach **468 s** im
  Lager; vorhergesagt waren höchstens 420 s. Die übrigen drei Zeitgrenzen sind dort eingehalten, im Aufbau C
  alle vier.
- **Die 4 Läufe bleiben nach der Regel "vermeidbar".** Ein Mensch muss weiterhin hin. Die Kennzahl bewegt sich
  nicht: 29 nötig, 4 vermeidbar (Abnahme). Wer sie auf 0 bringen will, braucht eine andere Halle (Weg B in der
  Vorab-Festlegung), nicht mehr Software.

## Was Tally jetzt tut

Beispiel aus dem Abnahme-Aufbau, Startwert 25. Atlas 2 bleibt in H2-A liegen, dort stehen K1, K2 und K3:

```
06:00:34 Ausfall:            Atlas 2 gilt als ausgefallen, weil die Verbindung zu ihm abgebrochen ist.
06:00:34 Aufgabe für Mensch: T1 (K1 von H2-A nach Lager) geht an Mira: „Mira: Geh zu H2-A, nimm K1 aus dem
                             Stellplatz, bring sie nach H2-B (Halle 2).“, weil der Abholort H2-A durch den
                             ausgefallenen Atlas 2 gesperrt ist, kein Roboter K1 dort holen kann und Mira der
                             nächste freie Mensch ist (23 m Fußweg; Jonas wäre 63 m entfernt).
06:00:34 Aufgabe für Mensch: T2 (K2 von H2-A nach Lager) geht an Jonas: … und Jonas der einzige freie Mensch
                             ist (63 m Fußweg).
06:01:56 Antwort:            Mira hat K1 von H2-A nach H2-B umgelagert; T1 ist wieder offen für einen Roboter.
06:01:56 Aufgabe für Mensch: T3 (K3 von H2-A nach Lager) geht an Mira: …
06:02:13 Antwort:            Jonas hat K2 von H2-A nach H2-B umgelagert; T2 ist wieder offen für einen Roboter.
06:03:47 Antwort:            Mira hat K3 von H2-A nach H2-B umgelagert; T3 ist wieder offen für einen Roboter.
06:13:23 Hinweis:            Ziel Z1 abgeschlossen: 9 von 9 Aufgaben erledigt.
```

Der Mensch trägt zehn Meter, der Roboter fährt den Rest. Der Mensch tritt dabei nur vom Fußweg an den
Stellplatz heran; die Fahrspur kreuzt er nicht.

## Vorher und nachher

"Vorher" ist der Stand nach Phase 8, "nachher" derselbe Aufbau mit Umlagern.

| | C vorher | C nachher | Abnahme vorher | Abnahme nachher |
|---|---:|---:|---:|---:|
| Läufe mit blockiertem Abholort | 7 | 7 | 7 | 7 |
| Kisten im blockierten Abholort | 15 | 15 | 15 | 15 |
| davon bloße Meldung | 15 | **0** | 15 | **0** |
| davon vom Menschen umgelagert und im Lager angekommen | 0 | **15** | 0 | **15** |
| Kisten im Lager, Summe über 100 Läufe (von 800) | 785 | **800** | 785 | **800** |
| **Läufe mit allen 8 Kisten im Lager** | 93 | **100** | 93 | **100** |
| Blockierte Aufgaben insgesamt | 37 | 22 | 15 | **0** |
| Bloße Meldungen insgesamt | 37 | 22 | 15 | **0** |
| Läufe "Eingriff nötig" (Kennzahl) | 29 | 29 | 29 | 29 |
| Läufe "Eingriff vermeidbar" (Kennzahl) | 26 | 26 | 4 | 4 |
| Dauer bis zum Ende in den 7 Läufen, Median | 515 s | 695 s | 595 s | 805 s |

Die 22 blockierten Aufgaben, die im Aufbau C bleiben, sind die Abschlusskontrollen nach Ausfall des einzigen
Kontroll-Roboters (Ursache Testaufbau, seit Phase 2b bekannt). Im Abnahme-Aufbau gibt es sie nicht.

Die betroffenen Läufe dauern rund drei Minuten länger. Das ist kein Rückschritt: Vorher endeten sie früher,
weil Kisten stehen blieben.

## Ergebnis je Hypothese

| Nr. | Kriterium | Gemessen (C / Abnahme) | Urteil |
|---|---|---|---|
| H9.0 | Mit abgeschaltetem Umlagern derselbe Fingerabdruck wie nach Phase 8, alle 100 Läufe | 100 von 100 / 100 von 100 identisch | bestätigt |
| H9.1 | In genau den 7 Läufen 15 Aufgaben zum Umlagern, 0 bloße Meldungen, jeder Satz vollständig | 15 Aufgaben in denselben 7 Läufen, 0 Meldungen, 15 von 15 Sätzen / ebenso | bestätigt |
| H9.2 | 100 von 100 Läufen mit allen 8 Kisten (Summe 800); im Abnahme-Aufbau keine blockierte Aufgabe | 100 Läufe, 800 Kisten / 100 Läufe, 800 Kisten, 0 blockiert | bestätigt |
| H9.3 | Bis in den Nachbar-Stellplatz: Median höchstens 180 s, längste höchstens 360 s | 118 s und 196 s / 109 s und 320 s | bestätigt |
| H9.3 | Bis ins Lager: Median höchstens 420 s, längste höchstens 900 s | 374 s und 555 s / **468 s** und 686 s | **im Abnahme-Aufbau widerlegt** (Median) |
| H9.4 | Der gewählte Mensch war in 100 % der Zuteilungen der nächste freie (wahre Positionen, Toleranz 2 m) | 44 von 44 / 44 von 44 (15 Umlagerungen und 29 Bergungen) | bestätigt |
| H9.5 | 0 Doppelbelegungen; jede Aufgabe endet; jede Nachricht verweist auf einen Eintrag mit Grund; gleicher Fingerabdruck in 3 Prozessen; Kennzahl je Lauf unverändert; die 29 Bergungen weiter gelöst | alles erfüllt; nur die 7 Läufe mit blockiertem Abholort unterscheiden sich vom Stand nach Phase 8 | bestätigt |
| H9.6 a | Erster sagt "geht nicht": alle 15 Kisten kommen trotzdem an | 15-mal "geht nicht", 15-mal angenommen, 15 von 15 im Lager | bestätigt |
| H9.6 b | Beide sagen "geht nicht": 15 Meldungen an den Leitstand, Aufgaben blockiert, kein Lauf hängt | 15 Meldungen `abholort_gesperrt`, 15 blockiert, 7 von 7 Läufen enden | bestätigt |

### Warum H9.3 im Abnahme-Aufbau verfehlt ist

Der Mensch ist nicht das Problem: Die Kiste steht dort im Median nach 109 s im Nachbar-Stellplatz. Danach
wartet sie auf einen freien Roboter. Der Abnahme-Aufbau hat nur 3 Transporter; nach dem Ausfall teilen sich 2
die ganze Arbeit, im Aufbau C sind es 3. Ich hatte 250 bis 350 s erwartet und die Grenze bei 420 s gesetzt;
das war für zwei verbleibende Transporter zu knapp gerechnet. Die Grenze bleibt, wie sie war, und der Test ist
als "erwartet fehlschlagend" mit diesem Grund festgehalten.

Abhilfe wäre nicht schnelleres Umlagern, sondern Vorrang: Umgelagerte Kisten könnten vor den übrigen an die
Reihe kommen, wie verwaiste Aufgaben seit Phase 2b. Das ist nicht umgesetzt.

## Weitere Zahlen (beschreibend)

| | C | Abnahme |
|---|---:|---:|
| Umgelagert von Mira / von Jonas | 10 / 5 | 7 / 8 |
| Mensch musste auf einen anderen Stellplatz ausweichen | 0 von 15 | 1 von 15 |
| Kürzeste / längste Zeit bis in den Nachbar-Stellplatz | 73 s / 196 s | 58 s / 320 s |
| Kürzeste / längste Zeit bis ins Lager | 266 s / 555 s | 246 s / 686 s |
| Läufe mit einem fahrenden Roboter näher als 2 m am Menschen | 4 | 2 |
| davon durch das Umlagern hinzugekommen | 0 | 0 |

Die Beinahe-Begegnungen sind dieselben wie in Phase 7 und stammen alle aus den Bergungen, bei denen der Mensch
die Fahrspur kreuzt. Beim Umlagern kam, wie erwartet, keine dazu.

## Was beim Bauen auffiel und behoben wurde

- **H9.0 schlug beim ersten Versuch an.** Ich hatte in jede Aufgaben-Nachricht an Menschen ein neues Feld
  geschrieben ("Art der Aufgabe"). Damit waren die 29 Läufe mit Bergung nicht mehr bitgleich. Das Feld steht
  jetzt nur in Umlager-Aufgaben; die Bergung schickt wieder genau die Nachricht aus Phase 7. Die Zahlen der
  ersten Messung (mit dem Fehler) und der zweiten sind gleich; nur die Fingerabdrücke unterschieden sich.
- **Mein Prüfer aus H7.4 meldete einen Scheinfehler.** Werden zwei Kisten im selben Augenblick vergeben, ist
  das erste Angebot noch 20 ms unterwegs, und der Prüfer hielt den ersten Menschen für frei. Der Einsatzleiter
  hatte richtig entschieden. Der Prüfer zählt jetzt ein Angebot, das gerade unterwegs ist, als belegt. In
  Phase 7 konnte der Fall nicht auftreten (eine Aufgabe je Lauf); deren Ergebnisse ändern sich nicht.

## Einschränkungen

- **Es bleibt ein Eingriff.** Die Regel nennt die Ursache "Anlage". Software hat aus der Meldung eine geführte,
  gelöste Aufgabe gemacht; vermieden ist nichts. Im Abnahme-Aufbau braucht weiter jeder dritte Lauf mit Ausfall
  (33 von 100) einen Menschen.
- **Der tote Roboter bleibt liegen.** Der Stellplatz ist für den Rest des Laufs gesperrt. Ihn wegzuschaffen ist
  nicht nachgebildet.
- **Menschen tragen in der Messung jede Kiste**, eine auf einmal, ohne Hilfsmittel. Gewicht, Größe und ob
  jemand das allein darf, sind nicht bedacht.
- **Derselbe Stellplatz für alle Kisten.** Bis zu drei Kisten landen im selben Nachbar-Stellplatz. Dass dort
  Platz ist, wird angenommen; Stellplätze haben in der Simulation kein Fassungsvermögen.
- **Ideale Menschen**, wie in Phase 7: Antwort nach 3 bis 15 s, keine Irrtümer.
- **15 Kisten in 7 Läufen sind wenig.** Die Zeiten sind Einzelfälle, keine Verteilung, auf die man sich
  verlassen kann.
- **Die Vorhersage zu H9.2 war nicht kühn.** Sie folgte aus der Auszählung der alten Läufe.

## Was diese Phase nicht zeigt

- Weg B (zweite Andock-Stelle je Stellplatz), mit dem die vermeidbaren Eingriffe wirklich verschwänden.
- Echte Menschen und echte Kisten.
- Ob jemand dafür zahlt.

## Nachprüfen

```bash
uv run pytest tests/test_phase9_acceptance.py tests/test_umlagern.py
```

```bash
uv run python -m tally.experiments.phase9
```
