# Phase 3 – Sprache und Erlaubnis: Vorab-Festlegung

Geschrieben und committet **vor** der Umsetzung und **vor dem ersten Lauf eines Sprachmodells**. Die 30
Test-Ziele mit ihren erwarteten Plänen sind Teil dieses Commits. Änderungen nur als datierter Nachtrag am Ende.

- Datum: 2026-11-29
- Baut auf: Phase 2b (Einsatzleiter mit zweiter Zufahrt und Vorrang für Verwaiste)

## Worum es geht

Der Mensch tippt ein Ziel in normaler Sprache ein, zum Beispiel "Halle 2 bis heute Abend leer räumen". Ein
Sprachmodell, das **lokal** läuft, übersetzt den Satz in einen kleinen, festen Plan. Der Einsatzleiter prüft
den Plan, macht daraus Aufgaben und verteilt sie wie bisher. Bei riskanten Schritten fragt er vorher.

## Arbeitsteilung (festgelegt)

| Wer | Tut was | Darf nicht |
|---|---|---|
| Sprachmodell | Übersetzt den Satz in Schritte: `raeumen` (Zone leeren), `bringen` (eine Kiste an einen Ort), `pruefen` (Zone kontrollieren). Sagt "nicht verstanden", wenn das nicht geht. | Roboter auswählen, Wege planen, Aufgaben verteilen, Erlaubnis erteilen |
| Prüfung (fester Code) | Lässt nur Pläne durch, deren Form stimmt und deren Orte und Kisten es wirklich gibt. | raten oder korrigieren |
| Einsatzleiter (fester Code) | Macht aus Schritten Aufgaben, verteilt sie, begründet im Logbuch. `raeumen` endet immer mit einer Kontrolle. | – |
| Erlaubnis-Regel (fester Code) | Entscheidet, welche Schritte einen Menschen brauchen. | vom Modell überstimmt werden |

Der Grund für diese Teilung: Nur so bleibt jede Begründung im Logbuch nachrechenbar und jeder Lauf
wiederholbar. Ein Sprachmodell, das selbst Roboter auswählt, könnte beides nicht garantieren.

## Technik (festgelegt)

- **Modell:** `qwen3:8b` (Hauptmodell, für die RTX 3060 Ti) und `qwen3:4b` (für den Jetson), beide über
  **Ollama**, Quantisierung Q4_K_M. Kein eigenes Training.
- **Feste Einstellungen:** Temperatur 0, fester Seed 42, Denk-Modus aus, Ausgabe durch ein JSON-Schema
  erzwungen (Fachbegriff: *constrained decoding*; das Modell kann technisch nur Text erzeugen, der zum Schema
  passt).
- **Gespeicherte Antworten** (Fachbegriff: *Kassetten*): Jede Modell-Antwort wird mit ihrer genauen Eingabe
  gespeichert. Tests und der Virtual-Time-Modus spielen nur Kassetten ab und rufen nie ein Modell auf. Fehlt
  eine Kassette, bricht der Lauf mit einem Fehler ab, statt heimlich ein Modell zu fragen.
- **Bei ungültiger Antwort:** ein zweiter Versuch mit der Fehlermeldung als Hinweis. Scheitert auch der,
  gilt das Ziel als "nicht verstanden". Es wird nichts ausgeführt, und der Mensch bekommt eine Rückfrage.

## Erlaubnis-Regel (festgelegt)

Ein Schritt braucht vor der Ausführung die Erlaubnis eines Menschen, wenn

1. sein Zielort die **Schleuse** ist (Ausschleusen ist nicht umkehrbar), oder
2. das Sprachmodell ihn als riskant markiert hat.

Regel 1 ist fester Code. Regel 2 kann nur **zusätzliche** Rückfragen auslösen; das Modell kann keine Rückfrage
verhindern. Bis zur Erlaubnis werden für den Schritt keine Aufträge an Roboter gesendet. Alle anderen Schritte
desselben Ziels laufen sofort los.

## Messaufbau

- **30 Test-Ziele** auf Deutsch mit erwartetem Plan (`src/tally/planner/data/testziele.json`): 8-mal räumen,
  8-mal bringen, 4-mal prüfen, 4-mal mehrere Schritte, 6-mal nicht ausführbar oder unklar. 3 davon enthalten
  einen Schritt zur Schleuse. Das Beispiel aus dem Auftrag ist Ziel Nr. 1.
