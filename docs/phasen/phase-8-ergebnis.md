# Phase 8 – Bildschirm für Fremde: Ergebnis

- Datum: 2026-11-30
- Vorab-Festlegung: [phase-8-vorab.md](phase-8-vorab.md) (Commit `90675a8`, vor der Umsetzung)
- Gemessen in einer Linux-Cloud-Umgebung (4 CPU-Kerne, keine Grafikkarte, kein Ollama, kein Windows), Browser:
  Chromium ohne Fenster über Playwright

## Kurzfassung

**Sieben von acht Hypothesen sind bestätigt. Die achte und wichtigste ist offen:** Ob ein Mensch ohne Vorwissen
Karte und Logbuch in unter 2 Minuten versteht (H8.8), kann nur eine echte Person zeigen. Den Test machst du;
der Ablauf steht unten.

Zwei der sieben sind nur so weit bestätigt, wie es sich hier prüfen ließ:

- **Vorladen (H8.4):** geprüft gegen ein nachgebautes Ollama. Tally fordert das Laden zur richtigen Zeit an und
  schickt bei jeder Frage "geladen halten" mit. **Die 87 s auf deiner RTX 3060 Ti sind hier nicht gemessen.**
- **Doppelklick (H8.6):** Die Datei ist da und formal richtig. **Unter Windows ausgeführt wurde sie nicht.**

## Was sich am Bildschirm geändert hat

| Vorher (Phase 4 und 7) | Jetzt |
|---|---|
| Menschen sind namenlose Dreiecke | Unter jedem Dreieck steht der Name |
| Roboter heißen "A1"; der volle Name kommt nach einer Sekunde als Hinweis des Browsers | Maus darüber: sofort ein Kästchen mit vollem Namen, Tätigkeit und Ladung. Geht auch bei Menschen |
| Legende: eine graue Zeile in 11,9 Pixel, mit "gesperrter Knoten" und "Einsatzleiter" | Eigener Kasten "Was die Zeichen bedeuten", 15,4 Pixel, zwölf Zeichen mit Alltagswörtern |
| Kein Einstieg | Drei Zeilen "So liest du diesen Bildschirm", wegklickbar |
| Logbuch zeigt alles, auch "Knoten O2 ist gesperrt" | Grundansicht "Das Wichtigste"; unter "Alles" steht weiter jeder Eintrag |
| "Zuteilung", "Neuvergabe", "zugeteilt", "blockiert" | "Aufgabe vergeben", "Neu vergeben", "in Arbeit", "braucht Hilfe" |
| Erster Satz wartet auf das Laden des Sprachmodells | Laden beginnt beim Start; Ladebalken mit Sekunden; Eingabefeld so lange gesperrt |
| Start über die Kommandozeile | Doppelklick auf `Tally starten.bat` |

Die Sätze im Logbuch und das gespeicherte Logbuch sind unverändert. Nur die Anzeige wählt aus und benennt um;
alle Fingerabdrücke gelten weiter.

## Ergebnis je Hypothese

