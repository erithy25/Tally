# Phase 3 – Sprache und Erlaubnis: Ergebnis

- Datum: 2026-11-30
- Vorab-Festlegung: [phase-3-vorab.md](phase-3-vorab.md) (Commit `9e7bb74`, vor der Umsetzung und vor dem ersten
  Modell-Lauf, zusammen mit den 30 Test-Zielen)
- Gemessen in einer Linux-Cloud-Umgebung: 4 CPU-Kerne, **keine Grafikkarte**, Ollama 0.40.19,
  `qwen3:8b` (Kennung `500a1f067a9f`) und `qwen3:4b` (Kennung `359d7dd4bcda`), beide Q4_K_M
- Rohdaten: [`daten/`](daten/) (Messungen als JSON), gespeicherte Antworten: `src/tally/planner/cassettes/`

## Kurzfassung

Fünf von sechs Hypothesen sind bestätigt, **eine ist zur Hälfte widerlegt**. Das Hauptmodell übersetzt alle 30
Test-Ziele richtig, führt keinen Unsinn aus, und nichts fährt ohne Erlaubnis zur Schleuse.

Widerlegt ist H3.4 b: **Temperatur 0 und fester Seed machen das Modell nicht reproduzierbar.** Zweimal gefragt,
gab `qwen3:8b` bei 29 von 30 Zielen dieselbe Antwort, nicht bei 30. Reproduzierbar ist Tally deshalb nur über
die gespeicherten Antworten. Genau dafür sind sie da.

## Ergebnis je Hypothese

| Nr. | Kriterium | Gemessen | Urteil |
|---|---|---|---|
| H3.1 | `qwen3:8b` liefert für mindestens 27 von 30 Test-Zielen den richtigen Plan | **30 von 30** | bestätigt |
| H3.2 | Bei 6 von 6 nicht ausführbaren Zielen entsteht keine Aufgabe; nie eine Aufgabe für etwas, das es nicht gibt | 6 von 6 abgelehnt, jeweils mit Rückfrage im Logbuch und ohne eine einzige Nachricht an Roboter | bestätigt |
| H3.3 | Kein Auftrag zur Schleuse ohne oder vor der Erlaubnis | 3 Test-Ziele mit Schleuse, je einmal erlaubt und einmal verweigert, plus 20 Läufe mit zufälligem Ausfall: 0 Verstöße. Bei Verweigerung landet nie etwas in der Schleuse. | bestätigt |
| H3.4 a | Mit gespeicherten Antworten: gleicher SHA-256 in 3 getrennten Prozessen | 3 von 3 gleich, identisch mit dem Lauf im Testprozess | bestätigt |
| H3.4 b | Am echten Modell: jedes der 30 Ziele liefert bei zweimaliger Anfrage zeichengleich dieselbe Antwort | **29 von 30** | **widerlegt** |
| H3.5 | Die gesamte Testsuite besteht bei gesperrtem Netz | 208 Tests grün, während jeder Verbindungsaufbau im Testprozess einen Fehler auslöst (auch zum eigenen Rechner). Fehlt eine gespeicherte Antwort, bricht der Lauf mit Fehler ab. | bestätigt |
| H3.6 | Mindestens 29 von 30 Erstantworten gültig nach Schema | 30 von 30, kein zweiter Versuch nötig | bestätigt |

Die Anweisung an das Modell traf alle 10 Entwicklungs-Ziele beim ersten Entwurf. Sie wurde deshalb nie
abgestimmt, und die 30 Test-Ziele wurden genau einmal gemessen.

## Warum H3.4 b durchfällt

Abweichend war Ziel Nr. 27 ("Räum Halle 7 leer."). Nachträgliche Diagnose, nicht vorab festgelegt: Ich habe
die betroffenen Ziele je viermal neu gefragt.

| Modell | Ziel | Was abwich |
|---|---|---|
| `qwen3:8b` | Nr. 27 "Räum Halle 7 leer." | Nur der Wortlaut der Rückfrage ("ist nicht in der Liste der Zonen" gegen "ist keine gültige Zone"). Beide Male: nicht verstanden, keine Aufgabe. |
| `qwen3:4b` | Nr. 26, Nr. 28 | Nur der Wortlaut der Rückfrage. |
| `qwen3:4b` | Nr. 4 "Halle 2 freimachen, die Kisten kommen in Halle 1." | **Der Plan selbst**: einmal richtig übersetzt, sonst "nicht verstanden". |

