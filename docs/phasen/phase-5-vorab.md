# Phase 5 – Abnahme des MVP: Vorab-Festlegung

Geschrieben und committet **vor** der Umsetzung der Abnahmetests und vor jeder Messung mit der Abnahme-Flotte.
Änderungen nur als datierter Nachtrag am Ende.

- Datum: 2026-11-29
- Baut auf: Phase 0 bis 4

## Worum es geht

Die erste Version gilt laut Auftrag als fertig, wenn sechs Punkte erfüllt sind. Phase 5 prüft genau diese
sechs Punkte, je mit einem eigenen automatischen Test, und fasst das Ergebnis zusammen.

## Abnahme-Aufbau (festgelegt)

- **Flotte mit zweitem Kontroll-Roboter.** In Phase 2b entstanden 22 von 26 vermeidbaren Eingriffen, weil nur
  ein Roboter kontrollieren konnte. Das war eine Schwäche des Testaufbaus. Die Abnahme-Flotte hat weiterhin
  **5 Roboter**: Atlas 1, Atlas 2, Mule 1 (Transport) sowie Scout 1 und **Scout 2** (Kontrolle). Scout 2 ersetzt
  Mule 2 und übernimmt dessen Parkplatz P4. Es gibt 3 Transporter für 3 Abhol- und 3 Abstellplätze.
- **2 Menschen** wie bisher (Mira, Jonas).
- **Ziel als Satz:** "Halle 2 bis heute Abend leer räumen", übersetzt vom Hauptmodell `qwen3:8b`, abgespielt
  aus der gespeicherten Antwort.
- **Ein zufälliger Ausfall je Lauf** wie in Phase 2: zufälliger Roboter, Zeitpunkt zwischen 20 und 240 s,
  70 % stumm, 30 % mit Fehlermeldung.
- **100 Startwerte** (0 bis 99), neue Karte mit zweiter Zufahrt, Vorrang für verwaiste Aufgaben.

Die bisherige Flotte bleibt im Code erhalten, damit die Phasen 1 bis 4 nachmessbar bleiben.

## Die sechs Punkte des Auftrags als Kriterien

| Nr. | Punkt im Auftrag | Erfolgskriterium (messbar) | Gilt als nicht erfüllt, wenn |
|---|---|---|---|
| H5.1 | 5 simulierte Roboter und 2 simulierte Menschen laufen auf einer Karte. | Mit der Abnahme-Flotte: Alle 7 erscheinen auf der Karte des Einsatzleiters mit Position. Im Fahrbetrieb ohne Ausfall (600 s) legt jeder der 7 mindestens 50 m zurück. 0 Doppelbelegungen in allen 100 Abnahme-Läufen. | einer fehlt, einer steht, oder eine Doppelbelegung |
| H5.2 | Ein Ziel in normaler Sprache wird eingegeben, zerlegt und verteilt. | Der Satz wird zu 8 Transportaufgaben und 1 Kontrolle. Innerhalb der ersten simulierten Sekunde gehen Aufträge an 3 verschiedene Roboter. Das Logbuch nennt den Satz wörtlich und wie er verstanden wurde. | Aufgaben fehlen, niemand einen Auftrag bekommt oder der Satz nicht im Logbuch steht |
| H5.3 | Ein zufällig ausgefallener Roboter wird erkannt und seine Aufgabe neu vergeben. | 100 von 100 Ausfällen erkannt (stumm höchstens 8 s, gemeldet höchstens 1 s), kein Fehlalarm. Jede verwaiste Aufgabe, deren Ladung noch am Abholort liegt und deren Abholort frei ist, wird neu vergeben **und danach erledigt**. In mindestens 15 der 100 Läufe findet eine solche Neuvergabe statt. Keine Aufgabe bleibt ohne Ende. | ein Ausfall unerkannt bleibt, eine neu vergebbare Aufgabe nicht erledigt wird, oder es weniger als 15 Läufe mit Neuvergabe gibt |
| H5.4 | Jede Entscheidung steht im Logbuch. | In allen 100 Läufen: jeder gesendete Auftrag und jede Sofort-Aktion verweist auf einen Entscheidungs-Eintrag, jeder Statuswechsel einer Aufgabe hat einen Eintrag, jede Entscheidung hat einen Grund mit "weil". | eine Lücke |
| H5.5 | Alles läuft ohne Internet und ist im Virtual-Time-Modus reproduzierbar. | (a) Während der Abnahme-Läufe versucht das Programm keine einzige Netzwerkverbindung (gezählt, nicht nur gesperrt). (b) Der Bildschirm ruft im Browser-Test keine fremde Adresse auf. (c) Das Paket hat zur Laufzeit genau zwei Abhängigkeiten: `pydantic` und das eigene `simclock`. (d) Gleicher Startwert liefert in 3 getrennten Prozessen denselben SHA-256 über Logbuch und Ereignisprotokoll. | ein Verbindungsversuch, eine fremde Adresse, eine weitere Abhängigkeit oder ein abweichender Fingerabdruck |
| H5.6 | Es gibt Tests, die genau diese Punkte automatisch prüfen. | Die Datei `tests/test_phase5_acceptance.py` enthält je Punkt H5.1 bis H5.5 mindestens einen Test, dessen Name mit der Nummer beginnt; alle bestehen in der automatischen Prüfung auf GitHub. | ein Punkt keinen Test hat oder ein Test fehlschlägt |

## Zusätzliche Hypothese zur Kennzahl "Eingriffe"

Vorhersage aus den Zahlen von Phase 2b, bevor die Abnahme-Flotte gemessen wird: Mit 3 statt 4 Transportern
trifft der Ausfall häufiger einen Roboter, der gerade arbeitet. Ich erwarte deshalb **nicht weniger**, sondern
eher gleich viele oder etwas mehr nötige Eingriffe.

| Nr. | Hypothese | Erfolgskriterium | Gilt als widerlegt, wenn |
|---|---|---|---|
| H5.7 a | Der zweite Kontroll-Roboter beseitigt die Eingriffe durch den Testaufbau. | Läufe "vermeidbar durch den Testaufbau": **0** (vorher 22). | einer oder mehr |
| H5.7 b | Es bleiben wenige vermeidbare Eingriffe durch die Anlage. | Läufe "Eingriff vermeidbar" insgesamt: **höchstens 12** (vorher 26). | 13 oder mehr |
| H5.7 c | Die nötigen Eingriffe bleiben in derselben Größenordnung. | Läufe "Eingriff nötig": **25 bis 40** (vorher 29). | weniger als 25 oder mehr als 40 |
| H5.7 d | Kein Eingriff geht auf den Einsatzleiter zurück. | Meldungen "vermeidbar durch den Einsatzleiter": 0; ungeklärte Meldungen: 0. | eine oder mehr |

## Beschreibend, ohne Bestehen oder Durchfallen

- Kisten im Lager im Mittel, Dauer bis zum Ende, Zahl der Neuvergaben und Umleitungen.
- Vergleich mit der bisherigen Flotte auf denselben Startwerten.

## Was die Abnahme ausdrücklich nicht zeigt

- Keine echte Hardware, kein echter Funk, kein MQTT-Vermittler.
- Die Trefferquote des Sprachmodells ist Sache von Phase 3; hier wird ein einziger Satz verwendet.
- Geschwindigkeit des Sprachmodells auf der RTX 3060 Ti oder dem Jetson: nicht gemessen.
- Ob jemand dafür zahlt.
