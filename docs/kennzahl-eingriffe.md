# Kennzahl "Eingriffe durch Menschen": nötig oder vermeidbar

Festgelegt am 2026-11-29, **bevor** die 55 Läufe aus Phase 2b nach dieser Regel einsortiert wurden.

Offenlegung: Die Verteilung der Ursachen war zu diesem Zeitpunkt bereits bekannt (Phase-2b-Bericht). Die Regel
konnte also nicht blind entstehen. Als Anker dienen deshalb zwei Vorgaben des Auftraggebers: "Ladung auf totem
Roboter" ist **nötig**, "blockierter Abholort" ist **vermeidbar**.

## Wozu

"In 55 von 100 Läufen muss ein Mensch eingreifen" wirft zwei verschiedene Dinge zusammen: Eingriffe, die keine
Software der Welt verhindern kann, und Eingriffe, die an Aufbau oder Entscheidungen liegen. Nur die zweite Sorte
ist ein Arbeitsauftrag.

## Regel je Meldung

Eine Meldung ist **nötig**, wenn im Moment der Meldung ein körperlicher Zustand vorliegt, den nur ein Mensch
beheben kann, und zwar unabhängig davon, wie die Flotte zusammengesetzt ist, wie die Anlage gebaut ist und wie
der Einsatzleiter entscheidet.

Alle anderen Meldungen sind **vermeidbar**. Zu jeder vermeidbaren Meldung wird festgehalten, **wodurch** sie
vermeidbar wäre:

| Wodurch vermeidbar | Bedeutung |
|---|---|
| Testaufbau | Die Zusammensetzung der Flotte im Test ist die Ursache (zum Beispiel eine Fähigkeit nur einmal vorhanden). Keine Schwäche des Einsatzleiters. |
| Anlage | Der Bau der Anlage ist die Ursache (Wege, Stellplätze, Verteilung der Ware). |
| Einsatzleiter | Eine andere Entscheidung des Einsatzleiters hätte die Meldung verhindert. |

## Zuordnung der bekannten Ursachen

Jede Meldung trägt ab jetzt einen festen Ursachen-Schlüssel. Die Zuordnung ist eine Tabelle im Code
(`src/tally/dispatch/eingriff.py`), kein Ermessen im Einzelfall.

| Ursachen-Schlüssel | Bedeutung | Einstufung | Wodurch vermeidbar | Begründung |
|---|---|---|---|---|
| `ladung_auf_ausgefallenem_roboter` | Die Ladung liegt auf einem ausgefallenen Roboter | **nötig** | – | Kein Roboter kann einem anderen die Ladung abnehmen. Vorgabe des Auftraggebers. |
| `keine_faehigkeit` | Kein einsatzfähiger Roboter mit der nötigen Fähigkeit mehr da | vermeidbar | Testaufbau | Die Fähigkeit war in der Flotte nur einmal vorhanden. |
| `abholort_gesperrt` | Der ausgefallene Roboter liegt im Abholort selbst | vermeidbar | Anlage | Größere Stellplätze oder verteilte Ware würden es verhindern. Vorgabe des Auftraggebers. |
| `kein_weg` | Kein freier Weg zum Abholort, zum Abstellplatz oder in die Zone | vermeidbar | Anlage | Mehr Zufahrten verhindern es (in Phase 2b gezeigt). |
| `kein_parkplatz` | Ein Roboter erreicht keinen Parkplatz mehr | vermeidbar | Anlage | Wie `kein_weg`. |
| `aktion_fehlgeschlagen` | Ein Roboter konnte eine Aktion nicht ausführen (zum Beispiel Kiste nicht gefunden) | vermeidbar | Einsatzleiter | Der Einsatzleiter hatte ein falsches Bild vom Bestand. |
| `auftrag_abgelehnt` | Roboter haben den Auftrag mehrfach abgelehnt | vermeidbar | Einsatzleiter | Der Einsatzleiter hat einen unausführbaren Auftrag geschickt. |

