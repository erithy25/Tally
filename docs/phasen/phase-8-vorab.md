# Phase 8 – Bildschirm für Fremde: Vorab-Festlegung

Geschrieben und committet **vor** der Umsetzung. Änderungen nur als datierter Nachtrag am Ende.

- Datum: 2026-11-30
- Baut auf: Phase 7 (Aufgaben für Menschen, Branch `claude/phase-7-aufgaben-fuer-menschen`)
- Anlass: Der Bildschirm aus Phase 4 ist für jemanden gebaut, der Tally kennt. Die Legende ist 12 Pixel klein
  und nennt "gesperrter Knoten" und "Einsatzleiter", Menschen sind namenlose Dreiecke, und wer den ersten Satz
  eingibt, wartet auf der RTX 3060 Ti 87 s, weil das Sprachmodell erst dann geladen wird (Phase 6).

## Worum es geht

Ein Mensch ohne Vorwissen soll Karte und Logbuch ohne Erklärung verstehen. Und der Start soll unter Windows
ein Doppelklick sein, nach dem niemand vor einem leeren Eingabefeld wartet.

## Was umgesetzt wird (festgelegt)

1. **Karte:** Jeder Mensch trägt seinen Namen als Beschriftung. Fährt man mit der Maus über einen Roboter,
   erscheint sofort ein Kästchen mit vollem Namen und dem, was er gerade tut (bisher: nur das Kürzel "A1" und
   der träge Hinweis des Browsers).
2. **Legende:** eigener Kasten mit Symbol und Wort je Zeile, Schrift mindestens 15 Pixel, ohne Fachwörter. Sie
   erklärt jedes Zeichen, das auf der Karte vorkommt.