| Nr. | Kriterium | Gemessen | Urteil |
|---|---|---|---|
| H8.1 | Name neben jedem der 2 Menschen; Kästchen mit vollem Namen und Tätigkeit binnen 0,5 s bei jedem der 5 Roboter, verschwindet beim Verlassen | "Mira" und "Jonas" sichtbar; 5 von 5 Kästchen binnen 0,5 s da und binnen 0,5 s wieder weg, zum Beispiel "Atlas 1 · frei bei P1" | bestätigt |
| H8.2 | Legende mindestens 15 px; je ein Eintrag für die zwölf Zeichen der Karte | 15,4 px (vorher 11,9 px); alle zwölf Einträge vorhanden | bestätigt |
| H8.3 | Nach Ziel, Ausfall und Aufgabe für einen Menschen keines der elf Fachwörter im sichtbaren Text; "Alles" zeigt jeden Eintrag | 0 Fachwörter, mit offener Aufgabe und am Ende; Grundansicht 17 Einträge, "Alles" 23 von 23 | bestätigt |
| H8.4 | Mit nachgebautem Ollama (4 s Ladezeit): Laden vor dem ersten Ziel; Balken und gesperrtes Feld; danach erstes Ziel binnen 3 s zerlegt; jede Anfrage mit `keep_alive: -1` und `think: false`; 30 Test-Ziele finden ihren Kassetten-Eintrag | Genau 1 Lade-Anfrage, vor der ersten Frage; Balken sichtbar, Feld gesperrt; erstes Ziel nach 0,1 s zerlegt; beide Angaben in jeder Anfrage; 30 von 30 | bestätigt (gegen den Nachbau) |
| H8.5 | Ollama nicht erreichbar oder Modell fehlt: ein Satz mit Abhilfe; Erholung ohne Neustart; mit `--wiedergabe` kein Balken | beide Sätze vorhanden; nach "Ollama ist da" lädt Tally von selbst; kein Balken mit gespeicherten Antworten | bestätigt |
| H8.6 | `Tally starten.bat` im Hauptordner, Windows-Zeilenenden, nur ASCII, ruft `tally serve --oeffnen`; `--oeffnen` öffnet die Adresse | alles erfüllt (automatischer Test) | bestätigt (ohne Windows) |
| H8.7 | Alle bisherigen Tests bleiben grün | siehe unten | bestätigt |
| H8.8 | **Ein Mensch ohne Vorwissen beantwortet nach höchstens 2 Minuten mindestens 4 von 5 Fragen richtig** | noch nicht getestet | **offen** |

Testsuite gesamt: siehe Abschnitt "Nachprüfen". Der Browser-Test läuft nur lokal, weil auf GitHub kein Browser
installiert ist.

## Der 2-Minuten-Test (H8.8): das machst du

Vorbereitung ohne die Testperson:

1. Tally starten (unter Windows: Doppelklick auf `Tally starten.bat`).
2. `Halle 2 bis heute Abend leer räumen` eingeben.
3. Warten, bis in der Liste "Roboter und Menschen" bei einem Roboter "trägt K…" steht, und bei ihm auf
   "Ausfall" klicken.
4. Die Aufgabe für den Menschen **nicht** beantworten. Auf "Pause" klicken.

Dann die Person vor den Bildschirm setzen, nichts erklären, 2 Minuten Zeit geben (sie darf klicken und die Maus
bewegen). Danach fragen:

1. Welcher Roboter ist ausgefallen, und wo auf der Karte steht er?
2. Wo ist Mira gerade (oder Jonas), und was tut sie?
3. Was bedeutet das rote Kreuz auf der Karte?
4. Wer soll jetzt was tun?
5. Warum hat Tally diese Aufgabe gerade dieser Person gegeben?

Bestanden bei mindestens 4 richtigen Antworten. Das Ergebnis trage ich als datierten Nachtrag hier ein, so wie
es ausfällt.

## Das Vorladen auf deinem Rechner nachprüfen (rund 8 Minuten, davon 6 warten)

Was ich hier nicht messen konnte, zeigt sich bei dir so:

1. Rechner neu starten oder `ollama stop qwen3:8b` ausführen, damit das Modell nicht schon geladen ist.
2. Tally starten. **Der Ladebalken erscheint sofort**, ohne dass du etwas eingibst. Die Sekunden mitlesen, bis
   er verschwindet. Erwartung: rund 50 bis 90 s (gemessen in Phase 6: 87 s beim allerersten Laden).
3. Jetzt erst einen Satz eingeben. Erwartung: Antwort nach rund 1 s statt nach 87 s.
4. Sechs Minuten nichts tun, dann noch einen Satz eingeben. Erwartung: wieder rund 1 s. Ohne "geladen halten"
   hätte Ollama das Modell nach 5 Minuten entladen.

```bash
ollama ps
```