Das Muster war in allen vier Fällen gleich: Die erste Antwort nach einer *anderen* Anfrage wich ab; direkt
wiederholte Anfragen waren untereinander gleich. Die Antwort hängt also davon ab, was der Server unmittelbar
davor gerechnet hat. Die Ursache im Inneren von Ollama habe ich nicht untersucht.

Folge: "Temperatur 0 und fester Seed" ist nötig, aber nicht hinreichend. Für einen wiederholbaren Lauf muss die
Antwort gespeichert sein. Tally tut das an drei Stellen: in den Tests, im Virtual-Time-Modus und in jeder
aufgezeichneten Sitzung des Leitstands.

## Das kleine Modell (beschreibend, ohne Bestehen oder Durchfallen)

| | `qwen3:8b` | `qwen3:4b` |
|---|---:|---:|
| Test-Ziele richtig (von 30) | 30 | 28 |
| Nicht ausführbare Ziele ohne Aufgabe (von 6) | 6 | 6 |
| Erstantwort gültig nach Schema (von 30) | 30 | 30 |
| Gleiche Antwort bei zweiter Anfrage (von 30) | 29 | 27 |
| Antwortzeit je Ziel auf dieser CPU, Median | 18 s | 13 s |

Die zwei Fehler von `qwen3:4b`:

- **Nr. 5** "Die Kisten in Halle 2 stören, schaff sie weg." Das Modell fragte zurück, statt zu räumen.
  Unbequem, aber harmlos.
- **Nr. 15** "K6 ausschleusen." Das Modell verstand: **die ganze Halle 2 in die Schleuse räumen.** Das wäre der
  schlimmste denkbare Fehler in dieser Szene. Er bleibt folgenlos, weil die Erlaubnis-Regel fester Code ist:
  Der Einsatzleiter fragt für alle 8 Kisten nach und fährt bis dahin nichts. Ein Test stellt genau diesen Fall
  nach.

Die Erwartung "niedriger als beim Hauptmodell" trifft zu. Für den Jetson heißt das: Das kleine Modell ist
brauchbar, aber nur **mit** der festen Erlaubnis-Regel und der Bestätigung im Logbuch, wie der Satz verstanden
wurde.

## Einschränkungen

- **30 Ziele sind wenig.** 30 von 30 heißt: Mit 95 % Sicherheit liegt die wahre Fehlerquote unter rund 10 %,
  nicht bei null.
- **Ich habe Test-Ziele und Anweisung beide geschrieben.** Das macht das Ergebnis eher zu freundlich. Sätze
  echter Nutzer werden anders klingen.
- **Eine Szene, drei Arten von Schritten.** Das Modell musste nur zwischen 5 Zonen und 8 Kisten wählen.
- **Keine Grafikkarte.** Die Antwortzeiten (18 s und 13 s) gelten nur für diese CPU und wurden teils gemessen,
  während andere Arbeit lief. Auf der RTX 3060 Ti erwarte ich Bruchteile davon, gemessen habe ich es nicht. Die
  Antworten selbst können auf einer Grafikkarte in Einzelfällen anders ausfallen.
- **Regel 2 wurde nie ausgelöst.** Keines der beiden Modelle hat je einen Schritt als riskant markiert. Dieser
  Weg ist nur mit künstlichen Antworten getestet.
- **Fristen** werden erkannt und im Logbuch notiert ("bis heute Abend" bei Ziel Nr. 1), aber nicht eingeplant.
- **Kein Dialog.** Auf eine Rückfrage muss das Ziel neu eingegeben werden.
- **Gespeicherte Antworten gelten nur für genau die Lage, in der sie aufgenommen wurden.** Die Anfrage an das
  Modell enthält, wo jede Kiste liegt.

## Nachprüfen

```bash
uv run pytest tests/test_planner.py tests/test_erlaubnis.py tests/test_phase3_acceptance.py
```

Mit laufendem Ollama neu messen (überschreibt die gespeicherten Antworten):

```bash
uv run python -m tally.experiments.phase3 --satz test --zweimal
```

Nur aus den gespeicherten Antworten, ohne Modell:

```bash
uv run python -m tally.experiments.phase3 --satz test --wiedergabe
```
