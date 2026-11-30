# Phase 10 – Echte Roboter-Sprache: Ergebnis

- Datum: 2026-11-30
- Vorab-Festlegung: [phase-10-vorab.md](phase-10-vorab.md) (Commit `179d515`, vor Umsetzung und vor dem ersten
  Anschließen der Gegenstelle)
- Gemessen in einer Linux-Cloud-Umgebung (4 CPU-Kerne), Python 3.12, Node 22, Mosquitto 2.0.18,
  `vda-5050-lib` 1.8.0
- Nachprüfen: `uv run pytest tests/test_fremder_roboter.py tests/test_mqtt.py tests/test_phase10_acceptance.py`

## Kurzfassung

**Alle sieben Hypothesen sind bestätigt. Ein fremder Roboter bekommt von Tally über einen echten
MQTT-Vermittler eine Aufgabe und erledigt sie.**

Der Roboter stammt aus der offenen Bibliothek `vda-5050-lib` (Siemens AG / coaty), hat mit Tally nichts zu tun
und prüft Tallys Aufträge mit eigenen Regeln. Er nimmt den Auftrag "K1 von H2-A ins Lager" an, fährt, nimmt
auf, stellt ab; Tally bucht die Aufgabe als erledigt (in meinem Lauf nach 56 s bei 4 m/s, kein Eingriff von
Hand). Wird er mitten
im Auftrag hart beendet, schreibt Tally den Ausfall ins Logbuch.

**Was das wert ist und was nicht:**

- Es ist der erste Beleg, dass Tallys Nachrichten von einer zweiten, unabhängigen Umsetzung von VDA 5050
  verstanden werden. Bisher sprach Tally nur mit sich selbst.
- **Es ist kein echter Roboter.** Die Gegenstelle ist ein simulierter Roboter aus fremder Hand.
- **Beim ersten Versuch hat er Tallys Auftrag abgelehnt.** Wie vorhergesagt gab es Unverträglichkeiten, die
  erst beim Anschließen sichtbar wurden; sie stehen unten. Bei einem echten Hersteller-Roboter ist mit mehr
  davon zu rechnen, nicht mit weniger.

## Was aufgebaut wurde

```
Tally (Einsatzleiter) ──▶ Brücke ──▶ MQTT-Client ──▶ Mosquitto ◀──▶ fremder Roboter (vda-5050-lib)
   unverändert            neu        neu, eigener      echter          fremd, eigener Prozess
                                     Code, keine       Vermittler
                                     Abhängigkeit
```

- **MQTT-Client** (`src/tally/mqtt/client.py`): MQTT 3.1.1 nur mit der Standardbibliothek. Verbinden,
  Abonnieren mit Platzhaltern, Senden in Zustellstufe 0 und 1, "aufbewahren", letzter Wille, Lebenszeichen.
- **Brücke** (`src/tally/mqtt/bruecke.py`): trägt Aufträge und Sofort-Aktionen hinaus, Zustände, Positionen und
  Verbindungsmeldungen herein. Der Einsatzleiter merkt keinen Unterschied.
- **Beschreibung eines fremden Roboters** (`src/tally/fremd.py`): Kennung, Standort, Fähigkeit und ein
  *Profil* mit dem, was sein Hersteller über die Norm hinaus verlangt.
- **Gegenstelle** (`gegenstelle/`): ein Startprogramm von 59 Zeilen für den simulierten Roboter der Bibliothek
  (vorab hatte ich rund 40 geschätzt). Es stellt nur ein, wie er heißt, wo er steht und wo der Vermittler läuft.

```bash
uv run tally fremd --roboter Gegenstelle/agv-1 --start P1 --kiste K1 --nach Lager
```

```bash
uv run tally serve --wiedergabe --fremd Gegenstelle/agv-1
```

Der zweite Befehl zeigt den fremden Roboter auf dem Bildschirm. Vorher müssen Mosquitto und die Gegenstelle
laufen; siehe "Selbst ausprobieren" unten.

## Ergebnis je Hypothese

