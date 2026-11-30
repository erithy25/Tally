"""Leading a robot that is not Tally's own, over a real MQTT broker (phase 10).

    tally fremd --roboter Gegenstelle/agv-1 --start P1 --kiste K1 --nach Lager

connects to the broker, waits for the robot to report, gives it one transport task and writes down what
happens. The robot can be anything that speaks VDA 5050 version 3.0.0 on
``vda5050/v3/<manufacturer>/<serial number>/...``; ``gegenstelle/`` holds one from an open library.

What Tally has to be told about a foreign robot is in :func:`fremder_roboter`: its identity, where it stands,
what it can do, and the parameters its maker wants on "pick" and "drop" (a *profile*).
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tally.dispatch.tasks import TaskStatus
from tally.mqtt.client import MqttClient, MqttFehler
from tally.planner.plan import Schritt
from tally.sim.robot import TRANSPORT, RobotSpec
from tally.web.leitstand import Leitstand


@dataclass(frozen=True)
class Profil:
    """What Tally has to know about one kind of foreign robot beyond the standard."""

    # Parameters the maker asks for on its actions (action type -> parameter -> value). VDA 5050 leaves
    # these to the maker; they are meant to be read from the robot's factsheet, which Tally does not do yet.
    aktionen: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    # Name the start and end node of every edge. VDA 5050 3.0.0 dropped these fields; some robots still
    # check them.
    strecken_mit_start_und_ende: bool = False


PROFILE: dict[str, Profil] = {
    # The virtual AGV of vda-5050-lib 1.8.0: accepts "pick" and "drop" only with a floor station and an EPAL
    # load, and in its 3.0 mode still rejects orders whose edges do not name their start and end node.
    "vda-5050-lib": Profil(
        aktionen={
            "pick": {"stationType": "floor", "loadType": "EPAL"},
            "drop": {"stationType": "floor", "loadType": "EPAL"},
        },
        strecken_mit_start_und_ende=True,
    ),
    "norm": Profil(),  # exactly what VDA 5050 3.0.0 says, nothing added
}


class FremdFehler(ValueError):
    """The foreign robot is described wrongly; the message says how."""


def fremder_roboter(
    kennung: str, *, name: str = "", start: str = "P1", profil: str = "vda-5050-lib", tempo_mps: float = 1.2
) -> RobotSpec:
    """Describe a foreign robot to the dispatcher. ``kennung`` is ``manufacturer/serial number``; ``start``
    is the node it stands on (parking there is where it returns to); ``tempo_mps`` is only used to estimate
    arrival times."""
    manufacturer, slash, serial = kennung.partition("/")
    if not slash or not manufacturer or not serial or "/" in serial:
        raise FremdFehler(f"erwartet HERSTELLER/SERIENNUMMER, bekam {kennung!r}")
    if profil not in PROFILE:
        raise FremdFehler(f"unbekanntes Profil {profil!r}; bekannt: {', '.join(sorted(PROFILE))}")
    return RobotSpec(
        serial_number=serial,
        manufacturer=manufacturer,
        name=name or f"{manufacturer} {serial}",
        speed_mps=tempo_mps,
        capabilities=(TRANSPORT,),
        home=start,
        positions_in_orders=True,
        edge_endpoints=PROFILE[profil].strecken_mit_start_und_ende,
        action_parameters=PROFILE[profil].aktionen,
    )


def broker_adresse(text: str) -> tuple[str, int]:
    host, colon, port = text.rpartition(":")
    if not colon:
        return text, 1883
    try:
        return host or "127.0.0.1", int(port)
    except ValueError as exc:
        raise FremdFehler(f"erwartet HOST:PORT für den MQTT-Vermittler, bekam {text!r}") from exc


def probe(
    spec: RobotSpec,
    *,
    host: str = "127.0.0.1",
    port: int = 1883,
    kiste: str = "K1",
    nach: str = "Lager",
    dauer_s: float = 180.0,
    warten_s: float = 30.0,
    ergebnis: Path | None = None,
    out: Any = None,
) -> int:
    """Give the foreign robot one transport task and watch. Returns 0 if the task ended as done."""
    out = out if out is not None else sys.stdout

    def sag(text: str) -> None:
        print(text, file=out, flush=True)

    result: dict[str, Any] = {"ok": False, "roboter": spec.client_id, "kiste": kiste, "nach": nach}
    leitstand = Leitstand(0, fremde=[spec])
    client = MqttClient(host, port, client_id="tally-einsatzleiter")
    start = time.monotonic()
    try:
        client.connect()
    except MqttFehler as exc:
        sag(f"Abbruch: {exc}")
        result["fehler"] = str(exc)
        _schreibe(ergebnis, result)
        return 2
    sag(f"Verbunden mit dem MQTT-Vermittler {host}:{port}. Warte auf {spec.name} ({spec.client_id}) …")
    bruecke = leitstand.verbinde(client)
    leitstand.starte()
    dispatcher = leitstand.mission.dispatcher
    view = dispatcher.robots[spec.serial_number]
    shown = 0
    positions: list[tuple[float, float, float]] = []
    try:
        while view.state is None and time.monotonic() - start < warten_s:
            time.sleep(0.1)
        if view.state is None:
            sag(f"Abbruch: {spec.name} hat sich binnen {warten_s:.0f} s nicht gemeldet. Läuft der Roboter?")
            result["fehler"] = "der Roboter hat sich nicht gemeldet"
            return 2
        with leitstand.lock:
            knoten = view.state.last_node_id
            sag(
                f"{spec.name} meldet sich: steht bei {knoten}, Ladestand {view.state.power_supply.state_of_charge:.0f} %."
            )
            if knoten != spec.home:
                sag(f"Abbruch: {spec.name} steht bei {knoten}, erwartet war {spec.home}.")
                result["fehler"] = f"der Roboter steht bei {knoten}, nicht bei {spec.home}"
                return 2
            goal = dispatcher.submit_plan(
                f"{kiste} nach {nach} bringen",
                [Schritt(aktion="bringen", kiste=kiste, nach=nach)],
                quelle="die Probe mit dem fremden Roboter",
            )
        (task_id,) = goal.tasks
        gestellt = time.monotonic()
        while time.monotonic() - gestellt < dauer_s:
            time.sleep(0.2)
            with leitstand.lock:
                entries = list(dispatcher.logbook)[shown:]
                shown += len(entries)
                task = dispatcher.board.get(task_id)
                if view.x is not None and view.y is not None:
                    positions.append((round(time.monotonic() - gestellt, 1), view.x, view.y))
                fertig = task.terminal and (view.failed or dispatcher.idle())
            for entry in entries:
                sag(f"  {entry.kind.value + ':':<12} {entry.satz}")
            if fertig:
                break
        with leitstand.lock:
            task = dispatcher.board.get(task_id)
            result.update(
                ok=task.status is TaskStatus.ERLEDIGT,
                aufgabe={"id": task.id, "titel": task.title, "status": task.status.value, "notiz": task.note},
                dauer_s=round(time.monotonic() - gestellt, 1),
                bestand=dispatcher.inventory.get(kiste),
                ausgefallen=view.failed,
                logbuch=dispatcher.logbook.to_dicts(),
                zustand=leitstand.zustand()["robots"],
                positionen=positions,
                bruecke=bruecke.zahlen(),
                nachrichten=[
                    {"t": e["t"], "topic": e["topic"], "sender": e["sender"], "payload": e["payload"]}
                    for e in leitstand.mission.scene.trace.of_kind("message")
                ],
            )
        sag("")
        if result["ok"]:
            sag(
                f"Ergebnis: {task.id} ist erledigt nach {result['dauer_s']:.0f} s. {kiste} steht laut Bestand in {result['bestand']}."
            )
        else:
            sag(f"Ergebnis: {task.id} ist NICHT erledigt (Stand: {task.status.value}).")
        zahlen = bruecke.zahlen()
        sag(
            f"Nachrichten an den Roboter: {zahlen['hinaus']}; vom Roboter: {zahlen['herein']}; nicht lesbar: {len(zahlen['unlesbar'])}."
        )
        return 0 if result["ok"] else 1
    finally:
        leitstand.stoppe()
        client.close()
        _schreibe(ergebnis, result)


def _schreibe(path: Path | None, result: dict[str, Any]) -> None:
    if path is not None:
        path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
