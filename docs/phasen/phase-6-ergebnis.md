# Phase 6 – Sprachmodell auf der Grafikkarte: Ergebnis

- Datum: 2026-11-30
- Vorab-Festlegung: [phase-6-vorab.md](phase-6-vorab.md) (Commit `88204b4`, Nachtrag in `a38c72b`; beides vor
  der ersten Messung auf einer Grafikkarte)
- Messung: `uv run python -m tally.experiments.phase6`, 20 Durchläufe über die 30 Test-Ziele, Rohdaten in
  [`daten/phase6-gpu-qwen3-8b.json`](daten/phase6-gpu-qwen3-8b.json)
- Gemessen auf einem Windows-11-PC mit NVIDIA GeForce RTX 3060 Ti (8192 MiB, Treiber 610.88), Ollama 0.40.19,
  Python 3.12.10

## Kurzfassung

**Beide Hypothesen sind bestätigt.** Der Median der 600 Messungen liegt bei **1,06 s**, das 95. Perzentil bei
**1,81 s**; die Schwelle war 5,0 s. Keine einzige Messung liegt über der Schwelle (längste: 3,95 s). Die Messung
ist gültig: Das Modell lag vor und nach den Durchläufen vollständig im Grafikspeicher, es ist ein lokales
Modell, und keine Antwort enthielt Denktext.

**Wiederholbar sind die Antworten nur auf derselben Hardware.** Auf diesem Rechner waren alle 20 Antworten je
Ziel zeichengleich, aber 2 von 30 weichen von den CPU-Antworten aus Phase 3 ab (Nr. 11 und Nr. 27). Beide sind
nach der unveränderten Regel aus Phase 3 richtig.

## Gültigkeit

| Bedingung | Gemessen | Urteil |
|---|---|---|
| Modell vollständig im Grafikspeicher | `size_vram` = `size` = 5 586 592 726 Byte nach dem Laden; Anteil 100 % nach dem Laden und nach Durchlauf 20 | erfüllt |
| Nur das lokale Modell | `/api/show`: kein `remote_host`, kein `remote_model`, Name ohne `cloud`; Format GGUF, 8,2 Mrd. Parameter, Q4_K_M, Digest `500a1f067a9f` | erfüllt |
| Denk-Modus wie in Phase 3 (a) | 30 von 30 Anfragen aus Durchlauf 1 finden ihren Eintrag in der Kassette aus Phase 3 (`think: false`, Seed 42, Temperatur 0, `num_ctx` 4096, `num_predict` 512) | erfüllt |
| Denk-Modus wie in Phase 3 (b) | 0 von 600 Antworten mit Denktext; Kaltstart ebenfalls ohne | erfüllt |
| Vollständig wie festgelegt | 20 Durchläufe, 600 Messungen, kein Abbruch | erfüllt |

Belegter Grafikspeicher laut `nvidia-smi`: 0 MiB vor dem Laden, 5495 MiB nach dem Laden, 5497 MiB am Ende.

## Hypothesen

| Nr. | Erfolgskriterium | Gemessen | Urteil |
|---|---|---|---|
| H6.1 | Median der 600 Messungen unter 5,0 s | **1,060 s** | bestätigt |
| H6.2 | 95. Perzentil (570. von 600 sortierten Werten) unter 5,0 s | **1,806 s** | bestätigt |

Meine Erwartung war ein Median zwischen 1 und 3 s; er liegt am unteren Rand. Das Tempo hatte ich mit 40 bis
60 Token je Sekunde zu niedrig geschätzt: gemessen sind im Median 72,0.

## Weitere Zahlen (beschreibend)

| | Grafikkarte (diese Phase) | CPU (Phase 3) |
|---|---:|---:|
| Zeit je Ziel, Median | 1,06 s | 18,2 s |
| Zeit je Ziel, längstens | 3,95 s | 49,7 s |
| Zeit je Ziel, Mittel | 1,09 s | |
| Zeit je Ziel, kürzeste | 0,50 s | |
| Messungen unter 5,0 s | 600 von 600 | |
| Faktor gegenüber CPU (Median) | 17,2 | |
| Erzeugte Token je Sekunde, Median | 72,0 | |
| Ausgabe-Token je Antwort, Median / höchstens | 72,5 / 128 | |
| Zweiter Versuch nötig | 0 von 600 | |
| Richtige Pläne je Durchlauf | 30 von 30 in allen 20 Durchläufen | 30 von 30 |