3. **Wörter:** Auf dem Bildschirm steht in der Grundansicht keines dieser Fachwörter: *Knoten, Einsatzleiter,
   Zuteilung, Neuvergabe, Umleitung, Sperrung, VDA, MQTT, Seed, Startwert, Kassette*. Die Arten im Logbuch und
   die Stände der Aufgaben bekommen Alltagswörter (zum Beispiel "Aufgabe vergeben" statt "Zuteilung", "in
   Arbeit" statt "zugeteilt").
4. **Logbuch:** Die Grundansicht "Das Wichtigste" zeigt, was ein Fremder braucht: Ziele, vergebene Aufgaben,
   Ausfälle, Aufgaben für Menschen und ihre Antworten, Erledigtes, Hilferufe, Erlaubnis. Einträge über gesperrte
   Stellen, andere Wege und Parken stehen unter "Alles". **Die Sätze selbst und das gespeicherte Logbuch
   bleiben unverändert**; nur die Anzeige wählt aus. So bleiben alle Fingerabdrücke gültig.
5. **Kurze Einführung:** drei Zeilen über der Karte ("So liest du diesen Bildschirm"), wegklickbar.
6. **Sprachmodell vorladen:** `tally serve` lädt das Modell sofort beim Start und hält es geladen. Der Bildschirm
   zeigt währenddessen einen Ladebalken mit vergangenen Sekunden; das Eingabefeld ist so lange gesperrt.
   - Ollama meldet beim Laden keinen Fortschritt. **Der Balken ist deshalb eine Schätzung aus der Zeit**
     (vergangene Sekunden geteilt durch die erwartete Ladezeit, Voreinstellung 90 s) und so beschriftet.
   - Geladen halten: Jede Anfrage an Ollama trägt `keep_alive: -1`. Das wird beim Senden ergänzt und gehört
     nicht zur gespeicherten Anfrage; die Kassetten aus Phase 3 passen weiter.
   - Läuft Ollama nicht oder fehlt das Modell, steht das in einem Satz auf dem Bildschirm, mit dem, was zu tun
     ist; Tally versucht es alle 5 s erneut.
   - Weiter `qwen3:8b`, `think: false`, lokal. Daran ändert sich nichts.
7. **Start mit Doppelklick:** eine Datei `Tally starten.bat` im Hauptordner. Sie prüft, ob `uv` da ist, richtet
   die Umgebung ein, startet Ollama, falls es installiert ist und nicht läuft, startet den Leitstand und öffnet
   den Browser (`tally serve --oeffnen`). Ohne Ollama startet sie mit den gespeicherten Antworten und sagt das.

## Hypothesen und Erfolgskriterien

| Nr. | Hypothese | Erfolgskriterium (messbar) | Gilt als widerlegt, wenn |
|---|---|---|---|
| H8.1 | Menschen und Roboter sind auf der Karte benennbar. | Browser-Test: Neben jedem der 2 Menschen steht sichtbar sein Name. Beim Überfahren jedes der 5 Roboter erscheint binnen 0,5 s ein Kästchen mit vollem Namen und Tätigkeit; es verschwindet beim Verlassen. | ein Name fehlt, oder ein Kästchen fehlt, kommt später oder bleibt stehen |
| H8.2 | Die Legende ist groß und vollständig. | Browser-Test: Schriftgröße der Legende mindestens 15 px (vorher 11,9 px). Sie hat je einen Eintrag für: Roboter arbeitet, wartet, frei, fährt zum Parkplatz, ausgefallen, Mensch, Kiste, gesperrte Stelle, Stellplatz, Parkplatz, Fahrweg, Fußweg. | kleiner als 15 px oder ein Zeichen der Karte ohne Eintrag |
| H8.3 | Die Grundansicht kommt ohne Fachwörter aus. | Browser-Test nach Ziel, Ausfall und Aufgabe für einen Menschen: Im sichtbaren Text der Seite (Grundansicht) kommt keines der elf Wörter aus Punkt 3 vor. Unter "Alles" stehen weiterhin alle Einträge. | eines der Wörter sichtbar ist, oder "Alles" Einträge unterschlägt |
| H8.4 | Niemand wartet nach dem ersten Satz auf das Laden. | Mit einem nachgebauten Ollama, das 4 s zum Laden braucht (eigener Prozess): (a) Tally fordert das Laden an, **bevor** ein Ziel eingegeben wurde. (b) Währenddessen zeigt der Bildschirm den Ladebalken, das Eingabefeld ist gesperrt. (c) Danach verschwindet der Balken, und das erste Ziel ist binnen 3 s in Aufgaben zerlegt. (d) Jede Anfrage trug `keep_alive: -1` und `think: false`. (e) Die 30 Anfragen der Test-Ziele finden weiter ihren Eintrag in der Kassette. | einer der fünf Punkte nicht gilt |
| H8.5 | Störungen des Sprachmodells sind verständlich. | Automatischer Test: Ist Ollama nicht erreichbar oder das Modell nicht vorhanden, steht ein Satz mit der Abhilfe im Zustand für den Bildschirm; nach Behebung lädt Tally ohne Neustart. Mit `--wiedergabe` gibt es keinen Balken. | der Satz fehlt, oder Tally erholt sich nicht |
| H8.6 | Der Start ist ein Doppelklick. | `Tally starten.bat` liegt im Hauptordner, hat Windows-Zeilenenden, enthält nur ASCII-Zeichen und ruft `tally serve --oeffnen` auf. `--oeffnen` öffnet die Adresse des Leitstands im Browser (automatischer Test mit einem untergeschobenen Öffner). | eines davon fehlt |
| H8.7 | Nichts Bisheriges bricht. | Alle bisherigen Tests bleiben grün, insbesondere: keine Anfrage an fremde Adressen (H4.2 a), Zustandsabfrage im Mittel unter 20 ms (H4.4), Nachspielen bitgleich (H4.3, H7.7), MVP-Fingerabdrücke unverändert (H7.0). | einer davon scheitert |
| H8.8 | **Ein Mensch ohne Vorwissen versteht Karte und Logbuch in unter 2 Minuten.** | Test durch den Auftraggeber mit einer Person, die Tally nicht kennt (Ablauf unten). Bestanden, wenn sie nach höchstens 2 Minuten mindestens 4 der 5 Fragen richtig beantwortet. | 3 oder weniger richtig, oder mehr als 2 Minuten |

## Ablauf des 2-Minuten-Tests (H8.8, führt der Auftraggeber durch)

Vorbereitung ohne die Testperson: Tally starten, `Halle 2 bis heute Abend leer räumen` eingeben, warten bis
ein Roboter "trägt K…" zeigt, bei ihm "Ausfall" klicken, die Aufgabe für den Menschen **nicht** beantworten,
auf "Pause" klicken. Dann die Person vor den Bildschirm setzen, nichts erklären, 2 Minuten laufen lassen
(die Person darf klicken und die Maus bewegen). Danach fragen:

1. Welcher Roboter ist ausgefallen, und wo auf der Karte steht er?
2. Wo ist Mira gerade (oder Jonas), und was tut sie?
3. Was bedeutet das rote Kreuz auf der Karte?
4. Wer soll jetzt was tun? (Die Aufgabe für den Menschen, sinngemäß.)
5. Warum hat Tally diese Aufgabe gerade dieser Person gegeben? (Steht im Logbuch.)

Das Ergebnis trage ich nach dem Test als datierten Nachtrag in den Ergebnisbericht ein, so wie es ausfällt.

## Was ich hier nicht prüfen kann (vorab benannt)

- **Die 87 s auf der RTX 3060 Ti.** In dieser Umgebung gibt es weder Ollama noch eine Grafikkarte. H8.4 zeigt
  mit einem nachgebauten Ollama, dass Tally zur richtigen Zeit das Richtige anfordert. Dass das echte Ollama
  das Modell danach wirklich geladen hält, steht in dessen Dokumentation; gemessen ist es hier nicht. Im
  Ergebnisbericht steht, wie der Auftraggeber es auf seinem Rechner in einer Minute nachprüft.
- **Windows.** `Tally starten.bat` ist hier nicht ausgeführt worden; es gibt keinen Windows-Rechner. H8.6 prüft
  nur, was sich ohne Windows prüfen lässt.
- **H8.8** entscheidet eine echte Person, nicht ich.

## Bewusst offen gelassen

- Bildschirm für Handy oder Tablett, andere Sprachen, Barrierefreiheit über Farbe hinaus.
- Die Karte bleibt schematisch; ein echter Hallenplan ist nicht hinterlegt.
- Anmeldung und ein Gerät je Mensch.
