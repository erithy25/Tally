# Phase 1 – Welt: Vorab-Festlegung

Geschrieben und committet **vor** der Umsetzung. Änderungen nur als datierter Nachtrag am Ende.

- Datum: 2026-11-29
- Baut auf: Phase 0 (`simclock`, Commit `416ad72`)

## Worum es geht

Eine simulierte Anlage ("Basis Alpha") mit **5 Robotern von 3 erfundenen Herstellern und 2 Menschen** auf einer
Karte. Die Roboter sprechen ausschließlich über Nachrichten, die sich an **VDA 5050 Version 3.0.0** orientieren.
VDA 5050 ist der offene Standard dafür, wie eine Leitsteuerung mit fahrenden Robotern verschiedener Marken
redet: Die Leitsteuerung schickt einen *Auftrag* (`order`), der Roboter meldet laufend seinen *Zustand* (`state`).

Es gibt in dieser Phase **noch keinen Einsatzleiter**. Ein einfacher Zufallsfahrer schickt die Roboter umher,
damit Bewegung, Nachrichten und Ausfälle prüfbar sind.

## Geprüfter Stand von VDA 5050 (am 2026-11-29 selbst nachgesehen)

- Aktuell ist **Version 3.0.0**, veröffentlicht im März 2026 (Quelle: Pressemitteilungen von VDA und VDMA,
  GitHub-Repository `VDA5050/VDA5050`, Tag `3.0.0`). Lizenz der Spezifikation und Schemas: MIT.
- Gegenüber 2.x unter anderem neu oder umbenannt: `powerSupply` (früher `batteryState`), `mobileRobotPosition`
  (früher `agvPosition`), `instantActionStates`, Verbindungszustand `CONNECTION_BROKEN` und `HIBERNATING`,
  Fehlerstufen `WARNING`/`URGENT`/`CRITICAL`/`FATAL`, Zonen und geplante Pfade für frei navigierende Roboter.
- Themen-Namen: `vda5050/v3/<Hersteller>/<Seriennummer>/<Thema>`. Zustand mindestens alle 30 s.
- **Nebenbefund:** Im Tag `3.0.0` sind drei offizielle Schema-Dateien (`order`, `factsheet`, `visualization`)
  kein gültiges JSON (überzähliges Komma). Im Hauptzweig ist das behoben. Tally übernimmt die Dateien des Tags
  unverändert und entfernt das Komma beim Laden.

## Was umgesetzt wird und was nicht

| Teil von VDA 5050 | In Phase 1 |
|---|---|
| Nachrichten `order`, `state`, `connection`, `instantActions`, `visualization` mit allen Pflichtfeldern | ja |
| Themen-Namen, `headerId` je Thema, Zeitstempel im vorgeschriebenen Format | ja |
| "Letzter Wille": Fällt ein Roboter stumm aus, meldet der Vermittler `CONNECTION_BROKEN` | ja, nachgebildet |
| Aktionen `pick`, `drop` (Standard), `inspect` (eigene), Sofort-Aktion `cancelOrder` | ja |
| Echter MQTT-Vermittler | **nein**: Nachrichten laufen über einen eingebauten Vermittler mit denselben Themen. MQTT ist für Hardware nötig, nicht für die Simulation. |
| `factsheet` (Selbstauskunft des Roboters) | **nein**: Fähigkeiten stehen in einer Flotten-Liste |
| Stufenweise Freigabe (Base/Horizon), Zonen, Korridore, Trajektorien | **nein**: Aufträge sind immer voll freigegeben |
| Menschen | kommen im Standard nicht vor; eigenes Thema `tally/v1/human/<id>/state` |

Tally ist damit **an VDA 5050 angelehnt, nicht konform oder zertifiziert**.

## Verkehrsregel (bewusst einfach)

Jeder Knoten der Fahrwege fasst genau ein Fahrzeug. Ein Roboter fährt erst los, wenn der nächste Knoten frei
ist ("Abstand halten", wie ein Sensor am Fahrzeug). Die Fahrwege sind Einbahnstraßen in zwei Spuren, damit sich
Roboter nie frontal begegnen. Menschen laufen auf eigenen Fußwegen und teilen sich mit Robotern nur die
Stellplätze in den Hallen; ein Stellplatz fasst ein Fahrzeug **oder** einen Menschen.

## Hypothesen und Erfolgskriterien

| Nr. | Hypothese | Erfolgskriterium (messbar) | Gilt als widerlegt, wenn |
|---|---|---|---|
| H1.1 | Die Welt ist reproduzierbar. | Gleicher Startwert: 3 Läufe in getrennten Prozessen über 600 simulierte Sekunden (5 Roboter, 2 Menschen, 1 Ausfall) liefern denselben SHA-256 über das vollständige Ereignisprotokoll, auch bei verschiedenen `PYTHONHASHSEED`. Zwei verschiedene Startwerte liefern verschiedene Protokolle. | ein Fingerabdruck abweicht |
| H1.2 | Es gibt nie zwei auf demselben Platz. | Über 100 Startwerte je 600 s: Ein unabhängiger Prüfer rechnet aus dem Ereignisprotokoll nach, dass kein exklusiver Knoten je doppelt belegt ist (Roboter/Roboter und Roboter/Mensch). 0 Verstöße. | 1 Verstoß |
| H1.3 | Die Nachrichten passen zum Standard. | 100 % aller in einem 600-s-Lauf gesendeten `order`-, `state`-, `connection`-, `instantActions`- und `visualization`-Nachrichten bestehen die offiziellen JSON-Schemas der Version 3.0.0. | eine Nachricht durchfällt |
| H1.4 | Ein Ausfall ist von außen erkennbar. | Stummer Ausfall: `CONNECTION_BROKEN` erscheint spätestens 8 s (simuliert) nach dem Ausfall. Gemeldeter Ausfall: ein Zustand mit Fehlerstufe `FATAL` erscheint spätestens 1 s danach. Geprüft über 100 Startwerte. | ein Ausfall später oder gar nicht sichtbar wird |
| H1.5 | Alle bewegen sich wirklich. | Im Standardlauf (600 s, ohne Ausfall) legt jeder der 5 Roboter und jeder der 2 Menschen mindestens 50 m zurück. | einer steht |
| H1.6 | Die Simulation ist schnell genug für Massentests. | 600 simulierte Sekunden der vollen Szene laufen auf dieser Maschine in unter 5 s echter Zeit. | länger |

## Bewusst offen gelassen

- **Lebendigkeit** (kommt jeder irgendwann an?) ist ausdrücklich kein Kriterium dieser Phase. Ohne Einsatzleiter
  staut es sich hinter einem ausgefallenen Roboter. Das zu lösen ist Aufgabe von Phase 2.
- Akku: Der Ladestand sinkt mit der Strecke, Laden ist nicht umgesetzt.
- Funkstörungen: Nachrichten haben eine feste Laufzeit von 20 ms. Das Störmodell aus Kortyn kommt nach dem MVP.