- **Kaltstart:** 87,0 s für die erste Anfrage nach dem Entladen, davon meldet Ollama 51,6 s als Ladezeit. Die
  übrigen rund 35 s sind in den Rohdaten nicht aufgeschlüsselt. Der Kaltstart zählt nicht zu den 600.
- **Median je Durchlauf:** zwischen 1,051 s und 1,069 s. Die Durchläufe unterscheiden sich praktisch nicht.
- **Längste Einzelmessung:** 3,945 s bei Ziel Nr. 2 in Durchlauf 1 (72 Token, 65,2 Token je Sekunde). In den
  Durchläufen 2 bis 20 liegt die längste Messung jeweils zwischen 1,82 s und 1,87 s.
- **Langsamste Ziele (Median über 20 Durchläufe):** Nr. 11 (1,83 s), Nr. 22 (1,81 s), Nr. 24 (1,78 s),
  Nr. 23 (1,69 s), Nr. 21 (1,68 s).
- **Wiederholbarkeit:** Bei **30 von 30** Zielen sind alle 20 Antworten zeichengleich. (Phase 3 auf CPU: 29 von
  30 bei zwei Anfragen, H3.4 b dort widerlegt.)
- **Vergleich mit den CPU-Antworten:** In Durchlauf 1 sind **28 von 30** Antworten zeichengleich mit der
  gespeicherten CPU-Antwort. Die zwei Abweichungen, beide als richtig gewertet:
  - Nr. 11 ("Schaff K1 und K2 nach Halle 1."): Die Grafikkarte trägt bei beiden Schritten `von: "Halle 2"` ein,
    die CPU-Antwort ließ `von` leer.
  - Nr. 27 ("Räum Halle 7 leer."): Andere Formulierung der Rückfrage ("Halle 7 ist keine gültige Zone." statt
    "Halle 7 ist nicht in der Liste der Zonen."), in beiden Fällen nicht verstanden und ohne Schritte.

## Reproduzierbarkeit gilt nur auf derselben Hardware

| Vergleich | Zeichengleiche Antworten |
|---|---|
| Grafikkarte gegen sich selbst, 20 Durchläufe in einer Sitzung | 30 von 30 Zielen |
| CPU gegen sich selbst, 2 Anfragen (Phase 3, H3.4 b) | 29 von 30 Zielen |
| Grafikkarte (Durchlauf 1) gegen CPU (gespeicherte Antwort aus Phase 3) | **28 von 30 Zielen** |

Gleiches Modell (Digest `500a1f067a9f`), gleiche Ollama-Version (0.40.19), zeichengleiche Anfragen, Seed 42,
Temperatur 0: trotzdem unterscheiden sich 2 von 30 Antworten zwischen Grafikkarte und CPU. Seed und Temperatur
legen die Antwort also höchstens für einen Rechner fest, nicht über Hardware hinweg.

Was daraus folgt:

- **Über Rechner hinweg reproduzierbar ist Tally weiterhin nur über gespeicherte Antworten.** Tests,
  Virtual-Time-Modus und aufgezeichnete Sitzungen spielen Kassetten ab und sind davon nicht betroffen.
- **Die Kassetten stammen von der CPU.** Wer auf der Grafikkarte am laufenden Modell arbeitet, bekommt bei 2
  von 30 Test-Zielen einen anderen Wortlaut als in der Kassette. Eine dort aufgezeichnete Sitzung ist ihre
  eigene Aufnahme.
- **Auch "auf derselben Hardware" ist nur schwach belegt:** eine Sitzung, ein Tag, Anfragen in immer derselben
  Reihenfolge. In Phase 3 hing die Antwort davon ab, was der Server unmittelbar davor gerechnet hatte; eine
  andere Reihenfolge wurde hier nicht gemessen.
- **Nicht getrennt ist, woran es liegt.** Zwischen den beiden Messungen unterscheiden sich Recheneinheit
  (Grafikkarte gegen CPU), Betriebssystem (Windows gegen Linux) und Rechner zugleich.

Nr. 27 ist dasselbe Ziel, das schon in Phase 3 auf der CPU zwischen genau diesen beiden Formulierungen
wechselte.

## Wie Nr. 11 und Nr. 27 gewertet wurden

