# Phase 9 – Blockierter Abholort: Vorab-Festlegung

Geschrieben und committet **vor** der Umsetzung und vor jeder Messung mit Umlagern. Änderungen nur als
datierter Nachtrag am Ende.

- Datum: 2026-11-30
- Baut auf: Phase 7 (Aufgaben für Menschen) und Phase 8, Stand Commit `c02c570`
- Anlass: Bleibt ein Roboter **im Abholort selbst** liegen, kommt kein anderer Roboter mehr an die Kisten, die
  dort noch stehen. Tally meldet dann je Kiste "Abholort gesperrt", und die Kisten bleiben stehen. Das sind die
  letzten Meldungen, die nach der Kennzahl-Regel vermeidbar sind.

## Ausgangslage (auf dem Stand nach Phase 8 gemessen, vor dem Umbau)

Dieselben 100 Startwerte (0 bis 99), ein zufälliger Ausfall je Lauf.

| | Phase-2b-Aufbau (C) | Abnahme-Aufbau |
|---|---:|---:|
| Läufe mit blockiertem Abholort | 7 | 7 |
| davon ohne weitere Ursache ("vermeidbar") | 4 | 4 |
| davon zusätzlich Ladung auf dem Roboter ("nötig") | 3 | 3 |
| Kisten, die im blockierten Abholort stehen bleiben (= Meldungen) | 15 | 15 |
| Kisten je betroffenem Abholort | 1 bis 3 | 1 bis 3 |
| Kisten im Lager, Summe über 100 Läufe (von 800) | 785 | 785 |
| Läufe mit allen 8 Kisten im Lager | 93 | 93 |

## Zwei Wege, und warum dieser

| Weg | Was geschieht | Folge |
|---|---|---|
| **A: Ein Mensch lagert um** (umgesetzt) | Ein Mensch trägt die Kiste aus dem blockierten Abholort in den Nachbar-Stellplatz. Von dort holt sie ein Roboter. | Die Kiste kommt an. Es bleibt ein Eingriff. |
| B: Größerer Stellplatz (nicht umgesetzt) | Jeder Abholort bekommt eine zweite Stelle, an der ein Roboter andocken kann. | Kein Mensch nötig. Aber die Lösung steckt in der simulierten Halle, nicht in Tally. |

Die Kennzahl-Regel nennt als Abhilfe "größere Stellplätze oder verteilte Ware", also die Anlage. **Tally kann
bei einem Kunden keine Halle umbauen.** Was Software tun kann, ist Weg A: die Arbeit so teilen, dass der Mensch
zehn Meter trägt und der Roboter den Rest fährt. Weg B wäre ein Umbau der Karte wie die zweite Zufahrt in
Phase 2b; er ist hier bewusst nicht gewählt und bleibt als Möglichkeit notiert.

**Ehrlich gesagt heißt das: Die 4 Läufe bleiben nach der Regel "vermeidbar".** Sie werden geführt und gelöst,
nicht vermieden. Der Nachtrag zur Kennzahl-Regel hält das vor der Messung fest.

## Festgelegte Regeln (keine KI, nachrechenbar)

- **Wann:** Eine offene Transportaufgabe, deren Abholort durch einen ausgefallenen Roboter gesperrt ist
  (Ursachen-Schlüssel `abholort_gesperrt`).
- **Was:** Die Aufgabe bekommt den Stand "Mensch gefragt". Der nächste freie Mensch (Regel wie in Phase 7)
  bekommt den Satz, zum Beispiel:
  > Jonas: Geh zu H2-B, nimm K5 aus dem Stellplatz, bring sie nach H2-A (Halle 2).
- **Wohin:** in den zu Fuß nächsten Stellplatz **derselben Zone**, der nicht gesperrt ist und für Roboter eine
  freie Ausfahrt hat. Gibt es keinen, bleibt es bei der Meldung.
- **Je Kiste eine Aufgabe.** Ein Mensch trägt eine Kiste auf einmal. Stehen mehrere Kisten im Abholort, werden
  sie nacheinander vergeben; ist der andere Mensch frei, bekommt er die nächste.
- **Nach "erledigt":** Die Kiste steht laut Bestand im neuen Stellplatz, die Aufgabe ist wieder offen und geht
  nach der normalen Regel an einen Roboter. Im Logbuch steht beides.
- **"Geht nicht", Schweigen, überfällig:** wie in Phase 7 (weitergeben, 120 s, 900 s). Übernimmt niemand, geht
  die Meldung an den Leitstand, weiter mit der Ursache `abholort_gesperrt`.
- Der simulierte Mensch geht auf dem Fußweg zum Abholort, tritt an den Stellplatz heran (er betritt ihn nicht,
  dort liegt der Roboter), nimmt die Kiste (10 s), trägt sie zum Nachbar-Stellplatz (1,0 m/s) und stellt sie ab
  (5 s). Die Fahrspur kreuzt er dabei nicht.

