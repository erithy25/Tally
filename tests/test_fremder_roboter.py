"""Phase 10, criteria H10.1 to H10.4 and H10.6: a foreign robot behind a real MQTT broker.

Three programs that are not Tally take part, each as its own process: the broker Mosquitto, the virtual AGV
of the open library vda-5050-lib (``gegenstelle/``), and ``mosquitto_sub`` as an independent listener that
writes down everything that crosses the broker. Tally runs as ``tally fremd``, also as its own process: the
test process itself opens no connection.

Where Mosquitto, Node or the library are not installed the tests are skipped, not passed.
"""

from __future__ import annotations

import json
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import jsonschema
import pytest

from tally.vda5050.schemas import load_schema

ROOT = Path(__file__).resolve().parent.parent
GEGENSTELLE = ROOT / "gegenstelle"
ROBOT = "Gegenstelle/agv-1"
PREFIX = "vda5050/v3/Gegenstelle/agv-1/"


def _available() -> bool:
    return (
        shutil.which("mosquitto") is not None
        and shutil.which("mosquitto_sub") is not None
        and shutil.which("node") is not None
        and (GEGENSTELLE / "node_modules" / "vda-5050-lib").is_dir()
    )


pytestmark = [
    pytest.mark.skipif(
        not _available(), reason="Mosquitto, Node or gegenstelle/node_modules is not installed"
    ),
    pytest.mark.timeout(240),
]


def _free_port() -> int:
    with socket.socket() as probe:  # binding is not connecting: the test process still opens no connection
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


class Aufbau:
    """Broker, listener and foreign robot, started for one test and stopped afterwards."""

    def __init__(self, tmp_path: Path, tempo: float) -> None:
        self.tmp = tmp_path
        self.port = _free_port()
        self.processes: list[subprocess.Popen[bytes]] = []
        # Without a configuration file Mosquitto 2 runs "local only": on this machine, without a login. (A
        # file would also do, but where Mosquitto is confined it may not read one from a temporary folder.)
        self._start(["mosquitto", "-p", str(self.port)], "mosquitto.log")
        self._wait_for("mosquitto.log", "running", 10.0)
        self.mitschrift = tmp_path / "mitschrift.txt"
        with self.mitschrift.open("wb") as out:
            listener = subprocess.Popen(
                ["mosquitto_sub", "-h", "127.0.0.1", "-p", str(self.port), "-v", "-t", "vda5050/#"],
                stdout=out,
                stderr=subprocess.DEVNULL,
            )
        self.processes.append(listener)
        self.robot = self._start(
            [
                "node", "fremder-roboter.cjs", "--broker", f"mqtt://127.0.0.1:{self.port}",
                "--hersteller", "Gegenstelle", "--seriennummer", "agv-1",
                "--knoten", "P1", "--x", "10.713", "--y", "32.572", "--karte", "basis-alpha",
                "--tempo", str(tempo),
            ],
            "roboter.log",
            cwd=GEGENSTELLE,
        )  # fmt: skip
        self._wait_for("roboter.log", "ist verbunden", 20.0)

    def _start(self, command: list[str], log: str, cwd: Path | None = None) -> subprocess.Popen[bytes]:
        with (self.tmp / log).open("wb") as out:
            process = subprocess.Popen(command, stdout=out, stderr=subprocess.STDOUT, cwd=cwd)
        self.processes.append(process)
        return process

    def _wait_for(self, log: str, text: str, timeout_s: float) -> None:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if text in (self.tmp / log).read_text(encoding="utf-8", errors="replace"):
                return
            time.sleep(0.1)
        raise AssertionError(
            f"{log} never showed {text!r}: {(self.tmp / log).read_text(errors='replace')[-500:]}"
        )

    def tally(self, *extra: str) -> subprocess.Popen[bytes]:
        """Start ``tally fremd`` as its own process; its output goes to ``tally.log``."""
        return self._start(
            [
                sys.executable, "-m", "tally.cli", "fremd", "--roboter", ROBOT, "--name", "Fremd 1",
                "--broker", f"127.0.0.1:{self.port}", "--ergebnis", str(self.tmp / "ergebnis.json"), *extra,
            ],
            "tally.log",
        )  # fmt: skip

    def gehoert(self) -> list[tuple[str, dict]]:
        """What the independent listener saw on the broker: ``(topic, message)`` in order."""
        seen = []
        for line in self.mitschrift.read_text(encoding="utf-8", errors="replace").splitlines():
            topic, _, raw = line.partition(" ")
            if raw.startswith("{"):
                seen.append((topic, json.loads(raw)))
        return seen

    def stop(self) -> None:
        for process in reversed(self.processes):
            if process.poll() is None:
                process.kill()
            process.wait(timeout=10)


@pytest.fixture
def schneller_aufbau(tmp_path):
    aufbau = Aufbau(tmp_path, tempo=4.0)
    yield aufbau
    aufbau.stop()


@pytest.fixture
def langsamer_aufbau(tmp_path):
    aufbau = Aufbau(tmp_path, tempo=1.2)
    yield aufbau
    aufbau.stop()


def _schema_errors(topic: str, message: dict) -> list[str]:
    validator = jsonschema.Draft202012Validator(load_schema(topic.rsplit("/", 1)[-1]))
    return [error.message for error in validator.iter_errors(message)]