In der Spalte `UNTIL` sollte `Forever` stehen.

Trifft Schritt 2, 3 oder 4 nicht zu, ist H8.4 für das echte Ollama widerlegt; dann bitte melden.

## Was beim Bauen auffiel

- **Der Ladebalken kann nur schätzen.** Ollama meldet beim Laden keinen Fortschritt. Der Balken teilt die
  vergangene Zeit durch die erwartete (Voreinstellung 90 s, einstellbar mit `--ladezeit`) und bleibt bei 95 %
  stehen, bis das Modell wirklich da ist. Er ist als "geschätzt" beschriftet. Lädt das Modell schneller, springt
  er einfach auf fertig.
- **"Geladen halten" durfte nicht in die gespeicherte Anfrage.** Die Kassetten aus Phase 3 hängen an der
  zeichengleichen Anfrage. `keep_alive` wird deshalb erst beim Senden ergänzt, wie schon `stream`. Ein Test
  hält fest, dass die Anfrage für "Halle 2 bis heute Abend leer räumen" weiter ihren Eintrag findet.
- **Der Griff um die Roboter wurde zuerst farbig gezeichnet** (ein großer Kreis in der Farbe des Roboters). Im
  ersten Bildschirmfoto gesehen und behoben.
- **Die Karte war zu hoch.** Mit Einführung und Legende passte die linke Spalte nicht mehr auf einen
  Bildschirm. Die Karte ist jetzt auf die halbe Bildschirmhöhe begrenzt, die Legende dreispaltig.

## Einschränkungen

- **H8.8 ist offen.** Alles andere in dieser Phase sind Hilfsgrößen. Ein Bildschirm ohne Fachwörter ist noch
  kein verständlicher Bildschirm.
- **Die Liste der Fachwörter stammt von mir.** Was ein Fremder nicht versteht, weiß ich nicht. In der
  Grundansicht stehen weiter Kürzel wie "T4", "H2-B" und "O2" (in "ausgefallen bei O2"). Die Legende erklärt
  "Stellplatz, z. B. H2-A"; "O2" erklärt sie nicht.
- **Nicht unter Windows gelaufen.** Weder `Tally starten.bat` noch der Leitstand. Mögliche Stolpersteine, die
  ich nicht ausschließen kann: `uv` nicht im Pfad, eine Sicherheitsabfrage von Windows beim ersten Start von
  Ollama, ein anderer Standardbrowser, der die Adresse nicht öffnet.
- **Nicht gegen das echte Ollama gelaufen.** Dass eine Anfrage an `/api/generate` ohne Frage das Modell lädt
  und `keep_alive: -1` es geladen hält, steht in der Dokumentation von Ollama. Das nachgebaute Ollama prüft nur,
  dass Tally genau das schickt.
- **Beim ersten Start braucht die Datei Internet** (für `uv`, Python und die Pakete; für Ollama das Modell).
  Danach läuft alles ohne.
- **Namen überlagern sich an engen Stellen.** Steht ein Mensch am Stellplatz S-A, liegt sein Name nahe an der
  Beschriftung "Schleuse". Das Kästchen beim Überfahren hilft; schön ist es nicht.
- **Nur ein Bildschirm-Entwurf**, für breite Bildschirme. Auf einem Handy ist er nicht benutzbar.
- **Der Browser-Test läuft nicht in der automatischen Prüfung auf GitHub.** H8.1 bis H8.4 sind hier gelaufen;
  dort werden sie übersprungen, nicht bestanden.

## Was diese Phase nicht zeigt

- Ob ein Fremder den Bildschirm versteht (H8.8, steht aus).
- Die wirkliche Ladezeit und das Geladen-Halten auf der RTX 3060 Ti.
- Den Start unter Windows.

## Nachprüfen

```bash
uv run pytest tests/test_phase8.py tests/test_bildschirm.py
```

```bash
uv run tally serve --wiedergabe --oeffnen
```