## Hypothesen und Erfolgskriterien

Gemessen in beiden Aufbauten (C und Abnahme), Startwerte 0 bis 99; alle Kriterien müssen in beiden bestehen.

| Nr. | Hypothese | Erfolgskriterium (messbar) | Gilt als widerlegt, wenn |
|---|---|---|---|
| H9.0 | Der Umbau verändert das bisherige Verhalten nicht. | Mit abgeschaltetem Umlagern liefern alle 100 Läufe denselben Fingerabdruck wie auf dem Stand nach Phase 8 (`tests/data/phase9_stand_phase8_fingerabdruecke.json`, committet mit dieser Festlegung). | ein Fingerabdruck abweicht |
| H9.1 | Aus jeder Meldung "Abholort gesperrt" wird eine geführte Aufgabe. | In genau den **7** Läufen entstehen zusammen **15** Aufgaben zum Umlagern; es gibt **0** bloße Meldungen mit dieser Ursache. Jeder Satz nennt Mensch, Abholort, Kiste und Ziel-Stellplatz. | eine Aufgabe fehlt, eine Meldung bleibt oder ein Satz unvollständig ist |
| H9.2 | Alle Kisten kommen an. | **100 von 100 Läufen** enden mit allen 8 Kisten im Lager (Mittel **8,00**, Summe 800). Im Abnahme-Aufbau endet keine einzige Aufgabe als "blockiert". | ein Lauf mit weniger als 8 Kisten, oder im Abnahme-Aufbau eine blockierte Aufgabe |
| H9.3 | Das dauert Minuten. | Je umgelagerter Kiste, ab Erkennen des Ausfalls: bis sie im Nachbar-Stellplatz steht **Median höchstens 180 s, längste höchstens 360 s**; bis sie im Lager steht **Median höchstens 420 s, längste höchstens 900 s**. | einer der vier Werte überschritten ist |
| H9.4 | Die Aufgabe geht an den nächsten freien Menschen, und der Grund stimmt. | Wie H7.4: Nach den wahren Positionen der Simulation war der gewählte Mensch in **100 %** der Zuteilungen der nächste freie (Toleranz 2 m). | ein näherer freier Mensch übergangen wurde |
| H9.5 | Sicherheit, Verlässlichkeit und Kennzahl bleiben. | 0 Doppelbelegungen; jede Aufgabe endet; jede Nachricht verweist auf einen Eintrag mit Grund; gleicher Fingerabdruck in 3 Prozessen. Kennzahl je Lauf unverändert: "nötig" 29, "vermeidbar" 26 (C) und 4 (Abnahme), 0 ungeklärt. Die 29 Bergungen aus Phase 7 werden weiter alle gelöst. | eines davon bricht |
| H9.6 | Tally reagiert auch hier auf "geht nicht". | Über die 7 betroffenen Startwerte (C): (a) Der zuerst Gefragte sagt immer "geht nicht": alle 15 Kisten kommen trotzdem an. (b) Beide sagen "geht nicht": 15 Meldungen `abholort_gesperrt` an den Leitstand, die Aufgaben blockiert, kein Lauf bleibt hängen. | in (a) eine Kiste fehlt oder in (b) eine Aufgabe ohne Ende bleibt |

Meine Erwartung zu H9.3, ohne Bestehen oder Durchfallen: Der Mensch braucht je Kiste rund 60 bis 110 s; bis
ins Lager dauert es im Median 250 bis 350 s, weil die Kiste auf einen freien Roboter warten muss.

## Beschreibend, ohne Bestehen oder Durchfallen

- Dauer bis zum Ende des Laufs in den 7 Läufen, vorher und nachher.
- Wie die Aufgaben auf Mira und Jonas fallen; wie oft der Mensch auf einen anderen Stellplatz ausweicht.
- Wie oft ein fahrender Roboter näher als 2 m an einem Menschen abseits des Fußwegs war (Erwartung: seltener
  als bei der Bergung, weil die Fahrspur nicht gekreuzt wird; ein Roboter im Nachbar-Stellplatz kann aber nah
  sein).

## Bewusst offen gelassen

- Weg B (zweite Andock-Stelle je Stellplatz). Wer die Zahl der vermeidbaren Eingriffe auf 0 bringen will,
  braucht ihn.
- Den toten Roboter wegschaffen. Er bleibt liegen; der Stellplatz bleibt für den Rest des Laufs gesperrt.
- Mehrere Kisten auf einmal tragen, Hilfsmittel wie Hubwagen.
- Der einzige Kontroll-Roboter im Aufbau C (22 Läufe, Ursache Testaufbau) bleibt, wie er ist.
