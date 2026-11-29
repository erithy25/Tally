# Phase 2b – Zweite Zufahrt und Vorrang für verwaiste Aufgaben: Ergebnis

- Datum: 2026-11-29
- Vorab-Festlegung: [phase-2b-vorab.md](phase-2b-vorab.md) (Commit `20c57ce`, vor Umbau und Messung)
- Messung: `python -m tally.experiments.phase2b`, dieselben 100 Startwerte (0 bis 99) in drei Fassungen
- Gemessen in einer Linux-Cloud-Umgebung (4 CPU-Kerne, keine Grafikkarte), Python 3.12

## Kurzfassung

Alle sechs Hypothesen sind bestätigt. Die zweite Zufahrt beseitigt die Ursache "kein freier Weg" vollständig
(41 → 0 Meldungen). Die Zahl der Läufe, in denen ein Mensch eingreifen muss, sinkt aber nur von **62 auf 55**,
wie vorhergesagt. Der Rest ist Physik und Flottengröße, nicht Karte.

## Vorher und nachher

**A** = Stand von Phase 2 (eine Zufahrt, Zuteilung nur nach Anfahrtszeit) · **B** = eine Zufahrt, Verwaiste
zuerst · **C** = zweite Zufahrt, Verwaiste zuerst (ab jetzt Standard).

| | A | B | C |
|---|---:|---:|---:|
| **Läufe mit Eingriff durch Menschen** (von 100) | **62** | 62 | **55** |
| Meldungen an den Menschen gesamt | 109 | 109 | 66 |
| davon "kein freier Weg" | 41 | 41 | 0 |
| Blockierte Aufgaben gesamt (von 900) | 107 | 107 | 66 |
| Neuvergaben an einen anderen Roboter | 17 | 17 | 22 |
| davon binnen 2 s | 10 | 15 | 21 |
| Längste Wartezeit bis zur Neuvergabe | 189 s | 35 s | 35 s |
| Kisten im Lager, Mittel von 8 | 7,18 | 7,18 | 7,56 |
| Läufe mit allen 8 Kisten im Lager | 60 | 60 | 67 |
| Schlechtester Lauf, Kisten im Lager | 2 | 2 | 5 |
| Längster Lauf bis zum Ende | 1 310 s | 1 310 s | 755 s |

## Zwei Kennzahlen: nötige und vermeidbare Eingriffe

Nachgetragen am 2026-11-29. Die Regel für die Einteilung steht in
[kennzahl-eingriffe.md](../kennzahl-eingriffe.md) und wurde festgelegt (Commit `79c4a5d`), bevor die Läufe
einsortiert wurden. Jede Meldung trägt seitdem einen festen Ursachen-Schlüssel; die Einstufung ist eine Tabelle
im Code (`src/tally/dispatch/eingriff.py`).

| Läufe von 100 | A (Phase 2) | C (ab Phase 2b) |
|---|---:|---:|
| **Eingriff nötig** (Ladung liegt auf dem ausgefallenen Roboter) | **29** | **29** |
| **Eingriff vermeidbar** | **33** | **26** |
| davon durch den Testaufbau (einziger Kontroll-Roboter) | 22 | 22 |
| davon durch die Anlage (Abholort gesperrt, kein Weg, kein Parkplatz) | 11 | 4 |
| Kein Eingriff | 38 | 45 |
| Ungeklärt | 0 | 0 |

| Meldungen | A | C |
|---|---:|---:|
| nötig | 29 | 29 |
| vermeidbar durch die Anlage | 58 | 15 |
| vermeidbar durch den Testaufbau | 22 | 22 |
| vermeidbar durch den Einsatzleiter | 0 | 0 |

Lesart: Die zweite Zufahrt hat die vermeidbaren Eingriffe durch die Anlage von 11 auf 4 Läufe gesenkt. Kein
einziger Eingriff geht bisher auf eine falsche Entscheidung des Einsatzleiters zurück.

### Der einzige Kontroll-Roboter ist eine Schwäche des Testaufbaus

22 der 26 vermeidbaren Läufe entstehen, weil die Flotte genau einen Roboter mit der Fähigkeit Kontrolle hat
(Scout 1). Fällt er aus, kann niemand die Abschlusskontrolle fahren. **Das ist eine Schwäche meines
Testaufbaus, nicht des Einsatzleiters:** Er erkennt den Ausfall, stellt korrekt fest, dass kein fähiger Roboter
mehr da ist, und meldet es. Mehr kann er mit dieser Flotte nicht tun.

