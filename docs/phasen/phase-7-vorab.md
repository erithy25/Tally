# Phase 7 – Aufgaben für Menschen: Vorab-Festlegung

Geschrieben und committet **vor** der Umsetzung und vor jeder Messung mit Aufgaben für Menschen. Änderungen
nur als datierter Nachtrag am Ende.

- Datum: 2026-11-30
- Baut auf: MVP (Phase 0 bis 5) und Phase 6, Stand `main` (Commit `7880b28`)
- Anlass: In 29 von 100 Läufen liegt die Ladung auf dem ausgefallenen Roboter. Bisher schreibt Tally dann
  "Mensch gefragt: … kann nicht ausgeführt werden" ins Logbuch, und **nichts weiter geschieht**. Die Kiste
  bleibt bis zum Ende des Laufs auf dem Roboter liegen.

## Worum es geht

Statt einer bloßen Meldung bekommt ein bestimmter Mensch eine **geführte Aufgabe**: ein Satz, der sagt, wer
wohin gehen, was von welchem Roboter nehmen und wohin bringen soll. Beispiel:

> Mira: Geh zum Fahrweg bei H1-B, nimm K3 von Atlas 2, bring sie nach L-A (Lager).

Der Mensch antwortet am Bildschirm mit einem von drei Knöpfen: **angenommen**, **erledigt**, **geht nicht**.
Tally reagiert auf jede Antwort und auch darauf, dass keine kommt.

## Festgelegte Regeln (keine KI, nachrechenbar)

- **Wann:** Ein Roboter fällt aus und trägt seine Ladung bereits (Ursachen-Schlüssel
  `ladung_auf_ausgefallenem_roboter`). Nur dieser Fall. Der blockierte Abholort ist Sache von Phase 9.
- **Dieselbe Aufgabe, anderer Ausführender:** Die Transportaufgabe bleibt bestehen. Sie wechselt vom Roboter
  zum Menschen und bekommt die Stände "Mensch gefragt" und "Mensch arbeitet".
- **Wer:** der **nächste freie Mensch**.
  - *Frei* heißt: Er hat gerade keine Aufgabe von Tally (weder angeboten noch angenommen) und hat diese Aufgabe
    nicht schon abgelehnt. Seine sonstige Arbeit in der Halle gilt als unterbrechbar.
  - *Nächster* heißt: kürzester Fußweg bis zum Roboter (Fußweg plus das letzte Stück quer zum Roboter),
    gerechnet aus der zuletzt gemeldeten Position des Menschen. Bei Gleichstand entscheidet die Kennung.
  - Der Grund steht im Logbuch, mit den Entfernungen aller Kandidaten.
- **Wohin:** Tally nennt einen bestimmten Stellplatz im Zielort der Aufgabe: den vom Roboter aus zu Fuß
  nächsten, der nicht gesperrt und für Menschen erreichbar ist. Gibt es keinen, bleibt es bei der bisherigen
  Meldung. Ist der genannte Stellplatz belegt, wartet der Mensch bis zu 30 s und nimmt dann einen anderen im
  selben Zielort; er meldet, wo die Kiste wirklich steht.
- **Antwort "angenommen":** Logbuch-Eintrag, Stand "Mensch arbeitet".
- **Antwort "erledigt":** Die Aufgabe ist erledigt, der Bestand wird auf den gemeldeten Stellplatz gesetzt.
- **Antwort "geht nicht":** Die Aufgabe geht an den nächsten freien Menschen, der sie noch nicht abgelehnt
  hat. Der Grund steht im Logbuch.
