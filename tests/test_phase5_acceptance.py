"""Phase 5: acceptance of the MVP. One test (at least) per point of the brief, named after its criterion.

Criteria: docs/phasen/phase-5-vorab.md. Set-up: five robots (two of them inspectors), two people, the goal
given as the sentence "Halle 2 bis heute Abend leer räumen" (translated by the main language model, replayed
from its recorded answer), one random breakdown per run, 100 seeds. No test opens a network connection.
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from tally import audit
from tally.dispatch.logbook import EntryKind
from tally.dispatch.tasks import TaskKind, TaskStatus
from tally.experiments.phase2 import fingerprint, summarize
from tally.experiments.phase3 import kassette_fuer
from tally.experiments.phase5 import SATZ, measure_acceptance, reassignments
from tally.mission import build_mission
from tally.planner.auftrag import gib_ziel
from tally.planner.modell import Wiedergabe
from tally.planner.planer import HAUPTMODELL, Planer
from tally.scenario import ACCEPTANCE_FLEET, DEFAULT_PEOPLE
from tally.sim.patrol import run_patrol_scene
from tally.sim.robot import INSPECT, TRANSPORT

ROOT = Path(__file__).resolve().parent.parent
_DIGEST_CODE = (
    "from tally.experiments.phase5 import measure_acceptance\n"
    "run = measure_acceptance(11)\n"
    "print(run['end_s'], run['digest'])"
)


def _mission(seed: int = 5, **kwargs):
    mission = build_mission(seed, goal=None, fleet=ACCEPTANCE_FLEET, **kwargs)
    ergebnis = gib_ziel(mission.dispatcher, Planer(Wiedergabe(kassette_fuer(HAUPTMODELL))), SATZ)
    return mission, ergebnis


@pytest.fixture(scope="module")
def runs(measured_runs):
    return measured_runs("ABNAHME")


@pytest.fixture(scope="module")
def summary(runs):
    return summarize(runs)


# --------------------------------------------------------------------------------------------- H5.1
def test_h5_1_the_acceptance_fleet_has_five_robots_two_of_them_inspectors_and_two_people():
    assert len(ACCEPTANCE_FLEET) == 5
    assert len(DEFAULT_PEOPLE) == 2
    assert sum(1 for spec in ACCEPTANCE_FLEET if TRANSPORT in spec.capabilities) == 3
    assert sum(1 for spec in ACCEPTANCE_FLEET if INSPECT in spec.capabilities) == 2
    assert len({spec.manufacturer for spec in ACCEPTANCE_FLEET}) == 3  # a mixed fleet
    assert len({spec.home for spec in ACCEPTANCE_FLEET}) == 5


def test_h5_1_all_seven_are_on_the_dispatchers_map_and_all_seven_really_move():
    mission, _ = _mission(with_failure=False)
    mission.run(30.0)
    snapshot = mission.dispatcher.snapshot()
    assert [robot["id"] for robot in snapshot["robots"]] == [
        "atlas-1",
        "atlas-2",
        "mule-1",
        "scout-1",
        "scout-2",
    ]
    assert [human["id"] for human in snapshot["humans"]] == ["m1", "m2"]
    for someone in [*snapshot["robots"], *snapshot["humans"]]:
        assert isinstance(someone["x"], float), someone["id"]
        assert isinstance(someone["y"], float), someone["id"]
    scene = run_patrol_scene(0, with_failure=False, fleet="abnahme")
    travelled = audit.distances_m(scene.trace, scene.site.to_dict())
    assert len(travelled) == 7
    assert min(travelled.values()) >= 50.0, travelled
    assert audit.occupancy_violations(scene.trace, scene.site.to_dict()) == []


@pytest.mark.timeout(900)
def test_h5_1_nobody_ever_shares_a_place_in_the_hundred_acceptance_runs(runs, summary):
    assert len(runs) == 100
    assert summary["h2_6"]["occupancy_violations"] == 0


# --------------------------------------------------------------------------------------------- H5.2
def test_h5_2_a_goal_in_plain_language_is_split_into_tasks_and_handed_to_robots():
    mission, ergebnis = _mission(with_failure=False)
    assert ergebnis.verstanden
    assert ergebnis.modell == HAUPTMODELL
    tasks = list(mission.dispatcher.board)
    assert [task.kind for task in tasks] == [TaskKind.TRANSPORT] * 8 + [TaskKind.INSPECT]
    entry = mission.dispatcher.logbook.of_kind(EntryKind.ZIEL)[0]
    assert f"„{SATZ}“" in entry.text
    assert "verstanden als: Halle 2 räumen, alles nach Lager (8 Transportaufgaben, 1 Kontrolle)" in entry.text
    assert entry.grund.startswith(f"das Sprachmodell {HAUPTMODELL} den Satz so übersetzt hat")
    mission.run(1.0)
    orders = audit.messages(mission.scene.trace, "order", sender="einsatzleiter")
    assert len({event["topic"].split("/")[3] for event in orders}) == 3  # three different robots
    assert all(event["t"] <= 1.0 for event in orders)
    assigned = mission.dispatcher.logbook.of_kind(EntryKind.ZUTEILUNG)
    assert len(assigned) == 3
    assert all(", weil " in entry.satz for entry in assigned)
    mission.run_until_done()
    assert {task.status for task in mission.dispatcher.board} == {TaskStatus.ERLEDIGT}
    assert len(mission.scene.world.items_in_zone("Lager")) == 8


# --------------------------------------------------------------------------------------------- H5.3
def test_h5_3_every_random_breakdown_is_detected_in_time_without_false_alarm(runs, summary):
    assert summary["h2_1"]["failures"] == 100
    assert summary["h2_1"]["detected"] == 100
    assert summary["h2_1"]["false_alarms"] == 0
    for run in runs:
        failure = run["failure"]
        delay = failure["detected_at_s"] - failure["at_s"]
        assert 0.0 <= delay <= (8.0 if failure["kind"] == "silent" else 1.0), (run["seed"], delay)
    assert len({run["failure"]["robot"] for run in runs}) == 5  # every robot was the victim in some run


def test_h5_3_the_task_of_the_broken_down_robot_is_given_to_another_robot_and_finished(runs):
    figures = reassignments(runs)
    assert figures["reassigned"] == figures["reassigned_and_done"]  # every reassigned task was finished
    runs_with_reassignment = sum(
        1 for run in runs if run["orphan"] is not None and run["orphan"]["reassign_delay_s"] is not None
    )
    assert runs_with_reassignment >= 15, figures
    # a reopened task that was not reassigned must be one whose pick-up place the dead robot itself blocks
    for left in figures["reopened_not_reassigned"]:
        assert left["final"] == "blockiert", left
        assert left["ursache"] == "abholort_gesperrt", left
    for run in runs:
        assert run["open_tasks"] == [], run["seed"]  # no task without an end
        assert run["idle"], run["seed"]


def test_h5_3_one_run_step_by_step_detected_reassigned_done():
    """Seed-independent: a transporter dies on its way to the crate; another one takes over."""
    from tally.sim.failures import Failure
    from tally.sim.robot import FailureKind

    mission, _ = _mission(failures=[Failure("atlas-2", 10.0, FailureKind.SILENT)])
    mission.run_until_done()
    logbook = mission.dispatcher.logbook
    (failure,) = logbook.of_kind(EntryKind.AUSFALL)
    assert failure.satz == "Atlas 2 gilt als ausgefallen, weil die Verbindung zu ihm abgebrochen ist."
    assert 10.0 < failure.t <= 18.0
    (again,) = logbook.of_kind(EntryKind.NEUVERGABE)
    assert again.task == failure.task
    assert again.robot != "atlas-2"
    assert "vorher Atlas 2, weil verwaiste Aufgaben Vorrang haben" in again.satz
    assert mission.dispatcher.board.get(again.task).status is TaskStatus.ERLEDIGT
    assert len(mission.scene.world.items_in_zone("Lager")) == 8
    assert mission.dispatcher.meldungen == []


# --------------------------------------------------------------------------------------------- H5.4
def test_h5_4_every_decision_is_in_the_logbook_with_a_reason(runs, summary):
    for run in runs:
        assert run["unexplained_messages"] == [], run["seed"]
        assert run["unexplained_task_changes"] == [], run["seed"]
        assert run["decisions_without_reason"] == [], run["seed"]
    assert summary["h2_3"]["dispatcher_messages"] > 1000
    assert summary["h2_3"]["entries"]["Ziel"] == 100
    assert summary["h2_4"]["mismatch_share"] <= 0.01  # and the reasons are true


# --------------------------------------------------------------------------------------------- H5.5
def test_h5_5_the_acceptance_runs_tried_no_network_connection_at_all(runs, netz_versuche_bei_messung):
    assert len(runs) == 100
    assert netz_versuche_bei_messung["ABNAHME"] == 0


def test_h5_5_the_package_needs_only_pydantic_and_its_own_clock_at_run_time():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    names = sorted(requirement.split(">")[0].split("=")[0].strip() for requirement in project["dependencies"])
    assert names == ["pydantic", "simclock"]
    clock = tomllib.loads((ROOT / "packages" / "simclock" / "pyproject.toml").read_text(encoding="utf-8"))
    assert clock["project"]["dependencies"] == []
    # nothing in the package imports anything else that is not standard library
    allowed = {"tally", "simclock", "pydantic"} | set(sys.stdlib_module_names)
    foreign: set[str] = set()
    for path in (ROOT / "src" / "tally").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                foreign.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                foreign.add(node.module.split(".")[0])
    assert foreign - allowed == set()


def test_h5_5_the_only_address_the_program_itself_ever_calls_is_the_local_language_model():
    """The places that open a connection are the Ollama back end and, since phase 10, the MQTT client for
    foreign robots. Both default to this machine; the acceptance runs use neither."""
    callers = []
    for path in (ROOT / "src" / "tally").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "urlopen(" in text or "socket.socket(" in text or "create_connection(" in text:
            callers.append(path.relative_to(ROOT / "src").as_posix())
    assert sorted(callers) == ["tally/mqtt/client.py", "tally/planner/modell.py"]
    from tally.mqtt.client import MqttClient
    from tally.planner.modell import OllamaBackend

    assert OllamaBackend().host == "http://127.0.0.1:11434"
    assert (MqttClient().host, MqttClient().port) == ("127.0.0.1", 1883)


@pytest.mark.timeout(300)
def test_h5_5_same_seed_same_logbook_and_event_log_in_three_separate_processes(runs):
    results = set()
    for hash_seed in ("0", "7", "99999"):
        completed = subprocess.run(
            [sys.executable, "-c", _DIGEST_CODE],
            check=True,
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONHASHSEED": hash_seed},
        )
        results.add(completed.stdout.strip())
    assert len(results) == 1, results
    assert next(iter(results)) == f"{runs[11]['end_s']} {runs[11]['digest']}"
    again = measure_acceptance(11)
    assert again["digest"] == runs[11]["digest"]
    assert len({run["digest"] for run in runs}) > 90
    mission, _ = _mission(11)
    mission.run_until_done()
    assert fingerprint(mission) == runs[11]["digest"]


# --------------------------------------------------------------------------------------------- H5.6
def test_h5_6_each_point_of_the_brief_has_a_test_in_this_file():
    names = [
        node.name
        for node in ast.parse(Path(__file__).read_text(encoding="utf-8")).body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_h5_")
    ]
    for number in range(1, 7):
        assert any(name.startswith(f"test_h5_{number}_") for name in names), f"H5.{number} has no test"


# --------------------------------------------------------------------------------------------- H5.7
def test_h5_7_interventions_with_a_second_inspector(summary, runs):
    eingriffe = summary["descriptive"]["eingriffe"]
    assert eingriffe["vermeidbare_laeufe_wodurch"].get("Testaufbau", 0) == 0  # H5.7 a
    assert eingriffe["laeufe"].get("vermeidbar", 0) <= 12  # H5.7 b
    assert 25 <= eingriffe["laeufe"].get("nötig", 0) <= 40  # H5.7 c
    assert "Einsatzleiter" not in eingriffe["vermeidbare_meldungen_wodurch"]  # H5.7 d
    assert "ungeklärt" not in eingriffe["laeufe"]
    assert "ungeklärt" not in eingriffe["meldungen"]
    assert "keine_faehigkeit" not in eingriffe["meldungen_nach_ursache"]
    assert sum(eingriffe["laeufe"].values()) == 100
