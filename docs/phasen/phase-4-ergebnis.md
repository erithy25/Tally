# Phase 4 – Bildschirm: Ergebnis

- Datum: 2026-11-29
- Vorab-Festlegung: [phase-4-vorab.md](phase-4-vorab.md) (Commit `5e11581`, vor der Umsetzung)
- Gemessen in einer Linux-Cloud-Umgebung (4 CPU-Kerne, keine Grafikkarte), Python 3.12, Browser: Chromium
  ohne Fenster über Playwright

## Kurzfassung

Vier von fünf Hypothesen sind bestätigt, **eine ist zur Hälfte wörtlich verfehlt**. Der Bildschirm zeigt Karte,
Aufgabenliste mit Sprach-Eingabe, Logbuch und Erlaubnis-Anfragen. Er ruft keine fremde Adresse auf. Eine
Live-Sitzung lässt sich aufzeichnen und exakt nachspielen.

Verfehlt ist der zweite Satz von H4.2: In den gebauten Dateien stehen mehr Internet-Adressen als vorab erlaubt
(Namensraum-Kennungen und ein Verweis im Fehlertext von React). Keine davon wird je aufgerufen.

## Starten

```bash
uv run tally serve
```

Danach im Browser `http://127.0.0.1:8765` öffnen. Ohne laufendes Ollama geht die Sprach-Eingabe nicht; zum
Ausprobieren ohne Modell:

```bash
uv run tally serve --wiedergabe
```

Dann funktionieren genau die aufgezeichneten Sätze (die 30 Test-Ziele und 10 Entwicklungs-Ziele), solange noch
keine Kiste bewegt wurde.

## Ergebnis je Hypothese

| Nr. | Kriterium | Gemessen | Urteil |
|---|---|---|---|
| H4.1 | Browser-Test: 5 Roboter und 2 Menschen auf der Karte; der Satz ergibt 9 Aufgaben; ausgelöster Ausfall erscheint im Logbuch mit "weil"; Erlaubnis-Anfrage erscheint und verschwindet nach "Erlauben" | Alle Schritte bestanden. Logbuch: "Atlas 2 gilt als ausgefallen, weil die Verbindung zu ihm abgebrochen ist." | bestätigt |
| H4.2 a | Keine Anfrage an eine andere Adresse als den eigenen Server | 0 fremde Anfragen in beiden Browser-Sitzungen | bestätigt |
| H4.2 b | In den gebauten Dateien keine Internet-Adresse außer den Namensraum-Kennungen von SVG und XHTML | Gefunden: 4 Namensraum-Kennungen (SVG, XLink, XML, MathML) und der Text `https://react.dev/errors/` | **wörtlich verfehlt** |
| H4.3 | Aufgezeichnete Sitzung liefert beim Nachspielen denselben SHA-256, in 3 getrennten Prozessen | Identisch, 3 von 3. Zusätzlich eine echte Live-Sitzung mit Threads, Tempo 100 und langsamem Modell: identisch. Eine verfälschte Aufzeichnung wird erkannt. | bestätigt |
| H4.4 | Zustandsabfrage im Mittel unter 20 ms (alle Roboter, Menschen, Aufgaben, 200 Logbuch-Einträge) | 2,2 ms im Mittel, höchstens 3,6 ms, bei 220 Einträgen und 47 Aufgaben | bestätigt |
| H4.5 | Fehleingaben: Fehlerantwort mit Erklärung, Server läuft weiter, Zustand unverändert | 15 verschiedene Fehleingaben geprüft, alle mit Erklärung abgewiesen, Fingerabdruck danach unverändert | bestätigt |

## Warum H4.2 b verfehlt ist

Vorab erlaubt waren nur die Kennungen von SVG und XHTML. Tatsächlich stehen in der gebauten JavaScript-Datei:

| Adresse | Was sie ist |
|---|---|
| `http://www.w3.org/2000/svg`, `…/1999/xlink`, `…/XML/1998/namespace`, `…/1998/Math/MathML` | Namensraum-Kennungen. Das sind Namen, keine Abrufe. React bringt sie mit. |
| `https://react.dev/errors/` | Text in Reacts Fehlermeldungen ("siehe …"). Wird nie abgerufen. |

Mein Kriterium war zu eng geschrieben: Ich hatte nicht bedacht, was React selbst mitbringt. Die Absicht (der
Bildschirm kann nichts aus dem Internet laden) ist durch H4.2 a belegt. Der Wortlaut ist trotzdem verfehlt, und
ich deute ihn nicht um. Ein Test hält die genaue Liste fest; jede weitere Adresse lässt ihn scheitern.

## Was beim Bauen auffiel und behoben wurde

- **Zwei Ziele für dieselbe Kiste.** Beim Entwurf des Browser-Tests zeigte sich: "K6 ausschleusen" und danach
  "Halle 2 räumen" hätten zwei Aufgaben für K6 erzeugt. Jetzt gilt: Eine Kiste wird nie von zwei offenen
  Aufgaben bewegt. Ein `bringen` für eine bereits verplante Kiste wird mit Rückfrage abgelehnt; `raeumen` lässt
  sie aus und sagt das im Logbuch.
- **Das Modell denkt, die Welt läuft weiter.** Auf dieser CPU braucht das Sprachmodell rund 17 s. In dieser
  Zeit fahren Roboter. Der Plan wird deshalb beim Eintreffen noch einmal gegen die aktuelle Lage geprüft.

## Einschränkungen

- **Der Browser-Test läuft nicht in der automatischen Prüfung auf GitHub**, weil dort kein Browser installiert
  ist. Er wird dort übersprungen, nicht bestanden. Hier lief er durch.
- **Keine Anmeldung.** Wer den Bildschirm öffnen kann, darf Erlaubnis geben und Ausfälle auslösen. Der Server
  horcht deshalb nur auf dem eigenen Rechner.
- **Der Ausfall-Knopf ist ein Vorführwerkzeug.** Er greift in die Simulation ein, nicht in den Einsatzleiter.
- **Nur ein Bildschirm-Entwurf**, für breite Bildschirme. Die Karte ist bei dichtem Verkehr an einer Stelle
  unübersichtlich (Marker überlappen).
- **Gespeicherte Antworten passen nur zur Ausgangslage.** Die Anfrage an das Modell enthält, wo jede Kiste
  liegt. Sobald eine Kiste bewegt ist, ist es eine andere Anfrage, und `--wiedergabe` kennt sie nicht.
- Die Dateinamen der gebauten Dateien ändern sich bei jedem Bau. Wer am Bildschirm arbeitet, braucht Node und
  pnpm (`cd ui && pnpm install && pnpm build`); zum Benutzen braucht man beides nicht.

## Nachprüfen

```bash
uv run pytest tests/test_leitstand.py tests/test_bildschirm.py
```

Eine Sitzung aufzeichnen und nachspielen: Im laufenden Leitstand `http://127.0.0.1:8765/api/sitzung` als Datei
speichern, dann

```bash
uv run tally replay sitzung.json
```
