# Phase 10 – Echte Roboter-Sprache: Vorab-Festlegung

Geschrieben und committet **vor** der Umsetzung und vor dem ersten Versuch, eine fremde Gegenstelle
anzuschließen. Änderungen nur als datierter Nachtrag am Ende.

- Datum: 2026-11-30
- Baut auf: Phase 9, Stand Commit `f14cce6`
- Anlass: Tallys Roboter sprechen seit Phase 1 Nachrichten nach VDA 5050, aber nur untereinander: über einen
  eingebauten Vermittler, in simulierter Zeit, und alle Roboter stammen aus Tallys eigenem Code. Ob ein
  **fremder** Roboter Tallys Aufträge versteht, ist nie geprüft worden.

## Begriffe, einfach

- **MQTT** ist der Postbote: Programme geben Nachrichten unter einem Betreff (Thema) ab, andere bekommen sie
  zugestellt. Der Postbote selbst heißt *Vermittler* (englisch Broker).
- **VDA 5050** legt fest, was in den Nachrichten steht und unter welchem Betreff sie laufen, damit eine
  Leitsteuerung Roboter verschiedener Hersteller führen kann.
- **Gegenstelle** heißt hier: ein Roboter-Programm, das nicht von Tally stammt.

## Geprüfter Stand der Norm (am 2026-11-30 selbst nachgesehen)

- Aktuell ist **VDA 5050 Version 3.0.0**. Das Dokument trägt "Version 3.0.0, März 2026"; der VDA hat die
  Veröffentlichung im April 2026 gemeldet. Ältere Fassungen werden laut VDA nicht mehr empfohlen und nicht
  weiterentwickelt. Eine neuere Fassung als 3.0.0 habe ich nicht gefunden.
- Tally baut seit Phase 1 auf 3.0.0 auf. Daran ändert sich nichts.
- **Was das für echte Roboter heißt, weiß ich nicht:** Welche Hersteller 3.0.0 schon ausliefern, habe ich
  nicht geprüft. Roboter, die schon im Betrieb stehen, sprechen ältere Fassungen (1.1 bis 2.1).

## Gewählte Bausteine (festgelegt)

| Baustein | Wahl | Warum |
|---|---|---|
| MQTT-Vermittler | **Eclipse Mosquitto** (hier Version 2.0.18), lokal auf `127.0.0.1` | freie, verbreitete Referenz; läuft unter Linux und Windows; kostet nichts |
| Fremde Gegenstelle | **`vda-5050-lib` 1.8.0** (Siemens AG / coaty, MIT-Lizenz, zuletzt geändert am 23.11.2026): ihr simulierter Roboter (`VirtualAgvAdapter` mit `AgvController`) | unabhängig von Tally entstanden; kennt VDA 5050 in 1.1, 2.0, 2.1 und 3.0; prüft eingehende Aufträge mit eigenen Prüfregeln; fährt und führt Aktionen selbst aus |
| Tallys MQTT-Anschluss | eigener kleiner Client nur mit der Standardbibliothek (MQTT 3.1.1) | keine neue Abhängigkeit; Tally bleibt bei `pydantic` und `simclock` |

Was an der Gegenstelle von mir stammt, ist nur das Startprogramm von rund 40 Zeilen: Es sagt der Bibliothek,
wie der Roboter heißt, wo er steht und wo der Vermittler läuft. Fahren, Aufträge prüfen, Aktionen ausführen
und Zustände melden macht die Bibliothek.

## Was umgesetzt wird

1. **MQTT-Client** in Tally: verbinden, abonnieren, senden, Lebenszeichen.
2. **Brücke:** Für einen fremden Roboter gehen Tallys Aufträge und Sofort-Aktionen über den echten Vermittler
   hinaus; seine Zustände, Positionen und Verbindungsmeldungen kommen darüber herein. Der Einsatzleiter selbst
   bleibt unverändert; er merkt nicht, ob ein Roboter simuliert ist oder fremd.
3. **Was ein fremder Roboter zusätzlich braucht:** die Lage jedes Wegpunkts im Auftrag (er kennt Tallys Karte
   nicht) und die Angaben, die sein Hersteller für "aufnehmen" und "abstellen" verlangt. Beides ist je Roboter
   einstellbar; Tallys eigene Roboter bekommen es nicht, damit ihre Läufe bitgleich bleiben.
4. **Probe:** `tally fremd` verbindet sich mit dem Vermittler, gibt dem fremden Roboter eine Transportaufgabe
   und zeigt das Logbuch. `tally serve --fremd …` zeigt denselben Roboter auf dem Bildschirm.

In dieser Betriebsart läuft Tally in echter Zeit (Tempo 1), ohne simulierte Roboter und ohne Menschen.

## Hypothesen und Erfolgskriterien

