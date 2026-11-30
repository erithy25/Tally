"""Phase 7: guided tasks for people. A crate on a broken-down robot goes to the nearest free person.

The scene of every test: seed 7, Atlas 2 breaks down at 60 s with K4 on board, on the inner lane near
Halle 1. Mira is 14 m away on foot, Jonas about 100 m.
"""

from __future__ import annotations

import pytest

from tally import audit
from tally.dispatch.eingriff import bewerte
from tally.dispatch.logbook import EntryKind
from tally.dispatch.menschen import AufgabeStatus
from tally.dispatch.tasks import TaskStatus
from tally.mission import build_mission
from tally.sim.failures import Failure
from tally.sim.human import PUT_DOWN_S, REACH_M, TAKE_S, Antwort, MenschFehler, Verhalten
from tally.sim.robot import FailureKind
from tally.world.sitemap import NodeKind
from tally.world.world import WorldError

SEED = 7
ANLEITUNG = "Mira: Geh zum Fahrweg bei H1-A, nimm K4 von Atlas 2, bring sie nach L-A (Lager)."


def _mission(verhalten: Verhalten = Verhalten.SELBST, **kwargs):
    return build_mission(
        SEED, failures=[Failure("atlas-2", 60.0, FailureKind.FATAL)], verhalten=verhalten, **kwargs
    )


def _checks_pass(mission) -> None:
    logbook = mission.dispatcher.logbook.to_dicts()
    assert audit.unexplained_messages(mission.scene.trace, logbook) == []
    assert audit.unexplained_task_changes(mission.dispatcher.board.to_dicts(), logbook) == []
    assert audit.decisions_without_reason(logbook) == []
    assert audit.occupancy_violations(mission.scene.trace, mission.scene.site.to_dict()) == []


def _human_messages(mission, human_id: str, kind: str) -> list[dict]:
    topic = f"tally/v1/human/{human_id}/{kind}"
    return [e["payload"] for e in mission.scene.trace.of_kind("message") if e["topic"] == topic]


# --------------------------------------------------------------------------------------------- the good case
def test_the_nearest_free_person_gets_a_guided_task_instead_of_a_bare_report():
    mission = _mission()
    mission.run(61.0)
    dispatcher = mission.dispatcher
    assert dispatcher.meldungen == []
    (offer,) = dispatcher.logbook.of_kind(EntryKind.MENSCH_AUFGABE)
    assert offer.text == f"T4 (K4 von H2-B nach Lager) geht an Mira: „{ANLEITUNG}“"
    assert offer.grund == (
        "K4 auf dem ausgefallenen Atlas 2 liegt, kein Roboter sie ihm abnehmen kann und Mira der nächste "
        "freie Mensch ist (14 m Fußweg; Jonas wäre 102 m entfernt)"
    )
    assert offer.decision
    assert offer.data["chosen"] == "m1"
    assert [c["mensch"] for c in offer.data["candidates"]] == ["m1", "m2"]
    task = dispatcher.board.get("T4")
    assert (task.status, task.mensch, task.robot, task.anleitung) == (
        TaskStatus.MENSCH_GEFRAGT,
        "m1",
        None,
        ANLEITUNG,
    )
    assert task.earlier_robots == ["atlas-2"]
    # the message to Mira's device names the logbook entry behind it, like an order to a robot
    (message,) = _human_messages(mission, "m1", "task")
    assert message["art"] == "angebot"
    assert message["anleitung"] == ANLEITUNG
    assert message["beschreibung"] == f"Logbuch #{offer.seq}"
    assert (message["kiste"], message["roboter"], message["ziel"], message["zielZone"]) == (
        "K4",
        "atlas-2",
        "L-A",
        "Lager",
    )
    assert _human_messages(mission, "m2", "task") == []