def test_h10_a_foreign_robot_gets_a_task_from_tally_over_a_real_broker_and_finishes_it(schneller_aufbau):
    aufbau = schneller_aufbau
    tally = aufbau.tally("--kiste", "K1", "--nach", "Lager", "--dauer", "180")
    assert tally.wait(timeout=200) == 0, (aufbau.tmp / "tally.log").read_text(errors="replace")[-2000:]
    time.sleep(0.5)  # let the listener write its last lines
    ergebnis = json.loads((aufbau.tmp / "ergebnis.json").read_text(encoding="utf-8"))
    gehoert = aufbau.gehoert()

    # ---- H10.2: the task was given, accepted and finished, without anybody stepping in
    assert ergebnis["ok"] is True
    assert ergebnis["aufgabe"] == {
        "id": "T1",
        "titel": "K1 von H2-A nach Lager",
        "status": "erledigt",
        "notiz": "K1 liegt in L-A",
    }
    assert ergebnis["bestand"] == "L-A"
    assert ergebnis["dauer_s"] <= 180.0
    saetze = [entry["satz"] for entry in ergebnis["logbuch"]]
    assert any(
        satz.startswith("T1 (K1 von H2-A nach Lager) geht an Fremd 1, weil er als einziger freier Roboter")
        for satz in saetze
    )
    assert "T1 erledigt: Fremd 1 hat K1 in L-A abgestellt." in saetze
    assert not any(entry["kind"] in ("Meldung", "Ausfall") for entry in ergebnis["logbuch"])
    states = [message for topic, message in gehoert if topic == PREFIX + "state"]
    with_order = [state for state in states if state["orderId"] == "A0001"]
    assert with_order, "the robot never reported Tally's order as its own"
    assert all(not state["errors"] for state in states)  # no order error, no validation error
    finished = {a["actionType"]: a["actionStatus"] for a in with_order[-1]["actionStates"]}
    assert finished == {"pick": "FINISHED", "drop": "FINISHED"}
    assert with_order[-1]["lastNodeId"] == "L-A"
    assert any(state["driving"] for state in with_order)

    # ---- H10.1: both directions crossed the broker, seen by a program that is neither Tally nor the robot
    orders = [message for topic, message in gehoert if topic == PREFIX + "order"]
    assert len(orders) == 2  # the transport, then the way back to the parking spot
    assert orders[0]["orderId"] == "A0001"
    assert orders[0]["orderDescription"].startswith("Logbuch #")  # the order names the decision behind it
    assert orders[0]["nodes"][0]["nodeId"] == "P1"
    assert not orders[0]["timestamp"].startswith("2040")  # real time on the wire, not the simulation's
    assert ergebnis["bruecke"]["hinaus"] == {"order": 2}
    assert ergebnis["bruecke"]["herein"]["state"] >= 10
    assert ergebnis["bruecke"]["herein"]["connection"] >= 1
    assert ergebnis["bruecke"]["sende_fehler"] == []

    # ---- H10.3: both sides keep to the format of the standard
    for order in orders:  # (a) what Tally sent: official schema; and the robot accepted it (no errors above)
        assert _schema_errors("order", order) == []
        assert all(node["nodePosition"]["mapId"] == "basis-alpha" for node in order["nodes"])
    foreign = [(t, m) for t, m in gehoert if t.rsplit("/", 1)[1] in ("state", "connection", "visualization")]
    assert len(foreign) > 20
    failures = [(topic, errors) for topic, message in foreign if (errors := _schema_errors(topic, message))]
    assert failures == []  # (b) what the robot sent passes the official schemas Tally carries
    assert ergebnis["bruecke"]["unlesbar"] == []  # ... and Tally could read every message

    # ---- H10.6: the robot is on the screen's data, and it moves
    (auf_dem_bildschirm,) = ergebnis["zustand"]
    assert (auf_dem_bildschirm["id"], auf_dem_bildschirm["name"]) == ("agv-1", "Fremd 1")
    orte = {(round(x, 1), round(y, 1)) for _, x, y in ergebnis["positionen"]}
    assert len(orte) > 10
    assert (10.7, 3.4) in orte or any(
        abs(x - 10.713) < 0.6 and abs(y - 3.428) < 0.6 for x, y in orte
    )  # at H2-A


def test_h10_4_tally_notices_when_the_foreign_robot_dies_in_the_middle_of_its_order(langsamer_aufbau):
    aufbau = langsamer_aufbau
    tally = aufbau.tally("--dauer", "120")
    deadline = time.monotonic() + 60.0
    while time.monotonic() < deadline:  # wait until the robot drives for Tally's order
        if any(
            t == PREFIX + "state" and m["orderId"] == "A0001" and m["driving"] for t, m in aufbau.gehoert()
        ):
            break
        time.sleep(0.2)
    else:
        raise AssertionError("the robot never started driving")
    aufbau.robot.send_signal(signal.SIGKILL)  # no goodbye: the broker has to speak for it
    getoetet = time.monotonic()
    log = aufbau.tmp / "tally.log"
    while time.monotonic() - getoetet < 30.0:
        if "gilt als ausgefallen" in log.read_text(encoding="utf-8", errors="replace"):
            break
        time.sleep(0.1)
    bemerkt_nach = time.monotonic() - getoetet
    assert tally.wait(timeout=60) == 1  # the task was not finished, and Tally says so
    ergebnis = json.loads((aufbau.tmp / "ergebnis.json").read_text(encoding="utf-8"))
    ausfall = [entry["satz"] for entry in ergebnis["logbuch"] if entry["kind"] == "Ausfall"]
    assert ausfall == ["Fremd 1 gilt als ausgefallen, weil die Verbindung zu ihm abgebrochen ist."]
    assert bemerkt_nach < 30.0
    assert ergebnis["ausgefallen"] is True
    assert ergebnis["aufgabe"]["status"] in (
        "offen",
        "blockiert",
    )  # not "zugeteilt": nothing hangs with a dead robot
    # the broker published the robot's last will, and the independent listener saw it
    will = [m for t, m in aufbau.gehoert() if t == PREFIX + "connection" and m["connectionState"] != "ONLINE"]
    assert [m["connectionState"] for m in will] == ["CONNECTION_BROKEN"]
