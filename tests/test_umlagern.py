"""Phase 9: a robot breaks down inside a pick-up bay; people carry the crates out, robots take them on.

The scene: acceptance fleet, seed 25. Atlas 2 breaks down at 27 s inside H2-A, where K1, K2 and K3 stand.
"""

from __future__ import annotations

import pytest

from tally import audit
from tally.dispatch.logbook import EntryKind
from tally.dispatch.menschen import AufgabeStatus
from tally.dispatch.tasks import TaskStatus
from tally.mission import build_mission
from tally.scenario import ACCEPTANCE_FLEET
from tally.sim.human import REACH_M, Verhalten
from tally.web.leitstand import Leitstand, spiele_nach

SEED = 25


def _mission(**kwargs):
    return build_mission(SEED, fleet=ACCEPTANCE_FLEET, **kwargs)


def _checks_pass(mission) -> None:
    logbook = mission.dispatcher.logbook.to_dicts()
    assert audit.unexplained_messages(mission.scene.trace, logbook) == []
    assert audit.unexplained_task_changes(mission.dispatcher.board.to_dicts(), logbook) == []
    assert audit.decisions_without_reason(logbook) == []
    assert audit.occupancy_violations(mission.scene.trace, mission.scene.site.to_dict()) == []


def test_up_to_phase_8_the_crates_in_the_blocked_bay_were_only_reported():
    mission = _mission(relocation=False)
    mission.run_until_done()
    dispatcher = mission.dispatcher
    assert mission.scene.world.entities["atlas-2"].node == "H2-A"
    assert [m.data["ursache"] for m in dispatcher.meldungen] == ["abholort_gesperrt"] * 3
    assert dispatcher.meldungen[0].satz == (
        "Mensch gefragt: T1 (K1 von H2-A nach Lager) kann nicht ausgeführt werden, weil der Abholort H2-A "
        "durch den ausgefallenen Atlas 2 gesperrt ist."
    )
    assert len(mission.scene.world.items_in_zone("Lager")) == 5
    assert dispatcher.aufgaben == {}


def test_people_carry_the_crates_into_the_neighbouring_bay_and_robots_take_them_from_there():
    mission = _mission()
    end = mission.run_until_done()
    dispatcher, world = mission.dispatcher, mission.scene.world
    assert dispatcher.meldungen == []
    assert len(world.items_in_zone("Lager")) == 8
    assert {task.status for task in dispatcher.board} == {TaskStatus.ERLEDIGT}
    offers = dispatcher.logbook.of_kind(EntryKind.MENSCH_AUFGABE)
    assert len(offers) == 3  # one task per crate
    assert offers[0].satz == (
        "T1 (K1 von H2-A nach Lager) geht an Mira: „Mira: Geh zu H2-A, nimm K1 aus dem Stellplatz, bring sie "
        "nach H2-B (Halle 2).“, weil der Abholort H2-A durch den ausgefallenen Atlas 2 gesperrt ist, kein "
        "Roboter K1 dort holen kann und Mira der nächste freie Mensch ist (23 m Fußweg; Jonas wäre 63 m "
        "entfernt)."
    )
    # the second crate goes to the other person at once, the third to whoever is free first
    assert [offer.data["chosen"] for offer in offers] == ["m1", "m2", "m1"]
    assert offers[1].t == offers[0].t
    assert "Jonas der einzige freie Mensch ist" in offers[1].grund
    moved = [e.text for e in dispatcher.logbook.of_kind(EntryKind.ANTWORT) if "umgelagert" in e.text]
    assert moved == [
        "Mira hat K1 von H2-A nach H2-B umgelagert; T1 ist wieder offen für einen Roboter",
        "Jonas hat K2 von H2-A nach H2-B umgelagert; T2 ist wieder offen für einen Roboter",
        "Mira hat K3 von H2-A nach H2-B umgelagert; T3 ist wieder offen für einen Roboter",
    ]
    task = dispatcher.board.get("T1")
    assert [(c.status.value, c.robot, c.mensch) for c in task.history] == [
        ("offen", None, None),
        ("zugeteilt", "atlas-2", None),  # Atlas 2 was on its way to fetch K1 when it broke down in the bay
        ("offen", None, None),
        ("Mensch gefragt", None, "m1"),
        ("Mensch arbeitet", None, "m1"),
        ("offen", None, None),  # carried out of the blocked bay: a robot can fetch it now
        ("zugeteilt", task.robot, None),
        ("erledigt", task.robot, None),
    ]
    assert task.robot in ("atlas-1", "mule-1")
    assert (task.source, task.title) == ("H2-B", "K1 von H2-B nach Lager")
    assert all(
        a.status is AufgabeStatus.ERLEDIGT and a.art == "umlagern" for a in dispatcher.aufgaben.values()
    )
    assert end < 1500.0
    assert dispatcher.idle()
    _checks_pass(mission)