def test_the_person_accepts_fetches_the_crate_and_reports_it_done():
    mission = _mission()
    end = mission.run_until_done()
    dispatcher, world = mission.dispatcher, mission.scene.world
    assert world.items["K4"] == "L-A"  # the truth of the simulation, not the dispatcher's belief
    assert dispatcher.inventory["K4"] == "L-A"
    assert len(world.items_in_zone("Lager")) == 8
    assert {task.status for task in dispatcher.board} == {TaskStatus.ERLEDIGT}
    task = dispatcher.board.get("T4")
    assert [(change.status.value, change.robot, change.mensch) for change in task.history] == [
        ("offen", None, None),
        ("zugeteilt", "atlas-2", None),
        ("Mensch gefragt", None, None),  # the breakdown: only a person can finish it now
        ("Mensch gefragt", None, "m1"),  # offered to Mira
        ("Mensch arbeitet", None, "m1"),
        ("erledigt", None, "m1"),
    ]
    answers = [entry.text for entry in dispatcher.logbook.of_kind(EntryKind.ANTWORT)]
    assert answers == ["Mira hat T4 angenommen"]
    done = [entry for entry in dispatcher.logbook.of_kind(EntryKind.ERLEDIGT) if entry.task == "T4"]
    assert [entry.text for entry in done] == ["T4 erledigt: Mira hat K4 in L-A abgestellt"]
    assert [m["antwort"] for m in _human_messages(mission, "m1", "response")] == ["angenommen", "erledigt"]
    aufgabe = dispatcher.aufgaben["T4"]
    assert aufgabe.status is AufgabeStatus.ERLEDIGT
    assert 3.0 <= aufgabe.angenommen_t - aufgabe.angelegt_t <= 15.1  # a person takes 3 to 15 s to answer
    assert aufgabe.erledigt_t - aufgabe.angelegt_t < 180.0
    assert list(dispatcher.logbook)[-1].text.startswith(
        "Ziel Z1 abgeschlossen: 9 von 9 Aufgaben erledigt; 1 davon hat ein Mensch zu Ende gebracht"
    )
    assert dispatcher.board.get("T9").note == "leer"  # the final check ran after the person had finished
    assert end < 1200.0
    assert dispatcher.idle()
    _checks_pass(mission)


def test_the_person_really_walks_to_the_robot_takes_the_crate_there_and_carries_it():
    mission = _mission()
    mission.run_until_done()
    trace, world, site = mission.scene.trace, mission.scene.world, mission.scene.site
    robot_x, robot_y = world.entities["atlas-2"].frozen_at
    (handover,) = trace.of_kind("handover")
    assert (handover["item"], handover["entity"], handover["source"]) == ("K4", "m1", "atlas-2")
    assert handover["distance_m"] <= REACH_M
    off = [e for e in trace.of_kind("free_depart") if e["entity"] == "m1"]
    assert len(off) == 2  # across to the robot and back to the footpath
    assert site.node(off[0]["node"]).kind is NodeKind.WALK
    assert (off[1]["x"], off[1]["y"]) == site.position(off[0]["node"])
    arrived = next(e["t"] for e in trace.of_kind("free_arrive") if e["entity"] == "m1")
    assert handover["t"] == pytest.approx(arrived + TAKE_S)
    (drop,) = [e for e in trace.of_kind("drop") if e["entity"] == "m1"]
    assert (drop["item"], drop["node"]) == ("K4", "L-A")
    entered = next(e["t"] for e in trace.of_kind("arrive") if e["entity"] == "m1" and e["node"] == "L-A")
    assert drop["t"] == pytest.approx(entered + PUT_DOWN_S)
    assert world.occupant("L-A") != "m1"  # Mira left the bay again
    assert abs(off[0]["x"] - robot_x) < REACH_M
    assert abs(off[0]["y"] - robot_y) < REACH_M
    # with the crate a person walks 1.0 m/s instead of 1.3 m/s
    back = off[1]
    metres = ((back["x"] - back["x0"]) ** 2 + (back["y"] - back["y0"]) ** 2) ** 0.5
    assert metres / (back["t_arrive"] - back["t"]) == pytest.approx(1.0)


def test_with_tasks_for_people_switched_off_the_load_is_only_reported_as_in_the_mvp():
    mission = _mission(human_tasks=False)
    mission.run_until_done()
    dispatcher = mission.dispatcher
    assert dispatcher.aufgaben == {}
    (meldung,) = dispatcher.meldungen
    assert meldung.data["ursache"] == "ladung_auf_ausgefallenem_roboter"
    assert dispatcher.board.get("T4").status is TaskStatus.BLOCKIERT
    assert mission.scene.world.items["K4"] == "@atlas-2"
    assert _human_messages(mission, "m1", "task") == []


