# Phase 9b – Vorrang für umgelagerte Kisten: Vorab-Festlegung

Geschrieben und committet **vor** dem Umbau und vor jeder Messung mit der neuen Regel. Änderungen nur als
datierter Nachtrag am Ende.

- Datum: 2026-11-30
- Baut auf: Phase 9 und Phase 10, Stand Commit `ad6f3e5`
- Anlass: H9.3 ist im Abnahme-Aufbau zum Teil verfehlt. Eine umgelagerte Kiste steht dort im Median erst nach
  **468 s** im Lager; die Grenze war 420 s ([phase-9-ergebnis.md](phase-9-ergebnis.md)).

## Was das ist und was nicht

**Das Kriterium H9.3 wird nicht geändert und bleibt für Phase 9 als verfehlt stehen.** Diese Phase ändert das
Verhalten von Tally und stellt dafür eine neue Hypothese auf, so wie Phase 2b auf Phase 2 folgte. Die Grenze
von 420 s übernehme ich unverändert aus Phase 9.

Offenlegung: Die Ursache und alle Zahlen aus Phase 9 sind mir bekannt. Die Vorhersage unten ist deshalb nicht
blind. Sie kann trotzdem scheitern, weil ich die neue Regel noch nicht gemessen habe.

## Ursache (aus Phase 9)

Der Mensch ist nicht der Engpass: Die Kiste steht im Median nach 109 s im Nachbar-Stellplatz. Danach reiht sie
sich hinter allen anderen offenen Aufgaben ein und wartet auf einen freien Roboter. Im Abnahme-Aufbau sind
nach dem Ausfall nur 2 Transporter übrig.

## Was geändert wird

**Eine umgelagerte Kiste hat Vorrang.** Wird ein Roboter frei, bekommt er zuerst eine Aufgabe, deren Kiste ein
Mensch aus einem blockierten Abholort geholt hat, und erst danach die mit dem kürzesten Anfahrtsweg. Das ist
dieselbe Regel, die seit Phase 2b für verwaiste Aufgaben gilt; beide Gruppen stehen gleichrangig vorn.

Der Grund steht im Logbuch ("…, weil umgelagerte Kisten Vorrang haben und …"). Die Regel lässt sich
abschalten; die Messungen der Phasen 9 und 10 laufen ohne sie weiter.

## Hypothesen und Erfolgskriterien

Gemessen in beiden Aufbauten (C und Abnahme), Startwerte 0 bis 99.

| Nr. | Hypothese | Erfolgskriterium (messbar) | Gilt als widerlegt, wenn |
|---|---|---|---|
| H9b.0 | Ohne die neue Regel ändert sich nichts. | Mit abgeschaltetem Vorrang liefern alle 100 Läufe beider Aufbauten denselben Fingerabdruck wie nach Phase 9 (`tests/data/phase10_stand_phase9_fingerabdruecke.json`). | ein Fingerabdruck abweicht |
| H9b.1 | Mit Vorrang ist die Kiste rechtzeitig im Lager. | In **beiden** Aufbauten, je umgelagerter Kiste ab Erkennen des Ausfalls bis sie im Lager steht: **Median höchstens 420 s, längste höchstens 900 s** (die Grenzen von H9.3). | einer der Werte überschritten ist |
| H9b.2 | Es geht nichts verloren. | Weiter 100 von 100 Läufen mit allen 8 Kisten, 15 von 15 umgelagerten Kisten im Lager, 0 Doppelbelegungen, jede Aufgabe endet, jede Nachricht verweist auf einen Eintrag mit Grund, die 29 Bergungen gelöst. Die Zeit bis in den Nachbar-Stellplatz bleibt in den Grenzen (Median höchstens 180 s, längste höchstens 360 s). | eines davon bricht |
| H9b.3 | Der Vorrang verschiebt Arbeit, er erzeugt keine. | In den 7 betroffenen Läufen dauert es bis zum Ende im Median höchstens **30 s länger** als ohne Vorrang (bisher 695 s in C, 805 s in Abnahme). Nur diese 7 Läufe je Aufbau unterscheiden sich vom Stand nach Phase 9. | der Median um mehr als 30 s steigt oder ein anderer Lauf sich ändert |
| H9b.4 | Die Gründe im Logbuch stimmen weiter. | Jede Zuteilung einer umgelagerten Kiste nennt den Vorrang als Grund. Der Prüfer aus H2.4 findet weiter höchstens 1 % Abweichungen (der gewählte Roboter war unter den Kandidaten der schnellste). | ein Grund fehlt oder mehr als 1 % abweichen |

Meine Erwartung zu H9b.1, ohne Bestehen oder Durchfallen: Median im Abnahme-Aufbau zwischen 320 und 400 s.
Überschlag: 109 s bis in den Nachbar-Stellplatz, im Mittel rund 80 s bis ein Roboter frei wird, rund 150 s
für Anfahrt, Aufnehmen, Fahrt ins Lager und Abstellen.

## Was dagegen spricht (vorab benannt)

- **Andere Kisten kommen später.** Der Vorrang nimmt den übrigen Aufgaben einen Roboter weg. Für den Lauf als
  Ganzes sollte das gleichgültig sein (H9b.3); für einzelne Kisten nicht.
- **15 Kisten in 7 Läufen sind wenig.** Ein Median über 15 Werte kann schon durch zwei Fälle kippen.
- Die Regel hilft nur dort, wo Roboter knapp sind. Im Aufbau C war die Grenze schon ohne sie eingehalten.
