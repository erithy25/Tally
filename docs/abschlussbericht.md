# Abschlussbericht nach Phase 10: Was ist Produkt, was fehlt bis zum ersten zahlenden Kunden?

- Datum: 2026-11-30
- Stand: Phasen 0 bis 10. Alles läuft offline und in Simulation, wie beauftragt.
- Quelle jeder Zahl: die Ergebnisberichte in [`docs/phasen/`](phasen/).

## Das Urteil in drei Sätzen

Tally ist eine **überzeugende Vorführung mit sauberem Unterbau**, noch kein Produkt, das jemand kaufen kann.
Der Kern ist belegt: Tally führt eine gemischte Flotte nach festen Regeln, erklärt jede Entscheidung, gibt
Menschen geführte Aufgaben und spricht eine offene Norm, die ein fremder Roboter versteht. Was fehlt, ist
weniger Code als **Wirklichkeit**: kein echter Roboter, kein echter Nutzer und kein Gespräch mit jemandem, der
das Problem hat, ist bisher belegt.

## Was heute belegt ist

| Fähigkeit | Beleg | Wie belastbar |
|---|---|---|
| Ziel in normaler Sprache wird zu Aufgaben, lokal und offline | 30 von 30 Test-Zielen richtig; rund 1 s je Ziel auf der RTX 3060 Ti (Phase 3, 6) | gemessen; ein Modell, 30 Sätze |
| Ausfall eines Roboters wird erkannt, Aufgaben werden neu vergeben | 100 von 100 Ausfällen erkannt, kein Fehlalarm (Phase 5) | gemessen, in Simulation |
| Jede Entscheidung steht mit Grund im Logbuch | 0 Lücken in 100 Läufen; unabhängiger Prüfer (Phase 2, 5) | gemessen |
| Menschen bekommen geführte Aufgaben statt Meldungen | 29 von 29 Bergungen und 15 von 15 Umlagerungen gelöst; **in 100 von 100 Läufen kommen alle 8 Kisten an** (Phase 7, 9) | gemessen, mit idealen simulierten Menschen |
| Bildschirm mit Karte, Aufgaben, Logbuch, Knöpfen | Browser-Test; Namen, Legende, Alltagswörter (Phase 4, 8) | technisch geprüft; **ob Fremde ihn verstehen, ist offen** |
| Ein fremder Roboter bekommt über MQTT und VDA 5050 eine Aufgabe | fremde offene Bibliothek, echter Vermittler (Phase 10) | gezeigt mit **einem simulierten** Roboter aus fremder Hand |
| Alles ist wiederholbar und nachspielbar | gleicher Startwert, gleicher Fingerabdruck; Sitzungen lassen sich bitgleich nachspielen | gemessen; gilt nicht für den Betrieb mit fremden Robotern |

## Was davon Produkt ist

| | Urteil | Begründung |
|---|---|---|
| **Einsatzleiter mit erklärendem Logbuch** | Produktkern | Das ist, was Tally von einer gewöhnlichen Leitsteuerung unterscheidet: Jede Zuteilung lässt sich nachrechnen. Reif für einen Versuch, nicht für den Betrieb. |
| **Geführte Aufgaben für Menschen** | Produktkern | Roboter und Menschen als ein Team zu führen ist die eigentliche Idee. In Simulation trägt sie; in echt ungeprüft. |
| **Zieleingabe in normaler Sprache** | Zugabe | Beeindruckt in der Vorführung. Ob ein Schichtleiter lieber tippt als klickt, weiß niemand. Kein Kaufgrund für sich. |
| **Offline** | Eigenschaft, kein Produkt | Wichtig, wenn der Kunde wirklich kein Netz hat. Sonst gleichgültig. |
| **VDA-5050-Anbindung** | Eintrittskarte | Ohne sie redet niemand mit Tally. Mit ihr ist Tally erst eine von mehreren Leitsteuerungen. |
| **Simulation und Nachspielen** | Werkzeug | Wertvoll für Entwicklung und Vertrieb, nicht das, wofür jemand zahlt. |

## Was fehlt, geordnet nach dem, was zuerst wehtut

### 1. Der Beleg, dass jemand das Problem hat

Das ist die größte Lücke, und sie ist keine technische.