Folge für die Abnahme in Phase 5: Die Flotte bekommt einen **zweiten Roboter mit der Fähigkeit Kontrolle**.
Erst dann misst die Kennzahl den Einsatzleiter und nicht die Flottenliste.

Der blockierte Abholort (4 Läufe, 7 mit weiteren Ursachen) bleibt bis nach dem MVP offen.

## Ursachen der Meldungen

| Ursache | A: Meldungen | A: Läufe | C: Meldungen | C: Läufe | Beispiel (Fassung C) |
|---|---:|---:|---:|---:|---|
| Ladung liegt auf dem ausgefallenen Roboter | 29 | 29 | 29 | 29 | Startwert 0: "K7 auf dem ausgefallenen Atlas 1 bei L-C liegt und geborgen werden muss" |
| Einziger Kontroll-Roboter ausgefallen | 22 | 22 | 22 | 22 | Startwert 9: "kein einsatzfähiger Roboter mit der Fähigkeit Kontrolle mehr da ist" |
| Abholort durch den ausgefallenen Roboter selbst gesperrt | 15 | 7 | 15 | 7 | Startwert 25: "der Abholort H2-B durch den ausgefallenen Atlas 2 gesperrt ist" |
| Roboter kommt zu keinem Parkplatz | 2 | 2 | 0 | 0 | in A, Startwert 25: "es von dort keinen freien Weg zu einem Parkplatz gibt" |
| Kein freier Weg: Ausfahrt des Abholorts gesperrt | 18 | | 0 | 0 | in A, Startwert 2: "es von H2-B keinen freien Weg zu einem Abstellplatz in Lager gibt" |
| Kein freier Weg: Zufahrt zum Abholort gesperrt | 16 | | 0 | 0 | in A, Startwert 2: "kein einsatzfähiger Roboter den Abholort H2-C noch erreichen kann" |
| Kein freier Weg: beladener Roboter erreicht keinen Abstellplatz | 4 | | 0 | 0 | in A, Startwert 25: "Mule 2 mit K1 keinen freien Weg zu einem Abstellplatz in Lager hat" |
| Kein freier Weg: Kontroll-Roboter erreicht die Halle nicht | 3 | | 0 | 0 | in A, Startwert 10 |
| **Summe** | **109** | **62** | **66** | **55** | |

"Kein freier Weg" betraf in A zusammen 18 Läufe. Ein Lauf kann mehrere Ursachen haben, deshalb ergeben die
Läufe-Spalten in der Summe mehr als 62 bzw. 55.

Die verbleibenden 55 Läufe in Fassung C: 26-mal nur Ladung auf totem Roboter, 22-mal nur der Kontroll-Roboter,
4-mal nur der Abholort selbst gesperrt, 3-mal Abholort und Ladung zusammen.

## Ergebnis je Hypothese

| Nr. | Kriterium | Gemessen | Urteil |
|---|---|---|---|
| H2b.0 | Fassung A liefert exakt die Zahlen aus dem Phase-2-Bericht | 62 Läufe, 109 Meldungen, 17 Neuvergaben, 7,18 Kisten: alle vier identisch | bestätigt |
| H2b.1 | In C haben 52 bis 58 Läufe eine Meldung (erwartet rund 55) | 55 | bestätigt |
| H2b.2 | In C höchstens 75 Meldungen, "kein freier Weg" höchstens 8 | 66 Meldungen, "kein freier Weg" 0 | bestätigt |
| H2b.3 | Mittel der Kisten im Lager in C mindestens 7,50 | 7,56 | bestätigt |
| H2b.4 | In B längste Wartezeit unter 150 s; nicht alle Neuvergaben binnen 2 s | 35 s; 15 von 17 binnen 2 s | bestätigt |
| H2b.5 | In C: 0 Doppelbelegungen, jede Aufgabe endet, H1.1 bis H1.6 sowie H2.1, H2.3 bis H2.6 gelten weiter | 0 Doppelbelegungen; 100 von 100 Läufen enden; alle genannten Kriterien erfüllt | bestätigt |

Das vorab benannte Risiko (zwei Roboter blockieren sich auf einem Stichweg) ist in keinem der 100 Läufe
aufgetreten.