Taucht ein Schlüssel auf, der hier nicht steht, gilt die Meldung als **ungeklärt**. Ungeklärte Meldungen
werden getrennt gezählt; die Abnahmetests verlangen, dass es keine gibt.

## Regel je Lauf

- **Eingriff nötig:** Der Lauf hat mindestens eine nötige Meldung.
- **Eingriff vermeidbar:** Der Lauf hat mindestens eine Meldung, und keine davon ist nötig.
- **Kein Eingriff:** Der Lauf hat keine Meldung.

Jeder Lauf fällt in genau eine der drei Gruppen. Ein Lauf mit einer nötigen und einer vermeidbaren Meldung
zählt als "nötig", weil der Mensch ohnehin kommen muss.

## Grenzen der Regel

- "Nötig" heißt nicht "hinnehmbar". Ein geführter Bergungsauftrag für einen Menschen wäre besser als eine
  bloße Meldung; das ändert die Einstufung nicht.
- Die Einstufung "vermeidbar durch Anlage" für den blockierten Abholort ist eine Setzung. Man kann vertreten,
  dass ein Roboter, der in einem Stellplatz stirbt, immer einen Menschen braucht. Dann wären diese Läufe
  "nötig". Die Kennzahlen werden deshalb immer mit der Aufschlüsselung nach Ursache berichtet.

## Nachtrag vom 2026-11-30: geführte Aufgaben für Menschen (Phase 7)

Festgelegt **vor** der ersten Messung mit Aufgaben für Menschen. An den Einstufungen oben ändert sich nichts.

- **Eine geführte Aufgabe bleibt ein Eingriff.** Bekommt ein Mensch statt einer bloßen Meldung eine geführte
  Aufgabe, zählt der Lauf weiter nach der Ursache, die sie ausgelöst hat. "Ladung auf ausgefallenem Roboter"
  bleibt also **nötig**, auch wenn der Mensch die Kiste in zwei Minuten ins Lager trägt.
- **Neu wird zusätzlich berichtet,** was aus einem Eingriff wurde: *geführt* (ein bestimmter Mensch bekam eine
  Aufgabe mit Anleitung) und *gelöst* (das Ziel der Aufgabe ist laut Simulation erreicht). Das sind
  Zusatzangaben, keine neue Einstufung.
- **Zwei neue Ursachen-Schlüssel** für Meldungen an den Leitstand:

| Ursachen-Schlüssel | Bedeutung | Einstufung | Wodurch vermeidbar | Begründung |
|---|---|---|---|---|
| `kein_mensch_uebernimmt` | Alle Menschen haben die Aufgabe abgelehnt oder nicht reagiert | **nötig** | – | Der körperliche Zustand (Ladung auf totem Roboter) besteht weiter; es braucht weiterhin einen Menschen. |
| `bergung_ueberfaellig` | Ein Mensch hat angenommen, aber nicht rechtzeitig "erledigt" gemeldet | **nötig** | – | Wie oben; der Leitstand muss nachsehen. |

Für die Regel je Lauf zählen geführte Aufgaben wie Meldungen mit der Ursache, die sie ausgelöst hat.

## Nachtrag vom 2026-11-30: Umlagern durch Menschen (Phase 9)

Festgelegt **vor** der ersten Messung mit Umlagern. An den Einstufungen oben ändert sich nichts.

- **Auch das Umlagern bleibt ein Eingriff.** Trägt ein Mensch eine Kiste aus einem blockierten Abholort in den
  Nachbar-Stellplatz, zählt der Lauf weiter mit der Ursache `abholort_gesperrt`, also **vermeidbar durch die
  Anlage**. Die Software macht aus der bloßen Meldung eine geführte, gelöste Aufgabe; vermieden wäre der
  Eingriff erst mit einer anderen Halle (zum Beispiel einer zweiten Andock-Stelle je Stellplatz).
- **Kein neuer Ursachen-Schlüssel.** Übernimmt kein Mensch das Umlagern oder wird es nicht fertig, geht die
  Meldung an den Leitstand mit derselben Ursache `abholort_gesperrt`.