- **Der Ausgangsmarkt ist eine Annahme.** Mars-Basis ist kein Markt. Für Minen, Schiffe und Bohrinseln ist
  nicht belegt, dass dort Flotten fahrender Roboter verschiedener Hersteller laufen, die VDA 5050 sprechen. Die
  Norm kommt aus der Automobil-Logistik, also aus Hallen mit gutem Netz. **Dort ist "offline" kein Argument.**
- **Wo Tallys Stärken zusammenkommen müssten:** gemischte Flotte, Menschen im selben Raum, schlechtes Netz, und
  ein Betreiber, der Entscheidungen nachvollziehen muss. Ob es diesen Kunden gibt, ist offen.
- **Kein Gespräch mit einem Betreiber, Integrator oder Hersteller ist belegt.** Solange das so ist, ist jede
  weitere Phase eine Wette.

### 2. Echte Hardware

| Was fehlt | Stand |
|---|---|
| Ein echter Roboter, der einen Auftrag von Tally ausführt | keiner; gezeigt ist ein simulierter aus fremder Hand |
| Ältere Fassungen der Norm (2.0, 2.1) | fehlen; damit fährt die Flotte, die heute im Betrieb steht |
| Verkehrsregelung (Fahrwege stückweise freigeben) | fehlt; ohne sie dürfen zwei echte Roboter nicht gleichzeitig fahren |
| Karte einer echten Halle, Einmessen | fehlt |
| Verschlüsselung, Anmeldung, Wiederverbinden | fehlen |

Einzelheiten und Aufwand: [Phase 10](phasen/phase-10-ergebnis.md).

### 3. Sicherheit von Menschen

Tally schickt Menschen auf die Fahrspur und hält dafür keinen Roboter an. In der Simulation kam in 4 von 100
Läufen ein fahrender Roboter näher als 2 m heran, einmal auf 0,3 m (Phase 7). **Bevor ein echter Mensch neben
einem echten Roboter eine Aufgabe von Tally bekommt, muss das gelöst sein**, technisch und mit Blick auf
Haftung. Das ist kein Feinschliff, sondern eine Bedingung.

### 4. Echte Nutzer

- **Der 2-Minuten-Test steht aus** (Phase 8). Bisher hat kein Mensch ohne Vorwissen den Bildschirm gesehen.
- Die simulierten Menschen antworten nach 3 bis 15 s und irren nie. Wie lange ein echter Mensch braucht, ob er
  den Satz versteht und ob er "geht nicht" drückt, ist unbekannt.
- Die Knöpfe sitzen am Leitstand. Ein Gerät je Mensch und eine Anmeldung gibt es nicht.

### 5. Betrieb

Start unter Windows ist ungeprüft; das Vorladen des Sprachmodells auf der Grafikkarte ebenso. Es gibt keine
Installation, keine Aktualisierung, keine Datensicherung, kein Handbuch, keine Fehlermeldung an den Hersteller,
keinen Betrieb über Tage. Das ist normal für diesen Stand und kein Vorwurf, aber es steht zwischen Vorführung
und Rechnung.

## Die unbequemen Fragen zum Geschäft

| Frage | Ehrliche Antwort heute |
|---|---|
| **Wer kauft?** | Unklar. Betreiber einer Halle kaufen Leitsteuerung meist mit den Robotern oder vom Integrator. Ein Neuling ohne Hardware und ohne Referenz hat es dort schwer. |
| **Gegen wen tritt Tally an?** | Gegen die Leitsteuerungen der Roboter-Hersteller und gegen herstellerneutrale Anbieter, die VDA 5050 seit Jahren im Betrieb haben; dazu gibt es offene Software. Ich habe den Wettbewerb nicht untersucht; das gehört vor die nächste Zeile Code. |
| **Was kann keiner so leicht nachbauen?** | Wenig. Feste Regeln, Logbuch und geführte Aufgaben sind gute Ideen, aber kein Schutz. Ein Schutz entstünde erst durch Kundenzugang, Betriebsdaten oder eine Nische, die Große nicht bedienen. |
| **Was kostet es, was bringt es?** | Kein Preis, keine Rechnung. Der Nutzen wäre zu beziffern als: weniger stehende Kisten, kürzere Stillstände nach einem Ausfall, weniger Zeit eines Menschen je Störung. Die Simulation liefert dafür Größenordnungen (130 s statt "bleibt liegen"), keine Zusagen. |
| **Ist "offline" ein Verkaufsargument?** | Nur beim richtigen Kunden. Dann aber ein starkes, weil die großen Anbieter in die andere Richtung bauen. |