**Nach der Regel aus Phase 3, unverändert. Es gibt keine neue Regel.** Sie steht in
[phase-3-vorab.md](phase-3-vorab.md): Ein Plan gilt als richtig, wenn "verstanden" stimmt und, falls
verstanden, die Schritte genau den erwarteten entsprechen (Reihenfolge unabhängiger Schritte egal). Das
Mess-Skript ruft dafür dieselbe Funktion auf wie Phase 3 (`gleicher_plan`); Prüfcode, Anweisung und die 30
Test-Ziele mit ihren erwarteten Plänen sind seit dem Stand von Phase 3 (`a0b6306`) nicht geändert. Beide
Antworten wurden zusätzlich nachträglich einzeln durch diese Prüfung geschickt, mit demselben Ergebnis.

| Nr. | Was verglichen wird | Grafikkarte | Erwartet | Urteil |
|---|---|---|---|---|
| 11 | Je Schritt `bringen`: Aktion, Kiste, Zielort | K1 nach Halle 1, K2 nach Halle 1 | K1 nach Halle 1, K2 nach Halle 1 | richtig |
| 27 | Nur "verstanden" | nicht verstanden, keine Schritte | nicht verstanden | richtig |

- **Nr. 11:** Das Feld `von` gehört bei `bringen` nicht zum Vergleich und wird von der Prüfung verworfen; es
  hat keine Wirkung auf die Aufgaben. Die Angabe "Halle 2" stimmt sachlich (K1 und K2 liegen dort). Sie
  verstößt aber gegen die Anweisung an das Modell, Felder leer zu lassen, die nicht zur Aktion gehören. Das
  bewertet die Regel aus Phase 3 nicht. "Richtig" heißt hier also: richtiger Plan, nicht: makellose Form.
- **Nr. 27:** Der Wortlaut der Rückfrage wird nicht verglichen, in Phase 3 ebenfalls nicht.

## Einschränkungen

- **Ein Rechner, ein Lauf.** Eine Karte, eine Ollama-Version, ein Treiberstand, eine Sitzung von 20
  Durchläufen an einem Tag.
- **Der Kaltstart ist eine einzige Messung**, und zwar die erste nach dem frischen Herunterladen des Modells.
  Wie lange ein späterer Kaltstart dauert, ist nicht gemessen. 87 s sind für jemanden am Leitstand lang; das
  Modell sollte dort geladen bleiben.
- **Die Antworten sind auf Grafikkarte und CPU nicht durchgehend dieselben** (28 von 30 zeichengleich). Seed 42
  macht die Antworten auf diesem Rechner wiederholbar, nicht über Rechner hinweg (siehe Abschnitt oben).
- **Die 600 Messungen sind 30 Ziele mal 20.** Da alle 20 Antworten je Ziel zeichengleich sind, misst die
  Wiederholung vor allem die Streuung der Laufzeit, nicht 600 verschiedene Fälle.
- **Gleiche Anweisung und gleiche Lage bei allen Anfragen.** Ollama kann den Anfang der Anweisung
  wiederverwenden. Die Zeit nach einer Änderung der Lage der Kisten ist nicht gemessen (in der Vorab-Festlegung
  offen gelassen).
- **0 MiB belegter Grafikspeicher vor dem Laden.** Die Karte war zu Beginn frei. Mit anderen Programmen auf der
  Karte kann das Modell teilweise in den Arbeitsspeicher rutschen; das Skript würde dann abbrechen.
- **Anfragen nacheinander.** Mehrere gleichzeitige Bediener sind nicht gemessen.

## Für nach dem MVP notiert

- **Modell beim Start vorladen.** Der Kaltstart dauerte 87 s, danach rund 1 s je Ziel. Der Leitstand sollte
  das Modell beim Start laden und geladen halten, statt den ersten Satz des Bedieners warten zu lassen. Zu
  beachten: Ollama entlädt ein Modell nach Voreinstellung wieder, wenn eine Weile keine Anfrage kommt; die
  Messung fragte ohne Pause und hat das nicht erfasst. Nicht umgesetzt, nur vorgemerkt.

## Was diese Phase nicht zeigt

- Tempo von `qwen3:4b` oder auf dem Jetson.
- Tempo bei längeren Sätzen oder größeren Lagen als der Standardszene.
- Ob 1 s Wartezeit Bedienern am Leitstand genügt.

## Nachprüfen

```bash
uv run python -m tally.experiments.phase6
```

Voraussetzung: Ollama läuft und `qwen3:8b` ist lokal vorhanden (`ollama pull qwen3:8b`). Das Skript prüft
Grafikspeicher, Herkunft des Modells und Denk-Modus selbst und bricht sonst ab.