def test_without_people_on_site_the_load_is_reported_as_before():
    mission = _mission(people=())
    mission.run_until_done()
    dispatcher = mission.dispatcher
    assert dispatcher.aufgaben == {}
    (meldung,) = dispatcher.meldungen
    assert meldung.satz.startswith("Mensch gefragt: T4 (K4 von H2-B nach Lager) kann nicht ausgeführt werden")
    assert meldung.data["ursache"] == "ladung_auf_ausgefallenem_roboter"


# --------------------------------------------------------------------------------------------- "geht nicht"
def test_geht_nicht_passes_the_task_on_to_the_next_free_person_with_the_reason_logged():
    mission = _mission(Verhalten.ERSTER_LEHNT_AB)
    mission.run_until_done()
    dispatcher = mission.dispatcher
    first, second = dispatcher.logbook.of_kind(EntryKind.MENSCH_AUFGABE)
    assert first.data["chosen"] == "m1"
    assert second.data["chosen"] == "m2"
    assert second.text.startswith(
        "T4 (K4 von H2-B nach Lager) geht an Jonas: „Jonas: Geh zum Fahrweg bei H1-A,"
    )
    assert "Mira „geht nicht“ gemeldet hat (kann gerade nicht weg)" in second.grund
    assert "Jonas der einzige freie Mensch ist, der noch nicht gefragt wurde" in second.grund
    assert [entry.text for entry in dispatcher.logbook.of_kind(EntryKind.ANTWORT)] == [
        "Mira meldet zu T4: geht nicht (kann gerade nicht weg)",
        "Jonas hat T4 angenommen",
    ]
    assert second.t == pytest.approx(dispatcher.logbook.of_kind(EntryKind.ANTWORT)[0].t)  # at once
    assert mission.scene.world.items["K4"] == "L-A"
    assert dispatcher.board.get("T4").mensch == "m2"
    assert [a.ergebnis for a in dispatcher.aufgaben["T4"].angebote] == ["geht nicht", "angenommen"]
    assert dispatcher.meldungen == []
    _checks_pass(mission)


def test_if_everybody_says_geht_nicht_the_control_room_is_told_and_nothing_hangs():
    mission = _mission(Verhalten.ALLE_LEHNEN_AB)
    end = mission.run_until_done()
    dispatcher = mission.dispatcher
    (meldung,) = dispatcher.meldungen
    assert meldung.satz == (
        "Leitstand gefragt: T4 (K4 von H2-B nach Lager) kann nicht ausgeführt werden, weil K4 weiter auf dem "
        "ausgefallenen Atlas 2 bei I4 liegt und kein Mensch sie holt (Mira: geht nicht; Jonas: geht nicht)."
    )
    assert meldung.data["ursache"] == "kein_mensch_uebernimmt"
    assert bewerte(meldung.data["ursache"]).einstufung.value == "nötig"
    task = dispatcher.board.get("T4")
    assert (task.status, task.mensch) == (TaskStatus.BLOCKIERT, None)
    assert dispatcher.aufgaben["T4"].status is AufgabeStatus.AUFGEGEBEN
    assert mission.scene.world.items["K4"] == "@atlas-2"
    assert dispatcher.board.all_terminal()
    assert dispatcher.idle()
    assert end < 1200.0
    _checks_pass(mission)


# --------------------------------------------------------------------------------------------- silence
def test_no_answer_within_120_seconds_counts_as_geht_nicht_and_the_offer_is_withdrawn():
    mission = _mission(Verhalten.BILDSCHIRM)  # nobody presses a button
    mission.run_until_done()
    dispatcher = mission.dispatcher
    first, second = dispatcher.logbook.of_kind(EntryKind.MENSCH_AUFGABE)
    back_first, back_second = dispatcher.logbook.of_kind(EntryKind.RUECKZUG)
    assert back_first.satz == (
        "Angebot für T4 an Mira zurückgezogen, weil Mira binnen 120 s nicht geantwortet hat."
    )
    assert 120.0 < back_first.t - first.t <= 121.0  # checked once a second
    assert second.t == back_first.t
    assert "Mira binnen 120 s nicht geantwortet hat" in second.grund
    assert 120.0 < back_second.t - second.t <= 121.0
    assert [m["art"] for m in _human_messages(mission, "m1", "task")] == ["angebot", "zurueckgezogen"]
    assert [m["art"] for m in _human_messages(mission, "m2", "task")] == ["angebot", "zurueckgezogen"]
    (meldung,) = dispatcher.meldungen
    assert meldung.data["ursache"] == "kein_mensch_uebernimmt"
    assert "(Mira: nicht reagiert; Jonas: nicht reagiert)" in meldung.satz
    assert dispatcher.board.get("T4").status is TaskStatus.BLOCKIERT
    assert not mission.scene.humans["m1"].beschaeftigt  # the withdrawn offer is gone from the device
    _checks_pass(mission)


