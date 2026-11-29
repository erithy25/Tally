# simclock

Eine **künstliche Uhr** für Simulationen. Sie wartet keine echten Sekunden, sondern springt von Ereignis zu
Ereignis (Fachbegriff: *Discrete-Event-Simulation*). Ein simulierter Tag läuft in Sekunden, und derselbe
Durchlauf liefert jedes Mal exakt dasselbe Ergebnis.

- Nur Python-Standardbibliothek, keine Abhängigkeiten, Python ab 3.12.
- Herausgelöst aus [Kortyn](https://github.com/erithy25/Kortyn-Robotics) (`kortyn/virtual_time.py`, Commit
  `a35cf7d7`), Lizenz Apache-2.0 wie das Original.

## Was drin ist

| Baustein | Aufgabe |
|---|---|
| `Simulation` | Uhr und Ereignisliste. Ereignisse laufen nach Zeit, dann Priorität, dann Reihenfolge des Eintragens. |
| `Process`, `WakeAt`, `Signal` | Abläufe als Generatoren: "wecke mich um t" oder "wecke mich, wenn X passiert". |
| `Priority` | Reihenfolge bei gleicher Zeit: Nachricht kommt an, Leitstand entscheidet, Prozess läuft weiter, Takt. |
| `stream_rng`, `stream_seed` | Zufallszahlen mit festem Startwert je Schlüssel. Wiederholbar und unabhängig von der Aufrufreihenfolge. |

```python
from simclock import Simulation, WakeAt

sim = Simulation()


def roboter():
    yield WakeAt(sim.now + 12.5)  # "fahre 12,5 simulierte Sekunden"
    return sim.now


assert sim.run_process(roboter()) == 12.5
```

## Herkunft prüfen

Die übernommenen Bausteine sind zeichengleich mit dem Kortyn-Original. Das lässt sich jederzeit nachprüfen:

```bash
python -m simclock.provenance check --kortyn /pfad/zu/kortyn-robotics
```

Der Befehl vergleicht den Quelltext jedes Bausteins und lässt 200 zufällig erzeugte Abläufe auf beiden
Fassungen laufen. Ohne Kortyn-Checkout prüft die Testsuite dasselbe gegen einen gespeicherten Fingerabdruck
(`tests/data/kortyn_fingerprint.json`).

**Regel:** `core.py` und `streams.py` werden hier nicht verändert. Erweiterungen kommen in eigene Module.

## In Kortyn nutzen (optional, später)

Kortyn nutzt das Paket noch nicht. Installierbar wäre es so:

```bash
uv add "simclock @ git+https://github.com/erithy25/Tally#subdirectory=packages/simclock"
```

Danach könnte `kortyn/virtual_time.py` die Bausteine importieren statt sie selbst zu definieren.
