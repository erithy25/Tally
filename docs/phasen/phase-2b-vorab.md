# Phase 2b – Zweite Zufahrt und Vorrang für verwaiste Aufgaben: Vorab-Festlegung

Geschrieben und committet **vor** dem Umbau und vor jeder Messung mit der neuen Karte. Änderungen nur als
datierter Nachtrag am Ende.

- Datum: 2026-11-29
- Anlass: Ergebnis von Phase 2 ([phase-2-ergebnis.md](phase-2-ergebnis.md)): In 62 von 100 Läufen muss nach
  einem Ausfall ein Mensch eingreifen.

## Was geändert wird

1. **Karte:** Jeder Stellplatz bekommt eine zweite Zufahrt und eine zweite Ausfahrt. Bisher: hinein nur vom
   Spurknoten davor, hinaus nur zum Spurknoten dahinter. Neu: Beide Stichwege sind in beide Richtungen
   befahrbar. Liegt ein Roboter auf einem der beiden Spurknoten, bleibt der Stellplatz über den anderen
   erreichbar und verlassbar.
2. **Zuteilung:** Verwaiste Aufgaben (ihr Roboter ist ausgefallen) haben Vorrang. Wird ein Roboter frei, bekommt
   er zuerst eine verwaiste Aufgabe und erst danach die mit dem kürzesten Anfahrtsweg.

## Ausgangslage (aus den vorhandenen 100 Läufen ausgezählt, vor dem Umbau)

| Läufe | Ursachen der Meldungen in diesem Lauf |
|---:|---|
| 38 | keine Meldung |
| 22 | nur: einziger Kontroll-Roboter ausgefallen |
| 19 | nur: Ladung liegt auf dem ausgefallenen Roboter |
| 7 | nur: kein freier Weg (Zufahrt oder Ausfahrt gesperrt) |
| 7 | Ladung auf ausgefallenem Roboter **und** kein freier Weg |
| 7 | Abholort durch den ausgefallenen Roboter selbst gesperrt, teils mit weiteren Ursachen |

Daraus folgt: **Nur 7 der 62 Läufe mit Eingriff haben ausschließlich eine Ursache, die die Karte beheben kann.**
In 51 Läufen liegt Ladung auf dem toten Roboter oder der einzige Kontroll-Roboter ist ausgefallen; in 4 weiteren
liegt der Roboter im Abholort selbst. Die Karte kann diese 55 Läufe nicht retten.

Die als Beispiel genannte Erwartung "Eingriffe sinken von 62 auf unter 30" ist deshalb mit dieser Änderung
**nicht erreichbar**. Sie wird hier nicht als Hypothese übernommen.

## Hypothesen und Erfolgskriterien

Gemessen mit denselben 100 Startwerten (0 bis 99) in drei Fassungen:
**A** alte Karte, alte Zuteilung · **B** alte Karte, Vorrang für Verwaiste · **C** neue Karte, Vorrang für Verwaiste.

| Nr. | Hypothese | Erfolgskriterium (messbar) | Gilt als widerlegt, wenn |
|---|---|---|---|
| H2b.0 | Die Messung ist vergleichbar. | Fassung A liefert exakt die Zahlen aus dem Phase-2-Bericht: 62 Läufe mit Meldung, 109 Meldungen, 17 Neuvergaben, im Mittel 7,18 Kisten im Lager. | eine dieser vier Zahlen abweicht |
| H2b.1 | Die zweite Zufahrt senkt die Zahl der Läufe mit Eingriff, aber nur wenig. | In Fassung C haben **52 bis 58** Läufe mindestens eine Meldung (erwartet rund 55). | es 59 oder mehr sind (kein Nutzen) oder 51 oder weniger (meine Analyse der Ursachen war falsch) |
| H2b.2 | Die Zahl der Meldungen sinkt deutlich stärker als die Zahl der betroffenen Läufe. | In Fassung C höchstens 75 Meldungen (vorher 109). Die Ursache "kein freier Weg" fällt von 41 auf höchstens 8. | mehr als 75 Meldungen oder mehr als 8-mal "kein freier Weg" |
| H2b.3 | Es kommen mehr Kisten an. | Mittel der Kisten im Lager in Fassung C mindestens 7,50 (vorher 7,18). | unter 7,50 |
| H2b.4 | Vorrang für Verwaiste verkürzt das längste Warten, rettet aber das 2-Sekunden-Kriterium nicht. | In Fassung B sinkt die längste Wartezeit bis zur Neuvergabe von 189 s auf unter 150 s. Der Anteil der Neuvergaben binnen 2 s bleibt unter 100 %. | die längste Wartezeit 150 s oder mehr beträgt, oder alle Neuvergaben binnen 2 s geschehen |
| H2b.5 | Sicherheit und Verlässlichkeit bleiben erhalten. | In Fassung C: 0 Doppelbelegungen; in 100 von 100 Läufen endet jede Aufgabe; alle Kriterien H1.1 bis H1.6, H2.1, H2.3, H2.4, H2.5 und H2.6 gelten weiter. | eines davon bricht |

## Bekanntes Risiko der neuen Karte

Stichwege in beide Richtungen erlauben eine neue Art von Blockade: Ein Roboter will aus dem Stellplatz hinaus
auf den Knoten, auf dem ein anderer steht, der in denselben Stellplatz hinein will. Erwartung: Das tritt mit
Einsatzleiter nicht auf, weil ein Stellplatz immer nur für einen Roboter reserviert ist. Geprüft wird das über
H2b.5 ("jede Aufgabe endet").

Der Zufallsfahrer aus Phase 1 kennt keine Reservierung. Er bekommt eine einfache Regel (kein Ziel, das gerade
ein anderer Roboter ansteuert oder belegt), sonst würde er sich auf der neuen Karte selbst blockieren.

## Einschränkung der Vergleichbarkeit

"Dieselben Startwerte" heißt: derselbe Roboter fällt zur selben Sekunde auf dieselbe Art aus. Weil die Wege
auf der neuen Karte kürzer sind, steht der Roboter in diesem Moment aber oft woanders und hat teils schon
geladen. Fassung A und C vergleichen also dieselben Ausfälle, nicht dieselben Situationen.