def test_an_answer_to_a_withdrawn_offer_is_refused_on_the_device_and_changes_nothing():
    mission = _mission(Verhalten.BILDSCHIRM)
    mission.run(200.0)  # Mira's offer was withdrawn at 181 s, Jonas is asked now
    with pytest.raises(MenschFehler, match="Mira hat kein offenes Angebot für T4"):
        mission.scene.humans["m1"].antworte("T4", "angenommen")
    assert mission.dispatcher.aufgaben["T4"].mensch == "m2"


def test_accepted_but_not_done_within_900_seconds_is_taken_back_and_reported():
    mission = _mission(Verhalten.BILDSCHIRM, done_timeout_s=900.0)
    mission.run(70.0)
    mira = mission.scene.humans["m1"]
    mira.antworte("T4", Antwort.ANGENOMMEN)
    mission.run(300.0)
    assert mira.phase == "abgestellt"  # she did everything, she just never reports it
    assert mission.scene.world.items["K4"] == "L-A"
    assert mission.dispatcher.board.get("T4").status is TaskStatus.MENSCH_ARBEITET
    mission.run_until_done()
    dispatcher = mission.dispatcher
    (back,) = dispatcher.logbook.of_kind(EntryKind.RUECKZUG)
    assert back.satz == (
        "T4 wird Mira entzogen, weil Mira angenommen, aber binnen 900 s nicht „erledigt“ gemeldet hat."
    )
    assert 900.0 < back.t - dispatcher.aufgaben["T4"].angebote[0].ergebnis_t <= 901.0
    (meldung,) = dispatcher.meldungen
    assert meldung.data["ursache"] == "bergung_ueberfaellig"
    assert meldung.satz.startswith(
        "Leitstand gefragt: T4 (K4 von H2-B nach Lager) kann nicht ausgeführt werden"
    )
    assert "bitte nachsehen" in meldung.satz
    assert dispatcher.board.get("T4").status is TaskStatus.BLOCKIERT
    assert dispatcher.idle()
    assert not mira.beschaeftigt
    _checks_pass(mission)


# --------------------------------------------------------------------------------------------- the buttons
def test_erledigt_is_only_accepted_once_the_crate_really_stands_in_a_bay():
    mission = _mission(Verhalten.BILDSCHIRM)
    mission.run(70.0)
    mira = mission.scene.humans["m1"]
    with pytest.raises(MenschFehler, match="Mira hat die Aufgabe T4 nicht angenommen"):
        mira.antworte("T4", "erledigt")
    mira.antworte("T4", "angenommen")
    mission.run(80.0)
    assert mira.phase == "unterwegs"
    with pytest.raises(MenschFehler, match="Mira hat K4 noch nicht abgestellt"):
        mira.antworte("T4", "erledigt")
    with pytest.raises(MenschFehler, match="Die Antwort muss"):
        mira.antworte("T4", "vielleicht")
    mission.run(300.0)
    assert mira.phase == "abgestellt"
    with pytest.raises(MenschFehler, match="K4 steht schon in L-A"):
        mira.antworte("T4", "geht_nicht")
    mira.antworte("T4", "erledigt")
    mission.run(301.0)
    assert mission.dispatcher.board.get("T4").status is TaskStatus.ERLEDIGT
    assert not mira.beschaeftigt
    mission.run_until_done()
    assert {task.status for task in mission.dispatcher.board} == {TaskStatus.ERLEDIGT}
    _checks_pass(mission)


