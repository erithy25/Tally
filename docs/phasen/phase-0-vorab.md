# Phase 0 – Fundament: Vorab-Festlegung

Geschrieben und committet **vor** der Umsetzung. Nachträgliche Änderungen an diesem Dokument sind nur als
datierter Nachtrag am Ende erlaubt.

- Datum: 2026-11-29
- Kortyn-Stand, auf den sich alles bezieht: Branch `phase-5-publish`, Commit `a35cf7d7916eaa5216308f89a81f34907259106a`

## Worum es geht

Tally braucht eine **künstliche Uhr** (Fachbegriff: *Discrete-Event-Simulation*): Die Uhr wartet keine echten
Sekunden, sondern springt von Ereignis zu Ereignis. Dadurch läuft ein Tag Simulation in Sekunden, und derselbe
Durchlauf liefert jedes Mal exakt dasselbe Ergebnis.

Kortyn hat so eine Uhr bereits (`kortyn/virtual_time.py`). Phase 0 löst ihren Kern als kleines, eigenständiges
Paket `simclock` heraus, das beide Projekte nutzen können.

## Was übernommen wird und was nicht

| Aus Kortyn | Entscheidung | Grund |
|---|---|---|
| Uhr, Ereignisliste, Prozesse, Signale (`Simulation`, `Process`, `Signal`, `WakeAt`, `Priority`, `SimulationError`, `TIME_EPS_S`, `Command`) | wortgleich übernehmen | allgemein nutzbar, braucht nur die Python-Standardbibliothek |
| Zufallsströme mit festem Startwert (`stream_seed`, `stream_rng`) | wortgleich übernehmen | macht "Zufall" wiederholbar |
| Latenz-Verteilungen, Funkstör-Modell, virtuelles Brain, Replay | **nicht** in Phase 0 | hängen an Kortyns Konfiguration, Protokoll und Messdaten; das Funkstör-Modell folgt frühestens nach dem MVP |
| Arm-Simulation (PushT, Meta-World, LIBERO), Policy, gRPC | **nie** | anderes Problem (Roboterarme statt fahrender Flotte), mehrere GB Abhängigkeiten |

## Hypothesen und Erfolgskriterien

| Nr. | Hypothese | Erfolgskriterium (messbar) | Gilt als widerlegt, wenn |
|---|---|---|---|
| H0.1 | Der Uhr-Kern lässt sich ohne jede Fremd-Abhängigkeit herauslösen. | `simclock` hat eine leere Abhängigkeitsliste und lässt sich in einer frischen Umgebung importieren, in der sonst nichts installiert ist. | irgendein Paket außer der Standardbibliothek nötig ist |
| H0.2 | Das herausgelöste Paket verhält sich exakt wie das Kortyn-Original. | (a) Der Quelltext jedes übernommenen Bausteins ist zeichengleich mit Kortyn `a35cf7d7`. (b) Kortyns eigene 7 Tests für Uhr und Zufallsströme laufen gegen `simclock` grün; geändert wird nur die Import-Zeile. (c) 200 zufällig erzeugte Abläufe liefern auf Original und Paket ein bitgleiches Ereignisprotokoll. | ein einziges Zeichen, ein Test oder ein Protokolleintrag abweicht |
| H0.3 | Kortyn muss dafür nicht angefasst werden. | Im Kortyn-Arbeitsverzeichnis zeigt `git status` keine Änderung, der Commit ist unverändert `a35cf7d7`, und Kortyns bestehende Tests laufen wie vorher. | eine Datei in Kortyn geändert, angelegt oder gelöscht wurde |
| H0.4 | Die Uhr ist reproduzierbar, auch über Prozess- und Python-Versionsgrenzen. | Derselbe Ablauf, dreimal in getrennten Prozessen gestartet, liefert denselben Protokoll-Fingerabdruck (SHA-256), unter Python 3.12 und 3.13. | ein Fingerabdruck abweicht |

## Bewusst offen gelassen

- **"Beide Repos nutzen das Paket"** ist in Phase 0 nur zur Hälfte erfüllt: Tally nutzt es, Kortyn *kann* es
  nutzen (installierbar per Git-Adresse), tut es aber noch nicht. Die Umstellung in Kortyn wäre eine Änderung an
  Kortyn und ist deshalb ausdrücklich nicht Teil dieser Phase.
- Kortyns Tests werden nur einmal ausgeführt (als Beleg, dass der Stand funktioniert). Ein Vorher-Nachher-Vergleich
  entfällt, weil es kein Nachher gibt: Kortyn wird nicht verändert.

## Nicht-Ziele

Keine Karte, keine Roboter, kein Einsatzleiter, keine Oberfläche. Das Repo-Gerüst (Paketstruktur, Prüfwerkzeuge)
entsteht, aber ohne Fachlogik.
