# Phase 2 – Einsatzleiter: Vorab-Festlegung

Geschrieben und committet **vor** der Umsetzung von Phase 1 und 2. Änderungen nur als datierter Nachtrag am Ende.

- Datum: 2026-11-29
- Baut auf: Phase 1 (Welt, Nachrichten nach VDA 5050 3.0.0)

## Worum es geht

Der Einsatzleiter ist das Programm, das die Flotte führt (bei VDA 5050 heißt diese Rolle *Leitsteuerung*). Er
bekommt in dieser Phase ein **strukturiertes Ziel** (noch keine normale Sprache, das kommt in Phase 3), zum
Beispiel "räume Halle 2 ins Lager". Daraus macht er einzelne Aufgaben, verteilt sie an passende Roboter,
erkennt Ausfälle, verteilt neu und schreibt jede Entscheidung mit Grund ins Logbuch.

Er sieht die Welt **nur über Nachrichten**. Er kann nicht in die Simulation hineinschauen.

## Festgelegte Regeln (keine KI, nachrechenbar)

- **Zuteilung:** Eine offene Aufgabe geht an den freien, fähigen Roboter, der am schnellsten am Abholort ist
  (Fahrstrecke geteilt durch Geschwindigkeit). Bei Gleichstand entscheidet die Kennung. Das ist ein einfaches
  "Nächster zuerst"-Verfahren, kein Optimum über alle Aufgaben.
- **Ausfall gilt als erkannt**, wenn (a) der Vermittler `CONNECTION_BROKEN` meldet, (b) ein Zustand die
  Fehlerstufe `FATAL` trägt, oder (c) 12 s lang kein Zustand kam.
- **Nach einem Ausfall:** Die Knoten, auf denen der Roboter liegt, werden gesperrt. Seine Aufgabe geht zurück
  in die Liste und wird neu vergeben, **wenn die Ladung noch am Abholort liegt**. Trägt der ausgefallene Roboter
  die Ladung bereits, kann kein anderer Roboter sie holen: Die Aufgabe wird blockiert und an einen Menschen
  gemeldet. Roboter, deren Weg über gesperrte Knoten führt, werden umgeleitet.
- **Meldung an den Menschen** (Fachbegriff: *Eskalation*), wenn etwas nicht mehr geht: kein fähiger Roboter
  mehr, kein Weg, Ladung auf ausgefallenem Roboter, Roboter eingeschlossen.
- **Logbuch:** Jede Entscheidung ist ein deutscher Satz mit "weil". Beobachtungen (zum Beispiel "Aufgabe
  erledigt") stehen ebenfalls drin, brauchen aber keinen Grund.

## Hypothesen und Erfolgskriterien

Gemessen über **100 Startwerte**, je ein zufälliger Ausfall (zufälliger Roboter, Zeitpunkt zwischen 20 und 240 s,
70 % stumm, 30 % mit Fehlermeldung), Ziel "räume Halle 2 ins Lager" plus Kontrollfahrt, 3 600 simulierte Sekunden.

| Nr. | Hypothese | Erfolgskriterium (messbar) | Gilt als widerlegt, wenn |
|---|---|---|---|
| H2.1 | Jeder Ausfall wird erkannt, schnell und ohne Fehlalarm. | 100 von 100 Ausfällen erkannt. Verzögerung in simulierter Zeit: stumm höchstens 8 s, gemeldet höchstens 1 s. In 20 Läufen ohne Ausfall kein einziger Fehlalarm. | ein Ausfall unerkannt bleibt, zu spät erkannt wird oder ein Fehlalarm auftritt |
| H2.2 | Keine Aufgabe bleibt hängen. | In 100 von 100 Läufen endet jede Aufgabe als *erledigt* oder als *blockiert mit Meldung an den Menschen*. Jede verwaiste Aufgabe, deren Ladung noch am Abholort liegt und für die ein fähiger Roboter mit Weg existiert, wird binnen 2 s nach Erkennung neu vergeben. | eine Aufgabe ohne Ende bleibt oder eine neu vergebbare Aufgabe nicht neu vergeben wird |
| H2.3 | Jede Entscheidung steht im Logbuch. | Ein unabhängiger Prüfer liest alle vom Einsatzleiter gesendeten Aufträge und Sofort-Aktionen aus dem Nachrichtenprotokoll. Jede verweist auf genau einen Logbuch-Eintrag; jeder Statuswechsel einer Aufgabe hat einen Eintrag; jeder Entscheidungs-Eintrag hat einen nicht leeren Grund. 100 von 100 Läufen ohne Lücke. | eine Nachricht oder ein Statuswechsel ohne Eintrag bleibt |
| H2.4 | Die Gründe im Logbuch stimmen. | Für jede Zuteilung und Neuvergabe rechnet ein Prüfer aus den **wahren** Positionen der Simulation nach, dass der gewählte Roboter unter den genannten Kandidaten wirklich am schnellsten am Abholort war. Höchstens 1 % Abweichungen, und jede Abweichung muss durch veraltete Positionsmeldungen erklärbar sein (Nachrichten brauchen 20 ms, Positionen kommen im Sekundentakt). | mehr als 1 % abweichen oder eine Abweichung unerklärt bleibt |
| H2.5 | Der Einsatzleiter ist reproduzierbar. | Gleicher Startwert: 3 Läufe in getrennten Prozessen liefern denselben SHA-256 über Logbuch und Ereignisprotokoll. | ein Fingerabdruck abweicht |
| H2.6 | Es kracht weiterhin nie. | Der Prüfer aus H1.2 findet in allen 100 Läufen 0 Doppelbelegungen. | 1 Verstoß |

## Beschreibend, ohne Bestehen oder Durchfallen

- **Nutzen der Neuvergabe:** Dieselben 100 Läufe mit abgeschalteter Neuvergabe. Berichtet wird, wie viele Kisten
  jeweils im Lager ankommen. Erwartung: mit Neuvergabe deutlich mehr; die Größe des Unterschieds ist offen.
- Anteil der Läufe, in denen der Ausfall eine Meldung an den Menschen auslöst, und warum.
- Dauer bis zum Abschluss des Ziels mit und ohne Ausfall.

## Bewusst offen gelassen

- Menschen bekommen noch keine Aufgaben. Sie laufen umher, belegen Stellplätze und erhalten Meldungen.
- Kein Optimum über alle Aufgaben, keine Fristen, kein Laden.
- Fällt ein Roboter an einer ungünstigen Stelle aus, kann ein Stellplatz unerreichbar werden. Das gilt nicht
  als Versagen, solange es erkannt und gemeldet wird (H2.2).

## Nachtrag vom 2026-11-29 (nach der Messung)

H2.2, zweiter Satz, war ungenau formuliert: Gemeint war "für die ein **freier** fähiger Roboter mit Weg
existiert". Das Wort "freier" fehlte. Das Kriterium wird **nicht** nachträglich umgedeutet: Es gilt wie oben
geschrieben und ist in der Messung verfehlt (siehe [phase-2-ergebnis.md](phase-2-ergebnis.md)).