| Nr. | Kriterium | Gemessen | Urteil |
|---|---|---|---|
| H10.0 | Ohne fremden Roboter derselbe Fingerabdruck wie nach Phase 9, alle 100 Läufe beider Aufbauten | 100 von 100 und 100 von 100 identisch | bestätigt |
| H10.1 | Über Mosquitto: ein fremdes MQTT-Programm empfängt Tallys Auftrag; Tally empfängt Zustand und Verbindung der Gegenstelle | `mosquitto_sub` (weder Tally noch Roboter) schreibt 2 Aufträge von Tally mit; Tally empfängt Zustände, Positionen und die Verbindungsmeldung; kein Sendefehler | bestätigt |
| H10.2 | Der fremde Roboter nimmt "K1 von H2-A ins Lager" an, fährt, meldet "aufnehmen" und "abstellen" als erledigt; Tally bucht erledigt, K1 im Lager, Zuteilung mit Grund; ohne Eingriff, binnen 180 s | angenommen (`orderId` A0001, keine Fehler), letzter Wegpunkt L-A, beide Aktionen FINISHED; "T1 erledigt: Fremd 1 hat K1 in L-A abgestellt"; 56 s | bestätigt |
| H10.3 a | Jede Nachricht von Tally besteht die offiziellen Schemas 3.0.0 und wird von der fremden Bibliothek angenommen | 2 von 2 Aufträgen schema-gültig und angenommen | bestätigt |
| H10.3 b | Jede Nachricht der Gegenstelle besteht die offiziellen Schemas 3.0.0, und Tally kann sie lesen | alle `state`-, `connection`- und `visualization`-Nachrichten schema-gültig; 0 nicht lesbar | bestätigt |
| H10.4 | Gegenstelle mitten im Auftrag hart beendet: Tally schreibt binnen 30 s den Ausfall, die Aufgabe hängt nicht | "Fremd 1 gilt als ausgefallen, weil die Verbindung zu ihm abgebrochen ist." innerhalb der 30 s; der Vermittler verschickte den letzten Willen `CONNECTION_BROKEN`; Aufgabe nicht mehr "in Arbeit" | bestätigt |
| H10.5 | Laufzeit-Abhängigkeiten nur `pydantic` und `simclock`; Verbindungen nur zum eingestellten Vermittler und zum lokalen Sprachmodell (Voreinstellung `127.0.0.1`); alle bisherigen Tests grün | erfüllt | bestätigt |
| H10.6 | Der fremde Roboter steht mit Namen im Zustand für den Bildschirm, seine Position ändert sich und stammt aus MQTT | "Fremd 1" im Zustand, mehr als 10 verschiedene Positionen, darunter der Abholort | bestätigt |

H10.2 und H10.3 gelten für den Endstand. **Beim ersten Anschließen war H10.2 nicht erfüllt**; was dafür
geändert werden musste, steht im nächsten Abschnitt.

## Was beim Anschließen schiefging (vier Unverträglichkeiten)

Vorhergesagt war "mindestens eine". Es waren vier. Jede ist ein Beispiel dafür, was bei einem echten Roboter
wieder passieren wird.

| Nr. | Was geschah | Ursache | Was Tally jetzt tut |
|---|---|---|---|
| 1 | **Der Roboter lehnte den Auftrag ab** ("validationError: An edge doesn't have proper start and/or end nodes"). Tally versuchte es dreimal und meldete dann. | VDA 5050 3.0.0 hat Start- und Endpunkt einer Strecke gestrichen; das offizielle Schema führt die Felder nicht mehr. Die fremde Bibliothek verlangt sie in ihrem 3.0-Modus trotzdem (ein Überbleibsel aus Version 2). **Zwei Umsetzungen derselben Norm waren sich nicht einig.** | schickt die zwei Felder für diesen Roboter-Typ zusätzlich mit (per Profil; das Schema erlaubt Zusatzfelder) |
| 2 | Der Roboter hätte "aufnehmen" und "abstellen" abgelehnt. | Er verlangt eigene Angaben: `stationType` (beginnt mit "floor") und `loadType` ("EPAL"). Die Norm überlässt solche Angaben dem Hersteller. Das war vorab aus dem Lesen bekannt. | schickt sie per Profil mit |
| 3 | Tally hätte den Roboter nach 12 s Stille für ausgefallen erklärt. | Tallys eigene Roboter melden alle 5 s; die Norm erlaubt 30 s, und die Bibliothek nutzt das. | wartet bei fremden Robotern 45 s |
| 4 | Der Roboter kennt Tallys Karte nicht. | Tallys eigene Roboter haben die Karte eingebaut; ein fremder braucht die Lage jedes Wegpunkts im Auftrag. | schreibt bei fremden Robotern die Lage in jeden Wegpunkt |