def test_the_person_stands_beside_the_blocked_bay_and_never_crosses_a_lane():
    mission = _mission()
    mission.run_until_done()
    trace, site = mission.scene.trace, mission.scene.site
    taken = trace.of_kind("taken")
    assert [(e["item"], e["node"]) for e in taken] == [("K1", "H2-A"), ("K2", "H2-A"), ("K3", "H2-A")]
    assert all(e["distance_m"] <= REACH_M for e in taken)
    assert mission.scene.world.occupant("H2-A") == "atlas-2"  # the dead robot still lies there
    for walk in trace.of_kind("free_depart"):
        assert (
            walk["node"] == "F-H2-A"
        )  # off the footpath only between the footpath and the bay in front of it
        assert {(walk["x0"], walk["y0"]), (walk["x"], walk["y"])} == {
            site.position("F-H2-A"),
            site.position("H2-A"),
        }
    # afterwards a robot picked each of them up in H2-B and dropped it in the store
    picks = {e["item"]: e["node"] for e in trace.of_kind("pick") if e["item"] in ("K1", "K2", "K3")}
    assert picks == {"K1": "H2-B", "K2": "H2-B", "K3": "H2-B"}
    assert audit.near_misses(trace, site.to_dict(), limit_m=2.0) == []


def test_nobody_takes_a_crate_from_a_bay_they_do_not_stand_beside():
    mission = _mission(verhalten=Verhalten.BILDSCHIRM)
    mission.run(40.0)
    world = mission.scene.world
    assert world.items["K1"] == "H2-A"
    assert world.take_at("K1", "H2-A", "m2", REACH_M) is False  # Jonas is far away
    assert world.take_at("K4", "H2-A", "m1", 1000.0) is False  # K4 does not stand there
    assert world.items["K1"] == "H2-A"


def test_if_nobody_takes_the_task_the_control_room_is_told_with_the_same_cause():
    mission = _mission(verhalten=Verhalten.ALLE_LEHNEN_AB)
    mission.run_until_done()
    dispatcher = mission.dispatcher
    assert [m.data["ursache"] for m in dispatcher.meldungen] == ["abholort_gesperrt"] * 3
    by_task = {m.task: m.satz for m in dispatcher.meldungen}
    assert sorted(by_task) == ["T1", "T2", "T3"]
    assert by_task["T1"].startswith(
        "Leitstand gefragt: T1 (K1 von H2-A nach Lager) kann nicht ausgeführt werden, weil der Abholort H2-A "
        "durch den ausgefallenen Atlas 2 gesperrt ist und kein Mensch K1 umlagert ("
    )
    assert "geht nicht" in by_task["T1"]
    assert {dispatcher.board.get(task).status for task in ("T1", "T2", "T3")} == {TaskStatus.BLOCKIERT}
    assert len(mission.scene.world.items_in_zone("Lager")) == 5
    assert dispatcher.board.all_terminal()
    assert dispatcher.idle()
    _checks_pass(mission)


@pytest.mark.timeout(60)
def test_accepted_but_never_finished_is_taken_back_and_reported_with_the_same_cause():
    mission = _mission(verhalten=Verhalten.BILDSCHIRM, done_timeout_s=200.0, accept_timeout_s=30.0)
    mission.run(40.0)
    mission.scene.humans["m1"].antworte("T1", "angenommen")
    mission.run_until_done()
    dispatcher = mission.dispatcher
    overdue = [m for m in dispatcher.meldungen if "angenommen, aber nicht abgeschlossen" in m.satz]
    assert len(overdue) == 1
    assert overdue[0].data["ursache"] == "abholort_gesperrt"
    assert overdue[0].task == "T1"
    assert dispatcher.board.all_terminal()


def test_a_session_remembers_whether_crates_are_relocated_and_old_recordings_replay_without():
    leitstand = Leitstand(0)
    assert leitstand.sitzung()["umlagern"] is True
    alt = {**leitstand.sitzung(), "ende_t": 1.0}
    del alt["umlagern"]  # a recording made before phase 9
    assert spiele_nach(alt).mission.dispatcher.relocation is False
    assert spiele_nach({**alt, "umlagern": True}).mission.dispatcher.relocation is True
    assert Leitstand(0, aufgaben_fuer_menschen=False).mission.dispatcher.relocation is False
