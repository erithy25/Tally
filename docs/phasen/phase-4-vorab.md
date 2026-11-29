# Phase 4 – Bildschirm: Vorab-Festlegung

Geschrieben und committet **vor** der Umsetzung. Änderungen nur als datierter Nachtrag am Ende.

- Datum: 2026-11-29
- Baut auf: Phase 3 (Ziele in normaler Sprache, Erlaubnis-Abfrage)

## Worum es geht

Ein Bildschirm im Browser, der auf demselben Rechner läuft wie der Einsatzleiter:

1. **Karte:** zeigt live, wo jeder Roboter und Mensch ist und was er tut.
2. **Aufgabenliste:** Eingabefeld für ein Ziel in normaler Sprache, darunter die Aufgaben mit Stand und Roboter.
3. **Logbuch:** jede Entscheidung als Satz mit Grund.
4. **Erlaubnis:** offene Anfragen mit den Knöpfen "Erlauben" und "Verweigern".

Zum Vorführen kommen dazu: ein Knopf, der einen Roboter ausfallen lässt, und eine Tempo-Wahl.

## Technik (festgelegt)

- **Server:** ein kleines Programm in Python, nur mit der Standardbibliothek (kein Web-Framework). Es lässt die
  Simulation in Echtzeit laufen (mit wählbarem Tempo) und beantwortet Anfragen des Bildschirms.
- **Bildschirm:** React mit TypeScript (strikt), gebaut mit Vite. Die fertigen Dateien liegen im Repo, damit
  auf dem Zielrechner kein Node nötig ist. Keine Schriftarten, Bilder oder Skripte aus dem Internet.
- **Der Bildschirm zeigt die Sicht des Einsatzleiters**, nicht die Wahrheit der Simulation. Er bekommt genau
  die Daten, die der Einsatzleiter aus Nachrichten kennt.
- **Aufzeichnung:** Jede Eingabe von außen (Ziel samt Modell-Antwort, Erlaubnis, ausgelöster Ausfall) wird mit
  ihrer simulierten Zeit aufgezeichnet. Eine aufgezeichnete Sitzung lässt sich im Virtual-Time-Modus ohne
  Wartezeit und ohne Sprachmodell exakt nachspielen.

## Hypothesen und Erfolgskriterien

| Nr. | Hypothese | Erfolgskriterium (messbar) | Gilt als widerlegt, wenn |
|---|---|---|---|
| H4.1 | Der Bildschirm zeigt alles, was der Auftrag verlangt. | Ein automatischer Browser-Test (echter Browser, ohne Fenster) besteht: Die Karte zeigt 5 Roboter und 2 Menschen. Nach Eingabe von "Halle 2 bis heute Abend leer räumen" erscheinen 9 Aufgaben. Nach dem Auslösen eines Ausfalls erscheint ein Logbuch-Eintrag "Ausfall" mit "weil". Eine Erlaubnis-Anfrage erscheint und verschwindet nach "Erlauben". | ein Schritt des Tests scheitert |
| H4.2 | Der Bildschirm braucht kein Internet. | Während des gesamten Browser-Tests geht keine einzige Anfrage an eine andere Adresse als den eigenen Server. Zusätzlich: In den gebauten Dateien steht keine Internet-Adresse außer den Namensraum-Kennungen von SVG und XHTML. | eine Anfrage nach außen geht oder eine fremde Adresse in den Dateien steht |
| H4.3 | Eine Live-Sitzung ist nachspielbar. | Eine Sitzung mit einem Ziel in normaler Sprache, einem ausgelösten Ausfall und einer Erlaubnis wird aufgezeichnet. Das Nachspielen im Virtual-Time-Modus liefert denselben SHA-256 über Logbuch und Ereignisprotokoll wie die Live-Sitzung, in 3 getrennten Prozessen. | ein Fingerabdruck abweicht |
| H4.4 | Der Bildschirm bleibt flüssig. | Die Antwort auf die Zustandsabfrage (alle Roboter, Menschen, Aufgaben, 200 Logbuch-Einträge) wird im Mittel in unter 20 ms berechnet. | 20 ms oder mehr |
| H4.5 | Fehleingaben schaden nicht. | Unbekannte Adressen, kaputtes JSON, unbekannte Erlaubnis-Nummern und unbekannte Roboter führen zu einer Fehlerantwort mit Erklärung; der Server läuft weiter und der Zustand bleibt unverändert. | der Server abstürzt oder sich der Zustand ändert |

## Bewusst offen gelassen

- **Keine Anmeldung, keine Rollen.** Wer den Bildschirm öffnen kann, darf alles, auch Erlaubnis geben. Der
  Server horcht deshalb nur auf dem eigenen Rechner (`127.0.0.1`).
- **Abfrage im Halbsekundentakt** statt einer stehenden Verbindung. Das ist einfacher und reicht für eine
  Anlage dieser Größe.
- Der Browser-Test braucht einen installierten Browser. Wo keiner da ist (zum Beispiel in der automatischen
  Prüfung auf GitHub), wird er übersprungen und nicht als bestanden gezählt.
- Die Wartezeit auf das Sprachmodell (hier rund 17 s auf CPU) ist echte Zeit. Währenddessen läuft die
  Simulation weiter; das Ziel wird zu dem simulierten Zeitpunkt angenommen, an dem die Antwort eintrifft.
- Kein Entwurf für kleine Bildschirme.