## Wege zum ersten zahlenden Kunden

| Weg | Was es wäre | Dafür spricht | Dagegen spricht |
|---|---|---|---|
| **A: Pilot mit einem Integrator oder Hersteller** | Tally führt in dessen Versuchshalle einen echten Roboter; der Partner bringt Hardware und Kundenzugang | schnellster Weg zu echter Hardware; Partner kennt die Käufer | Partner braucht einen Grund; Tally hat ihm bisher nur eine Vorführung zu bieten |
| **B: Die Erklär- und Menschen-Schicht als Aufsatz** | Tally ersetzt keine Leitsteuerung, sondern setzt sich daneben: Logbuch mit Gründen, geführte Aufgaben bei Störungen | kein Kampf gegen etablierte Leitsteuerungen; kleinerer Einstieg; nutzt genau die zwei Produktkerne | braucht Zugang zu fremden Systemen; noch nicht gebaut |
| **C: Nische ohne Netz** | gezielt ein Betreiber mit Robotern und schlechtem Netz (Bergbau, Schiff, abgelegenes Lager) | hier zählt "offline" wirklich; wenig Wettbewerb | unklar, ob dort VDA-5050-Flotten fahren; lange Verkaufswege |
| **D: Forschung und Förderung** | Raumfahrt-nahe oder industrielle Forschungsprojekte | passt zur Herkunft der Idee; bezahlt Entwicklung | Fördergeld ist kein Kunde; lenkt vom Markt ab |

**Meine Empfehlung: B prüfen, über A hineinkommen.** Die zwei Dinge, die an Tally eigen sind (Gründe im
Logbuch, Menschen als Teil des Teams), sind nicht an eine eigene Leitsteuerung gebunden. Als Aufsatz muss
Tally die schwersten Brocken (Verkehrsregelung, alle Fassungen der Norm) nicht selbst lösen.

## Was ich als Nächstes tun würde, in dieser Reihenfolge

1. **Zehn Gespräche, bevor weiterer Code entsteht:** Betreiber, Integratoren, ein Roboter-Hersteller. Eine
   Frage: Was geschieht heute, wenn ein Roboter mit Ladung liegen bleibt, und was kostet das? Abbruchkriterium:
   Wenn niemand das Problem als teuer beschreibt, ist die Produktidee zu ändern, nicht zu verfeinern.
2. **Den 2-Minuten-Test machen** und `Tally starten.bat` unter Windows ausprobieren. Beides kostet eine Stunde
   und schließt zwei offene Punkte.
3. **Wettbewerb ansehen**, gezielt auf die Frage: Welche Leitsteuerung erklärt ihre Entscheidungen und führt
   Menschen?
4. **Einen echten Roboter anschließen**, über einen Partner aus Schritt 1. Vorher: eine ältere Fassung der Norm
   und Verschlüsselung nachziehen.
5. **Sicherheit von Menschen lösen**, bevor ein Mensch neben einem echten Roboter eine Aufgabe bekommt.

## Offene Punkte aus den Phasen

| Punkt | Phase | Wer kann ihn schließen |
|---|---|---|
| Versteht ein Fremder den Bildschirm in 2 Minuten? (H8.8) | 8 | du, mit einer Testperson |
| Läuft `Tally starten.bat` unter Windows? | 8 | du, per Doppelklick |
| Lädt das echte Ollama das Modell beim Start und hält es geladen? | 8 | du, rund 8 Minuten (Anleitung im Bericht) |
| Umgelagerte Kiste im Abnahme-Aufbau im Median nach 468 s im Lager statt höchstens 420 s (H9.3) | 9 | nachgebessert in Phase 9b (Vorrang, jetzt 353 s); H9.3 bleibt für Phase 9 als verfehlt stehen |
| Menschen auf der Fahrspur ohne Schutz | 7 | Verkehrsregelung oder Sperrung; nicht gebaut |
| Vermeidbare Eingriffe bleiben bei 4 von 100 | 9 | zweite Andock-Stelle je Stellplatz; nicht gebaut |
| Neuvergabe binnen 2 s (H2.2) und gleiche Modell-Antwort bei Wiederholung (H3.4) | 2, 3 | bleiben verfehlt, wie dokumentiert |