Testsuite gesamt: 120 Tests grün, 1 übersprungen (Live-Vergleich mit Kortyn), 1 erwartet fehlschlagend
(H2.2 b, siehe unten).

## Was sich nicht geändert hat

- **H2.2 b bleibt widerlegt.** "Jede Neuvergabe binnen 2 s" gilt jetzt für 21 von 22 statt für 10 von 17. Der
  eine späte Fall (35 s, Startwert 26) wartete, weil alle fähigen Roboter beschäftigt waren. Das Kriterium
  verlangt alle; es ist weiter verfehlt.
- **Erkennung:** stumm 6,5 bis 7,5 s, gemeldet 0,02 s, 0 Fehlalarme. Unverändert.
- **Begründungen:** 2 von 889 Zuteilungen weichen ab (0,22 %), beide während eines noch unerkannten Ausfalls.

## Nachmessung Phase 1 auf der neuen Karte

| Kriterium | Alte Karte | Neue Karte |
|---|---|---|
| H1.1 Gleicher Fingerabdruck in 3 Prozessen | ja | ja |
| H1.2 Doppelbelegungen in 100 Läufen | 0 bei 16 656 Fahrten | 0 bei 18 244 Fahrten |
| H1.3 Nachrichten bestehen die offiziellen Schemas | ja | ja |
| H1.4 Ausfall sichtbar: stumm / gemeldet | 6,5 bis 7,5 s / 0 s | 6,5 bis 7,5 s / 0 s |
| H1.5 Zurückgelegte Strecke in 600 s | Roboter 412 bis 615 m, Menschen 310 und 474 m | Roboter 404 bis 504 m, Menschen 305 und 474 m |
| H1.6 600 simulierte Sekunden in echter Zeit | 0,41 s | 0,35 s |

## Einschränkungen

- **Die Vorhersage stützte sich auf die bereits vorhandenen 100 Läufe.** Dass 62 auf rund 55 fällt, habe ich
  aus der Auszählung der alten Läufe abgeleitet, bevor die neue Karte existierte. Das macht die Hypothese
  ehrlich, aber nicht kühn: Sie hätte nur scheitern können, wenn die neue Karte neue Probleme erzeugt.
- **Die Situationen sind fast identisch.** In A und C hatte der ausgefallene Roboter in denselben 55 Läufen
  eine Aufgabe, davon 29-mal bereits geladen. Die kürzesten Wege nutzen die zweite Zufahrt im Normalbetrieb
  kaum; sie zählt erst nach einem Ausfall. Der Vergleich ist damit sauberer als vorab befürchtet.
- **Der Zufallsfahrer aus Phase 1 hat eine neue Regel** (kein Ziel, das ein anderer Roboter belegt oder
  ansteuert). Ohne sie würde er sich auf Stichwegen in beide Richtungen selbst blockieren. Die Phase-1-Zahlen
  der beiden Spalten oben stammen deshalb nicht vom exakt selben Fahrer.
- **Stichwege in beide Richtungen sind nur mit Reservierung sicher gegen Blockaden.** Der Einsatzleiter
  reserviert jeden Stellplatz für genau einen Roboter. Ein anderes Leitsystem ohne diese Regel könnte sich auf
  dieser Karte festfahren.

## Bewertung

Die Karte war das kleinere Problem. Um deutlich unter 55 zu kommen, braucht es andere Hebel:

| Hebel | Betroffene Läufe | Was nötig wäre |
|---|---:|---|
| Zweiter Roboter mit der Fähigkeit Kontrolle, oder ein Mensch übernimmt die Kontrolle | 22 | eine Zeile in der Flottenliste, bzw. Aufgaben für Menschen |
| Ladung auf totem Roboter | 29 | Bergungsaufgabe für einen Menschen; bleibt ein Eingriff, wäre aber eine geführte Aufgabe statt einer bloßen Meldung |
| Roboter stirbt im Abholort | 7 | Bergung, oder Ware auf mehrere Stellplätze verteilen |

Mit einem zweiten Kontroll-Roboter allein wären rechnerisch rund 33 Läufe erreichbar. **Unter 30 kommt man in
dieser Szene nur, wenn "Eingriff" nicht mehr jede Bergung mitzählt.** 29 % der Ausfälle treffen einen
beladenen Roboter; das ändert keine Software.

## Nachprüfen

```bash
uv run pytest tests/test_phase2b_acceptance.py
```

```bash
uv run python -m tally.experiments.phase2b
```