Dazu ein Fehler in meinem eigenen Code: Beim Abonnieren hielt Tally eine Sperre, auf die der Empfang wartete
(gegenseitiges Blockieren). Behoben; ein Kommentar an der Stelle warnt davor.

Kleinere Beobachtungen:

- Der Roboter meldet seine Ladung unter einer selbst erfundenen Kennung (`RFID_…`), nicht als "K1". Welche
  Kiste er trägt, weiß Tally nur aus dem eigenen Bestand. Die Norm sieht dafür keine Abstimmung vor.
- Die Bibliothek nennt in ihrer Beschreibung nur die Versionen 1.1 bis 2.1. Dass sie 3.0 kennt, steht nur in
  ihrem Code. Ihr 3.0-Modus ist also womöglich selbst noch unfertig; Unverträglichkeit Nr. 1 spricht dafür.
- Tallys Zeitstempel stammen aus der simulierten Uhr (Jahr 2040). Die Brücke ersetzt sie auf dem Weg nach
  draußen durch die echte Zeit.

## Was fehlt, bis ein echter Hersteller-Roboter andocken kann

Geordnet nach meinem Urteil, wie sehr es einen ersten Versuch mit echter Hardware aufhält. "Aufwand" ist eine
grobe Schätzung für eine Person, kein Angebot.

### Muss vor dem ersten echten Roboter da sein

| Was fehlt | Warum es zählt | Aufwand |
|---|---|---|
| **Ältere Fassungen der Norm (2.0, 2.1)** | Tally spricht nur 3.0.0 (März 2026). Roboter, die heute im Betrieb stehen, sprechen ältere Fassungen; welche Hersteller 3.0.0 schon liefern, habe ich nicht geprüft. Themen, Feldnamen und Pflichtfelder unterscheiden sich. | 1 bis 2 Wochen je Fassung |
| **Verkehrsregelung** | Tally gibt jeden Auftrag sofort ganz frei und verlässt sich darauf, dass Roboter einander selbst ausweichen. Die Norm sieht vor, dass die Leitsteuerung Fahrwege stückweise freigibt (Base und Horizon) und so Zusammenstöße und Blockaden verhindert. Ohne das dürfen zwei fremde Roboter nicht gleichzeitig fahren, und fremde und Tallys simulierte Roboter auch nicht. | 4 bis 8 Wochen; der größte Brocken |
| **Selbstauskunft lesen (factsheet)** | Was ein Roboter kann, wie schnell er ist und welche Angaben er je Aktion verlangt, steht heute von Hand in einem Profil. Die Norm sieht dafür die Selbstauskunft vor. | 1 Woche |
| **Karte und Einmessen** | Tallys Karte ist erfunden. Für eine echte Halle braucht es deren Wegpunkte in den Koordinaten des Roboters, und der Roboter muss wissen, wo er steht. | je Halle Tage bis Wochen, mit dem Hersteller |
| **Verschlüsselung und Anmeldung am Vermittler** | Tallys MQTT-Client kann weder TLS noch Benutzername und Passwort. In einem Werksnetz ist beides üblich. | einige Tage |
| **Wiederverbinden** | Bricht die Verbindung zum Vermittler ab, verbindet Tally sich nicht neu. Für eine Probe von Minuten egal, im Betrieb nicht. | einige Tage |
| **Sicherheit von Menschen** | Seit Phase 7 schickt Tally Menschen auf die Fahrspur, ohne Roboter anzuhalten. Mit echten Robotern ist das ein Unfallrisiko und eine Haftungsfrage. | abhängig vom Sicherheitskonzept des Kunden |

### Braucht es für mehr als eine Vorführung