def test_geht_nicht_after_accepting_sends_the_person_back_and_the_next_one_takes_over():
    mission = _mission(Verhalten.BILDSCHIRM)
    mission.run(70.0)
    mira, jonas = mission.scene.humans["m1"], mission.scene.humans["m2"]
    mira.antworte("T4", "angenommen")
    mission.run(80.0)
    mira.antworte("T4", "geht_nicht", "Knie")
    with pytest.raises(MenschFehler, match="Mira hat T4 bereits abgegeben"):
        mira.antworte("T4", "geht_nicht")
    mission.run(81.0)
    dispatcher = mission.dispatcher
    assert dispatcher.logbook.of_kind(EntryKind.ANTWORT)[-1].text == "Mira meldet zu T4: geht nicht (Knie)"
    assert dispatcher.aufgaben["T4"].mensch == "m2"
    jonas.antworte("T4", "angenommen")
    mission.run(400.0)
    assert not mira.beschaeftigt
    assert not mission.scene.world.entities["m1"].off_path  # she walked back to the footpath
    assert mission.scene.world.items["K4"].startswith("L-")
    jonas.antworte("T4", "erledigt")
    mission.run_until_done()
    assert dispatcher.board.get("T4").status is TaskStatus.ERLEDIGT
    assert dispatcher.board.get("T4").mensch == "m2"
    _checks_pass(mission)


def test_with_the_crate_in_hand_geht_nicht_is_refused():
    mission = _mission(Verhalten.BILDSCHIRM)
    mission.run(70.0)
    mira = mission.scene.humans["m1"]
    mira.antworte("T4", "angenommen")
    for _ in range(400):
        mission.run(mission.scene.sim.now + 0.5)
        if mira.phase == "traegt":
            break
    assert mira.phase == "traegt"
    with pytest.raises(MenschFehler, match="Mira trägt K4 bereits"):
        mira.antworte("T4", "geht_nicht")
    states = _human_messages(mission, "m1", "state")
    assert states[-1]["task"] == {"taskId": "T4", "phase": "traegt"}
    assert states[-1]["loads"] == ["K4"]
    assert "task" not in states[0]  # without a task the message is the one of the MVP
    # the dispatcher's books follow: the crate is with Mira, no longer on the dead robot
    mission.run(mission.scene.sim.now + 1.5)
    snapshot = mission.dispatcher.snapshot()
    assert snapshot["inventory"]["K4"] == "@m1"
    assert next(robot for robot in snapshot["robots"] if robot["id"] == "atlas-2")["loads"] == []
    assert next(human for human in snapshot["humans"] if human["id"] == "m1")["loads"] == ["K4"]


# --------------------------------------------------------------------------------------------- the world
def test_the_physics_of_walking_off_the_path_and_taking_a_crate():
    mission = _mission(Verhalten.BILDSCHIRM)
    mission.run(70.0)
    world = mission.scene.world
    # a robot cannot leave the paths; a person standing in a bay has to step out first
    with pytest.raises(WorldError, match="only people walk off the paths"):
        world.leave_path("atlas-1", 0.0, 0.0, 1.0)
    # nobody takes a crate from afar, or from a robot that has not broken down
    assert world.take_from("K4", "atlas-2", "m2", REACH_M) is False
    assert world.items["K4"] == "@atlas-2"
    carrier = next(e for e in world.entities.values() if e.frozen_at is None and world.carried(e.id))
    item = world.carried(carrier.id)[0]
    assert world.take_from(item, carrier.id, "m1", 1000.0) is False
    assert world.items[item] == f"@{carrier.id}"


def test_the_snapshot_for_the_screen_carries_the_task_the_person_and_the_sentence():
    mission = _mission(Verhalten.BILDSCHIRM)
    mission.run(70.0)
    snapshot = mission.dispatcher.snapshot()
    assert next(robot for robot in snapshot["robots"] if robot["id"] == "atlas-2")["loads"] == ["K4"]
    (aufgabe,) = snapshot["menschAufgaben"]
    assert (aufgabe["task"], aufgabe["mensch"], aufgabe["menschName"], aufgabe["status"]) == (
        "T4",
        "m1",
        "Mira",
        "gefragt",
    )
    assert aufgabe["anleitung"] == ANLEITUNG
    task = next(task for task in snapshot["tasks"] if task["id"] == "T4")
    assert (task["status"], task["mensch"], task["anleitung"]) == ("Mensch gefragt", "m1", ANLEITUNG)
    mira = next(human for human in snapshot["humans"] if human["id"] == "m1")
    assert mira["aufgabe"] == {"taskId": "T4", "phase": "angeboten"}