| Nr. | Hypothese | Erfolgskriterium (messbar) | Gilt als widerlegt, wenn |
|---|---|---|---|
| H10.0 | Der Umbau verändert die Simulation nicht. | Ohne fremden Roboter liefern alle 100 Läufe beider Aufbauten denselben Fingerabdruck wie nach Phase 9 (`tests/data/phase10_stand_phase9_fingerabdruecke.json`). | ein Fingerabdruck abweicht |
| H10.1 | Tally spricht MQTT mit einem echten Vermittler. | Über Mosquitto: Ein fremdes MQTT-Programm empfängt Tallys Auftrag unter `vda5050/v3/<Hersteller>/<Seriennummer>/order`; Tally empfängt, was die Gegenstelle unter `…/state` und `…/connection` sendet. Tallys Client beherrscht Verbinden, Abonnieren mit Platzhaltern, Senden (Zustellstufe 0 und 1, mit und ohne "aufbewahren"), Lebenszeichen und den letzten Willen. | eine Richtung nicht ankommt oder der Vermittler Tallys Client abweist |
| H10.2 | **Ein fremder Roboter bekommt von Tally eine Aufgabe und erledigt sie.** | Der Roboter der `vda-5050-lib` (VDA 5050 3.0.0) nimmt Tallys Auftrag "K1 von H2-A ins Lager" an (seine `orderId` im Zustand, kein Fehler mit Bezug auf den Auftrag), fährt die Wegpunkte ab, meldet "aufnehmen" und "abstellen" als erledigt. Tally bucht die Aufgabe als erledigt, K1 steht laut Bestand im Lager, das Logbuch nennt die Zuteilung mit Grund. Ohne Eingriff von Hand, binnen 180 s. | der Auftrag abgelehnt wird, der Roboter nicht ankommt, eine Aktion scheitert oder Tally das Ende nicht bemerkt |
| H10.3 | Beide Seiten halten das Format der Norm ein. | (a) Jede Nachricht, die Tally in der Probe sendet, besteht die offiziellen Schemas 3.0.0 **und** wird von den Prüfregeln der fremden Bibliothek angenommen. (b) Jede Nachricht der Gegenstelle (`state`, `connection`, `visualization`) besteht die offiziellen Schemas 3.0.0, die Tally mitführt, und Tally kann sie lesen. Gezählt wird beides. | eine Nachricht durchfällt oder nicht gelesen werden kann |
| H10.4 | Tally merkt, wenn der fremde Roboter ausfällt. | Die Gegenstelle wird mitten im Auftrag hart beendet. Der Vermittler verschickt ihren letzten Willen; Tally schreibt binnen 30 s "… gilt als ausgefallen, weil die Verbindung zu ihm abgebrochen ist" ins Logbuch, und die Aufgabe endet nicht als "in Arbeit". | kein Eintrag binnen 30 s oder die Aufgabe hängt |
| H10.5 | Tally bleibt offline und schlank. | Laufzeit-Abhängigkeiten weiter nur `pydantic` und `simclock`. Tally öffnet nur Verbindungen zum eingestellten Vermittler und zum lokalen Sprachmodell, beide in der Voreinstellung `127.0.0.1`. Alle bisherigen Tests bleiben grün. | eine neue Abhängigkeit, eine andere Adresse oder ein roter Test |
| H10.6 | Der fremde Roboter ist auf dem Bildschirm zu sehen. | Im Zustand für den Bildschirm steht der fremde Roboter mit Namen; seine Position ändert sich während der Fahrt und stammt aus seinen MQTT-Meldungen. | er fehlt oder steht still |

**H10.2 und H10.3 sind echte Vorhersagen, keine Formsache.** Ich habe die fremde Bibliothek vorab nur gelesen,
nicht ausprobiert. Bekannt ist aus dem Lesen: Ihr Roboter verlangt für "aufnehmen" und "abstellen" die Angaben
`stationType` (beginnt mit "floor") und `loadType` ("EPAL"); die schickt Tally bisher nicht. Ob Tallys
Aufträge sonst an ihren Prüfregeln scheitern und ob Tally ihre Zustandsmeldungen lesen kann, weiß ich nicht.

Meine Erwartung, ohne Bestehen oder Durchfallen: Es wird mindestens eine Unverträglichkeit geben, die erst
beim Anschließen sichtbar wird. Jede kommt in den Bericht, auch die behobenen.

## Abschluss dieser Phase

- Liste "Was fehlt, bis ein echter Hersteller-Roboter andocken kann", so vollständig, wie ich sie nach dem
  Anschließen der Gegenstelle geben kann, mit der ehrlichen Einschätzung je Punkt.
- Abschlussbericht: Was an Tally ist Produkt, was fehlt bis zu einem ersten zahlenden Kunden.

## Was diese Phase ausdrücklich nicht zeigt

- **Keinen echten Roboter.** Die Gegenstelle ist ein simulierter Roboter aus fremder Hand. Sie zeigt, dass
  Tallys Nachrichten von einer zweiten, unabhängigen Umsetzung der Norm verstanden werden. Mehr nicht.
- **Keinen Mischbetrieb.** Fremde und Tallys simulierte Roboter fahren nicht gemeinsam, weil der fremde
  Roboter Tallys simulierte Welt nicht sieht und Tally keine Fahrwege freigibt (siehe "was fehlt").
- Keine ältere Fassung der Norm (1.1, 2.0, 2.1), keine Verschlüsselung, keine Anmeldung am Vermittler.
- Die Probe läuft in echter Zeit und ist deshalb nicht bitgleich wiederholbar. Aufzeichnen und Nachspielen gibt
  es für sie nicht.