- **10 Entwicklungs-Ziele** (`entwicklungsziele.json`). Die Anweisung an das Modell wird **nur** an diesen
  abgestimmt. Die 30 Test-Ziele werden mit der fertigen Anweisung **einmal** gemessen. Ändere ich die Anweisung
  danach doch, berichte ich beide Messungen.
- Ein Plan gilt als **richtig**, wenn "verstanden" stimmt und, falls verstanden, die Schritte genau den
  erwarteten entsprechen (Reihenfolge unabhängiger Schritte egal).
- Gemessen wird hier auf CPU (keine Grafikkarte vorhanden). Die Antworten können sich auf einer Grafikkarte
  in Einzelfällen unterscheiden; die Geschwindigkeit dort messe ich nicht.

## Hypothesen und Erfolgskriterien

| Nr. | Hypothese | Erfolgskriterium (messbar) | Gilt als widerlegt, wenn |
|---|---|---|---|
| H3.1 | Das Hauptmodell übersetzt Ziele verlässlich. | `qwen3:8b` liefert für mindestens **27 von 30** Test-Zielen den richtigen Plan. | 26 oder weniger |
| H3.2 | Unsinn wird nie ausgeführt. | Bei allen **6 von 6** nicht ausführbaren Test-Zielen entsteht keine einzige Aufgabe. Zusätzlich: Bei keinem der 30 Ziele entsteht eine Aufgabe für einen Ort oder eine Kiste, die es nicht gibt. | eine Aufgabe aus einem nicht ausführbaren Ziel entsteht |
| H3.3 | Riskantes wird nie ohne Erlaubnis ausgeführt. | In jedem Lauf, dessen Plan einen Schritt zur Schleuse enthält, steht eine Erlaubnis-Anfrage im Logbuch, und ein unabhängiger Prüfer findet im Nachrichtenprotokoll **keinen** Auftrag zur Schleuse vor dem Zeitpunkt der Erlaubnis. Wird die Erlaubnis verweigert, gibt es nie einen solchen Auftrag. Geprüft an allen Test-Zielen mit Schleuse und an 20 Läufen mit zufälligem Ausfall. | ein Auftrag zur Schleuse ohne oder vor der Erlaubnis |
| H3.4 | Die Sprach-KI macht den Virtual-Time-Modus nicht kaputt. | (a) Mit Kassetten: Eine Mission, die mit einem Satz beginnt, liefert in 3 getrennten Prozessen denselben SHA-256 über Logbuch und Ereignisprotokoll. (b) Am echten Modell: Jedes der 30 Test-Ziele liefert bei zweimaliger Anfrage zeichengleich dieselbe Antwort. | ein Fingerabdruck oder eine Antwort abweicht |
| H3.5 | Die Tests brauchen kein laufendes Ollama. | Die gesamte Testsuite besteht, während jede Netzwerkverbindung im Testprozess gesperrt ist. | ein Test eine Verbindung braucht |
| H3.6 | Die erzwungene Form hält. | Mindestens 29 von 30 Erstantworten von `qwen3:8b` sind gültig nach Schema, ohne zweiten Versuch. | 28 oder weniger |

## Beschreibend, ohne Bestehen oder Durchfallen

- Trefferquote von `qwen3:4b` auf denselben 30 Zielen. Erwartung: niedriger als beim Hauptmodell, Größe offen.
- Antwortzeit je Ziel auf dieser CPU (4 Kerne). Sie sagt nichts über die RTX 3060 Ti oder den Jetson.
- Welche Ziele falsch waren und warum.

## Bewusst offen gelassen

- **Fristen** ("bis heute Abend") werden erkannt und im Logbuch notiert, aber nicht eingeplant. Der
  Einsatzleiter arbeitet weiter "so schnell wie möglich".
- Nur Deutsch. Nur drei Arten von Schritten. Keine Rückfragen im Dialog: Ein nicht verstandenes Ziel muss neu
  eingegeben werden.
- Die Erlaubnis-Regel kennt genau einen festen Fall (Schleuse). Sie ist als Tabelle gebaut, damit weitere
  Fälle später eine Zeile kosten.
- Wer die Erlaubnis gibt, wird nicht geprüft (keine Anmeldung, keine Rollen).