| Was fehlt | Warum es zählt |
|---|---|
| Aufträge ändern und verlängern (`orderUpdateId`) | Tally bricht ab und schickt neu. Echte Roboter erwarten, dass ein laufender Auftrag fortgeschrieben wird. |
| Fehlerstufen und Betriebsarten | Tally kennt "schwerer Fehler" und "Verbindung weg". Die Norm kennt WARNING, URGENT, CRITICAL, FATAL sowie Handbetrieb, Wartung, Not-Halt, Schutzfeld. Ein Roboter im Handbetrieb darf keinen Auftrag bekommen. |
| Laden | Der Ladestand wird gemeldet und angezeigt, aber nicht eingeplant. Ein echter Roboter bleibt irgendwann stehen. |
| Weitere Sofort-Aktionen | Tally sendet nur "Auftrag abbrechen". Pause, Weiterfahren, Laden beginnen und die Abfrage des Zustands fehlen. |
| Ladung abstimmen | Welche Kiste der Roboter trägt, weiß Tally nur aus dem eigenen Bestand (siehe oben). |
| Zonen und frei navigierende Roboter | Die wichtigste Neuerung von 3.0.0. Tally nutzt nur feste Wegpunkte. |
| Nachspielen | Eine Sitzung mit einem fremden Roboter läuft in echter Zeit und ist nicht bitgleich wiederholbar. Damit entfällt Tallys stärkstes Prüfwerkzeug genau dort, wo es am nötigsten wäre. |

### Was sich nur mit einem Hersteller klären lässt

- Ob dessen Roboter sich an die Norm hält, und wo nicht. Unverträglichkeit Nr. 1 zeigt, dass schon zwei
  offene Umsetzungen voneinander abweichen.
- Welche Aktionen und Angaben er verlangt.
- Wer für die Verkehrsregelung haftet.
- Abnahme und Prüfung: Für VDA 5050 gibt es keine Zertifizierung, die ich kenne; geprüft wird im Versuch.

## Einschränkungen dieser Phase

- **Ein Roboter, eine Aufgabe, eine Bibliothek.** Mehr ist nicht gezeigt. Insbesondere nicht: zwei fremde
  Roboter gleichzeitig, ein fremder Roboter zusammen mit Tallys simulierten, Aufgaben für Menschen neben einem
  fremden Roboter.
- **Die Gegenstelle ist freundlich.** Sie fährt geradeaus von Punkt zu Punkt, kennt keine Hindernisse und
  keine Störungen außer dem harten Abbruch, den der Test herbeiführt.
- **Der Test dreht den fremden Roboter auf 4 m/s**, damit er in einer Minute fertig ist. Bei 1,2 m/s (Test zu
  H10.4, Bildschirmfoto) verhält er sich gleich, nur langsamer.
- **Das Profil ist von Hand geschrieben** und passt genau zu dieser einen Bibliothek.
- **Mein MQTT-Client ist klein.** Er kann, was diese Probe braucht. Er ist nicht gegen andere Vermittler als
  Mosquitto 2.0.18 gelaufen und nicht unter Last.
- **Nicht unter Windows gelaufen.** Mosquitto und Node gibt es für Windows; ausprobiert habe ich es dort nicht.
- **Der Stand der Norm ist aus dem Netz nachgesehen**, nicht beim VDA erfragt.

## Selbst ausprobieren

Einmalig, mit Internet: [Mosquitto](https://mosquitto.org/download/) und [Node](https://nodejs.org) (ab
Version 22) installieren, dann

```bash
cd gegenstelle && npm ci
```

Danach ohne Internet, in drei Fenstern:

```bash
mosquitto -p 1883
```

```bash
cd gegenstelle && node fremder-roboter.cjs --knoten P1 --x 10.713 --y 32.572
```

```bash
uv run tally fremd --roboter Gegenstelle/agv-1 --name "Fremd 1"
```

Oder mit Bildschirm statt des letzten Befehls:

```bash
uv run tally serve --wiedergabe --fremd Gegenstelle/agv-1 --oeffnen
```

und dort `Bring Kiste K3 ins Lager.` eingeben.

## Was diese Phase nicht zeigt

- Einen echten Roboter eines Herstellers.
- Mischbetrieb, mehrere fremde Roboter, ältere Fassungen der Norm.
- Ob jemand dafür zahlt.
