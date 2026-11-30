# Phase 6 – Sprachmodell auf der Grafikkarte: Vorab-Festlegung

Geschrieben und committet **vor** der ersten Messung auf einer Grafikkarte und vor dem Mess-Skript. Änderungen
nur als datierter Nachtrag am Ende.

- Datum: 2026-11-30
- Baut auf: Phase 3 (Sprache). Dort wurde nur auf CPU gemessen: Median 18,2 s je Ziel, längstens 49,7 s.

## Worum es geht

Wie lange wartet ein Mensch am Leitstand, bis sein Satz übersetzt ist, wenn das Sprachmodell auf dem
vorgesehenen Rechner läuft? Gemessen wird die **Zeit je Ziel** für `qwen3:8b` über Ollama auf einem Windows-PC
mit RTX 3060 Ti (8 GB Grafikspeicher).

## Messaufbau (festgelegt)

- **Rechner:** Windows-PC mit RTX 3060 Ti. Ollama-Version, Modell-Kennung, Treiber und Grafikspeicher werden
  mit den Rohdaten gespeichert.
- **Modell und Einstellungen wie in Phase 3, unverändert:** `qwen3:8b` (Q4_K_M), Temperatur 0, **Seed 42**,
  Denk-Modus aus, Ausgabe durch das JSON-Schema erzwungen, `num_ctx` 4096, `num_predict` 512. Dieselbe
  Anweisung (Version 1), dieselbe Lage der Welt (Standardszene aus Startwert 0, acht Kisten in Halle 2).
- **Ziele:** die 30 Test-Ziele aus Phase 3 (`src/tally/planner/data/testziele.json`), in ihrer Reihenfolge.
- **20 Durchläufe.** Ein Durchlauf fragt jedes der 30 Ziele einmal. Das ergibt **600 Messungen**.
- **Zeit je Ziel:** Wanduhr um `Planer.plane`, also vom Absenden des Satzes bis zum geprüften Plan,
  einschließlich eines zweiten Versuchs, falls die erste Antwort nicht angenommen wird. Dieselbe Messgröße wie
  `sekunden` in Phase 3.
- **Ohne gespeicherte Antworten:** Jede Anfrage geht an das Modell. Die Kassetten beantworten keine Anfrage
  und werden nicht überschrieben; sie dienen nur dem Vergleich mit den CPU-Antworten.
- **Kaltstart getrennt:** Vor Durchlauf 1 wird das Modell entladen und mit einer Anfrage (Ziel Nr. 1) neu
  geladen. Diese eine Anfrage wird als Kaltstart berichtet und zählt nicht zu den 600.
- **95. Perzentil:** nach Rangverfahren, also der 570. der 600 aufsteigend sortierten Werte.

## Gültigkeitsbedingung

Die Messung zählt nur als Messung "mit GPU", wenn Ollama das Modell **vollständig im Grafikspeicher** hält
(`size_vram` gleich `size` in `/api/ps`, geprüft nach dem Laden und nach dem letzten Durchlauf). Liegt ein Teil
im Arbeitsspeicher, bricht das Skript ab; ein trotzdem erzwungener Lauf wird als ungültig berichtet und
entscheidet keine Hypothese.

## Hypothesen und Erfolgskriterien

| Nr. | Hypothese | Erfolgskriterium (messbar) | Gilt als widerlegt, wenn |
|---|---|---|---|
| H6.1 | Auf der RTX 3060 Ti ist die Übersetzung schnell genug für den Leitstand. | Der **Median** der 600 Messungen liegt **unter 5,0 s**. | Median 5,0 s oder mehr |
| H6.2 | Das gilt nicht nur im Mittel. | Das **95. Perzentil** der 600 Messungen liegt **unter 5,0 s**. | 95. Perzentil 5,0 s oder mehr |

Meine Erwartung, ohne Bestehen oder Durchfallen: Median zwischen 1 und 3 s. Begründung: Die gespeicherten
Antworten sind kurz (40 bis 318 Zeichen, also grob 15 bis 110 Token), und ein 8B-Modell in Q4 schafft auf
dieser Karte üblicherweise 40 bis 60 Token je Sekunde. Die Schwelle von 5 s ist damit bewusst großzügig; H6.2
ist das schärfere der beiden Kriterien.

## Beschreibend, ohne Bestehen oder Durchfallen

- Kaltstart (Modell laden plus erste Antwort).
- Längste Einzelmessung, Median je Durchlauf, erzeugte Token je Sekunde.
- Richtige Pläne je Durchlauf (auf CPU: 30 von 30).
- Bei wie vielen der 30 Ziele alle 20 Antworten zeichengleich sind. Das ist eine breitere Fassung der in
  Phase 3 widerlegten H3.4 b (dort: 29 von 30 bei zwei Anfragen).
- Bei wie vielen Zielen die Antwort in Durchlauf 1 zeichengleich mit der gespeicherten CPU-Antwort ist.
- Faktor gegenüber der CPU-Messung aus Phase 3.

## Bewusst offen gelassen

- Nur `qwen3:8b`. Das kleine Modell `qwen3:4b` und der Jetson werden hier nicht gemessen.
- Ein Rechner, eine Ollama-Version, ein Treiberstand.
- Anfragen laufen nacheinander. Mehrere gleichzeitige Bediener werden nicht gemessen.
- Die Anweisung ist bei allen Anfragen gleich, Ollama kann ihren Anfang zwischen Anfragen wiederverwenden. Das
  entspricht dem Betrieb am Leitstand, solange sich die Lage der Kisten nicht ändert. Die Zeit nach einer
  Änderung der Lage wird nicht getrennt gemessen.

## Nachtrag vom 2026-11-30, vor der ersten Messung

Zwei weitere Gültigkeitsbedingungen, ergänzt auf Wunsch des Auftraggebers. An H6.1 und H6.2 ändert sich nichts.

- **Nur das lokale Modell.** Das Skript fragt Ollama vor der ersten Anfrage nach dem Modell (`/api/show`) und
  bricht ab, wenn es ein Cloud-Modell ist (Angabe `remote_host` oder `remote_model`, oder ein Name mit der
  Endung `cloud`).
- **Denk-Modus wie in Phase 3.** Phase 3 schaltete das Denken in jeder Anfrage mit `think: false` ab; eine
  eigene Einstellung am Modell gab es nicht. Geprüft wird das doppelt: (a) Die Anfragen von Durchlauf 1 müssen
  zeichengleich mit den in Phase 3 gespeicherten Anfragen sein (30 von 30 finden ihren Eintrag in der Kassette;
  der Schlüssel umfasst `think`, Seed, Optionen, Schema und Anweisung). (b) Ollama darf zu keiner Antwort
  Denktext liefern (Feld `thinking`). Kommt beim Kaltstart Denktext, bricht das Skript ab; kommt er später, gilt
  der Lauf als ungültig und entscheidet keine Hypothese.