- **Keine Antwort:** Kommt binnen **120 s** kein "angenommen", zählt das wie "geht nicht" (im Logbuch: "nicht
  reagiert"). Das Angebot wird zurückgezogen.
- **Niemand übernimmt:** Haben alle Menschen abgelehnt oder nicht reagiert, wird die Aufgabe blockiert und an
  den Leitstand gemeldet (neuer Ursachen-Schlüssel `kein_mensch_uebernimmt`).
- **Überfällig:** Kommt nach "angenommen" binnen **900 s** kein "erledigt", wird die Aufgabe blockiert und an
  den Leitstand gemeldet (neuer Ursachen-Schlüssel `bergung_ueberfaellig`). Keine Aufgabe bleibt ohne Ende.
- **Nachrichten:** Menschen kommen in VDA 5050 nicht vor. Die Aufgabe geht über Tallys eigenes Thema
  `tally/v1/human/<id>/task` hinaus, die Antwort kommt über `tally/v1/human/<id>/response` zurück. Der
  Einsatzleiter sieht den Menschen weiterhin nur über Nachrichten. Jede Aufgabe an einen Menschen verweist auf
  ihren Logbuch-Eintrag, wie jeder Auftrag an einen Roboter.

## Was der simulierte Mensch tut

- Er reagiert nach **3 bis 15 s** (aus dem Startwert gezogen). Ist er gerade zu Fuß zwischen zwei Punkten
  unterwegs, geht er erst bis zum nächsten Punkt.
- Er geht auf dem Fußweg bis zu dem Punkt, der dem Roboter am nächsten liegt, von dort quer zum Roboter, nimmt
  die Kiste (**10 s**), geht zurück zum Fußweg, trägt die Kiste zum Stellplatz (mit Kiste **1,0 m/s** statt
  1,3 m/s) und stellt sie ab (**5 s**). Danach verlässt er den Stellplatz und meldet "erledigt".
- Die Kiste kann er nur nehmen, wenn er höchstens **2 m** vom wirklichen Standort des Roboters entfernt steht
  (er sieht den Roboter; die gemeldete Position ist bis zu 1 s alt).
- In der Messung antwortet der simulierte Mensch selbst. Am Leitstand kommen die Antworten von den Knöpfen am
  Bildschirm; "erledigt" nimmt der Leitstand erst an, wenn die Kiste in der Simulation wirklich abgestellt ist.

## Was die Simulation dabei NICHT abbildet (vorab benannt)

- **Der Mensch betritt die Fahrspur.** In 18 der 29 Fälle (Phase-2b-Aufbau) liegt der Roboter auf der inneren
  Spur; der Mensch muss die äußere Spur kreuzen. Die Knoten, auf denen der tote Roboter liegt, sind gesperrt.
  Auf dem Weg dorthin gibt es aber **keine Prüfung, ob ein fahrender Roboter dem Menschen nahe kommt**. Echte
  Roboter bremsen dafür selbst (Sicherheits-Scanner); das ist hier nicht nachgebildet. Als ehrliche Kennzahl
  wird gezählt, wie oft ein fahrender Roboter näher als 2 m an einem Menschen abseits des Fußwegs war
  (beschreibend, siehe unten).
- Menschen irren nicht, lügen nicht und tragen jede Kiste. "Geht nicht" kommt in der Messung nur, wo es die
  Messung ausdrücklich vorgibt (H7.5).
- Zwei Menschen. Mehr Leute, Schichten, Pausen und Zuständigkeiten gibt es nicht.

## Ausgangslage (auf `main` gemessen, vor dem Umbau)

Dieselben 100 Startwerte (0 bis 99), ein zufälliger Ausfall je Lauf.

| | Phase-2b-Aufbau (Fassung C) | Abnahme-Aufbau (Phase 5) |
|---|---:|---:|
| Läufe "Eingriff nötig" (Ladung auf ausgefallenem Roboter) | 29 | 29 |
| davon gelöst (Kiste kommt im Lager an) | **0** | **0** |
| Läufe "Eingriff vermeidbar" | 26 | 4 |
| Kisten im Lager, Mittel von 8 | 7,56 | 7,56 |
| Läufe mit allen 8 Kisten im Lager | 67 | 67 |

Wo der Roboter mit der Ladung liegt (Fassung C, 29 Fälle): 18-mal auf der inneren Spur, 5-mal auf der äußeren
Spur, 5-mal im Abholort, 1-mal im Abstellplatz.

**Eine "Zeit bis zur Lösung" gab es bisher nicht**, weil nichts gelöst wurde. Das als Beispiel genannte
"Zeit bis zur Lösung sinkt deutlich" lässt sich deshalb nicht als Vorher-Nachher-Vergleich prüfen. Geprüft
wird stattdessen: gelöst ja oder nein, und eine feste Obergrenze für die Zeit.

## Hypothesen und Erfolgskriterien

Hauptmessung: **Phase-2b-Aufbau, Fassung C** (Standard-Flotte, zweite Zufahrt, Vorrang für Verwaiste),
Startwerte 0 bis 99, jetzt mit Aufgaben für Menschen. Dieselben Kriterien gelten zusätzlich für den
**Abnahme-Aufbau** (zwei Kontroll-Roboter, Ziel als Satz); H7.1 bis H7.4 und H7.6 müssen in beiden bestehen.

| Nr. | Hypothese | Erfolgskriterium (messbar) | Gilt als widerlegt, wenn |
|---|---|---|---|
| H7.0 | Der Umbau verändert das bisherige Verhalten nicht. | Mit abgeschalteten Aufgaben für Menschen liefern alle 100 Läufe in beiden Aufbauten **denselben Fingerabdruck** (SHA-256 über Ereignisprotokoll und Logbuch) wie auf `main`. Die Fingerabdrücke von `main` liegen in `tests/data/phase7_mvp_fingerabdruecke.json`, committet mit dieser Festlegung. | ein Fingerabdruck abweicht |
| H7.1 | Aus jeder nötigen Meldung wird eine geführte Aufgabe. | In genau den **29** Läufen, die bisher "Ladung auf ausgefallenem Roboter" meldeten, entsteht je **eine** Aufgabe für einen Menschen; es gibt **0** bloße Meldungen mit dieser Ursache. Jeder Aufgaben-Satz nennt den Menschen, den Ort, die Kiste, den Roboter und den Stellplatz. | eine Aufgabe fehlt, eine bloße Meldung bleibt oder ein Satz unvollständig ist |
| H7.2 | Alle 29 werden gelöst. | In **29 von 29** Läufen steht die Kiste am Ende laut Simulation im Zielort und die Aufgabe ist "erledigt". Kisten im Lager im Mittel **7,85** (mindestens 7,80), Läufe mit allen 8 Kisten **93** (mindestens 90). | eine Aufgabe ungelöst bleibt oder eine der beiden Zahlen unter der Mindestgrenze liegt |
| H7.3 | Die Lösung dauert Minuten, nicht ewig. | Zeit vom Erkennen des Ausfalls bis die Kiste im Zielort steht: **Median höchstens 180 s, längste höchstens 420 s** (simulierte Zeit). Bisher: nie gelöst. | Median über 180 s oder ein Fall über 420 s |
| H7.4 | Die Aufgabe geht an den nächsten freien Menschen, und der Grund stimmt. | Jede Zuteilung an einen Menschen hat einen Logbuch-Eintrag mit "weil" und den Entfernungen. Ein Prüfer rechnet aus den **wahren** Positionen der Simulation nach: In **100 %** der Zuteilungen war der gewählte Mensch der nächste freie (Toleranz 2 m, weil Positionen im Sekundentakt gemeldet werden). | eine Zuteilung ohne Grund bleibt oder ein näherer freier Mensch übergangen wurde |
| H7.5 | Tally reagiert auf "geht nicht" und auf Schweigen. | Zwei weitere Messungen über die 29 betroffenen Startwerte (Fassung C). (a) Der zuerst gefragte Mensch sagt immer "geht nicht": Die Aufgabe geht mit Grund im Logbuch an den anderen, **29 von 29 gelöst**. (b) Beide sagen "geht nicht": **29 Meldungen** `kein_mensch_uebernimmt`, alle 29 Aufgaben blockiert, kein Lauf bleibt hängen. Dazu je ein Einzeltest für "nicht reagiert" (120 s) und "überfällig" (900 s). | in (a) eine Aufgabe ungelöst bleibt, in (b) eine Aufgabe ohne Ende bleibt, oder ein Einzeltest scheitert |
| H7.6 | Sicherheit und Verlässlichkeit bleiben erhalten. | 0 Doppelbelegungen. In 100 von 100 Läufen endet jede Aufgabe. Jede Nachricht des Einsatzleiters (an Roboter **und** an Menschen) verweist auf einen Entscheidungs-Eintrag mit Grund; jeder Statuswechsel hat einen Eintrag. Die vermeidbaren Läufe bleiben unverändert (C: 26, Abnahme: 4), 0 ungeklärte. Gleicher Startwert liefert in 3 getrennten Prozessen denselben Fingerabdruck. | eines davon bricht |
| H7.7 | Der Mensch kann am Bildschirm antworten. | Über die Schnittstelle des Leitstands (automatischer Test ohne Browser): Nach einem ausgelösten Ausfall eines beladenen Roboters erscheint die Aufgabe mit Satz und Mensch; "angenommen" setzt den Stand, "erledigt" wird erst angenommen, wenn die Kiste abgestellt ist, "geht nicht" gibt die Aufgabe weiter. Eine aufgezeichnete Sitzung mit solchen Antworten liefert beim Nachspielen denselben Fingerabdruck. Zusätzlich derselbe Ablauf im echten Browser (läuft nur, wo ein Browser installiert ist). | ein Schritt scheitert oder das Nachspielen abweicht |

Meine Erwartung zu H7.3, ohne Bestehen oder Durchfallen: Median zwischen 100 und 160 s. Überschlag für den
häufigsten Fall (Roboter auf der inneren Spur rechts): 9 s Reaktion, rund 20 s Anmarsch, 10 s quer zum Roboter,
10 s Nehmen, 13 s zurück, rund 46 s Tragen bis ins Lager, 5 s Abstellen, dazu Wartezeiten.

## Kennzahl "Eingriffe": was sich ändert und was nicht

Die Regel in [kennzahl-eingriffe.md](../kennzahl-eingriffe.md) sagt bereits: Eine geführte Aufgabe "ändert die
Einstufung nicht". Dabei bleibt es. **Die 29 Läufe zählen weiter als "Eingriff nötig"**, denn ein Mensch muss
hin. Die Kennzahl wird nicht schöngerechnet.

Neu wird getrennt berichtet, was aus den nötigen Eingriffen wurde: geführt (Aufgabe für einen Menschen) und
gelöst (Kiste im Zielort). Die beiden neuen Ursachen-Schlüssel sind im Nachtrag der Regel eingestuft, vor der
ersten Messung.

## Beschreibend, ohne Bestehen oder Durchfallen

- Zeit bis "angenommen", Anteil der Fälle je Mensch (Mira, Jonas), zurückgelegte Wege.
- Dauer bis zum Ende des Laufs (wird länger, weil die Abschlusskontrolle auf den Menschen wartet).
- Wie oft ein fahrender Roboter näher als 2 m an einem Menschen abseits des Fußwegs war.
- Wie oft der Mensch auf einen anderen Stellplatz ausweichen musste.

## Bewusst offen gelassen

- Der blockierte Abholort (Phase 9) und die Kontrolle durch Menschen, wenn kein Kontroll-Roboter mehr da ist.
- Anmeldung: Am Leitstand kann jeder für jeden Menschen antworten.
- Ein eigenes Gerät je Mensch (Handy, Uhr). Die Knöpfe sitzen auf dem einen Bildschirm des Leitstands.
- Ob ein echter Mensch den Satz versteht (das ist Sache von Phase 8 und des 2-Minuten-Tests).
