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

## Einschränkungen

- **Ein Rechner, ein Lauf.** Eine Karte, eine Ollama-Version, ein Treiberstand, eine Sitzung von 20
  Durchläufen an einem Tag.
- **Der Kaltstart ist eine einzige Messung**, und zwar die erste nach dem frischen Herunterladen des Modells.
  Wie lange ein späterer Kaltstart dauert, ist nicht gemessen. 87 s sind für jemanden am Leitstand lang; das
  Modell sollte dort geladen bleiben.
- **Die Antworten sind auf Grafikkarte und CPU nicht durchgehend dieselben** (28 von 30 zeichengleich). Seed 42
  macht die Antworten auf diesem Rechner wiederholbar, nicht über Rechner hinweg.
- **Die 600 Messungen sind 30 Ziele mal 20.** Da alle 20 Antworten je Ziel zeichengleich sind, misst die
  Wiederholung vor allem die Streuung der Laufzeit, nicht 600 verschiedene Fälle.
- **Gleiche Anweisung und gleiche Lage bei allen Anfragen.** Ollama kann den Anfang der Anweisung
  wiederverwenden. Die Zeit nach einer Änderung der Lage der Kisten ist nicht gemessen (in der Vorab-Festlegung
  offen gelassen).
- **0 MiB belegter Grafikspeicher vor dem Laden.** Die Karte war zu Beginn frei. Mit anderen Programmen auf der
  Karte kann das Modell teilweise in den Arbeitsspeicher rutschen; das Skript würde dann abbrechen.
- **Anfragen nacheinander.** Mehrere gleichzeitige Bediener sind nicht gemessen.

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
