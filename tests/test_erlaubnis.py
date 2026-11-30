"""Goals given as checked plans: tasks, the permission rule, and what a person's answer does."""

from __future__ import annotations

from functools import partial

import pytest

from simclock import Priority
from tally import audit
from tally.dispatch.dispatcher import PlanKonflikt
from tally.dispatch.erlaubnis import RISIKO_ZIELORTE, risiko
from tally.dispatch.logbook import EntryKind
from tally.dispatch.tasks import TaskKind, TaskStatus
from tally.mission import build_mission
from tally.planner.plan import Schritt
from tally.sim.failures import Failure
from tally.sim.robot import FailureKind

SCHLEUSE = ("S-A",)
QUELLE = "ein Test"


def _mission(**kwargs):
    return build_mission(3, with_failure=False, goal=None, **kwargs)


def _later(mission, t, action):
    mission.scene.sim.at(t, Priority.BRAIN, action)


def _checks_pass(mission):
    logbook = mission.dispatcher.logbook.to_dicts()
    assert audit.unexplained_messages(mission.scene.trace, logbook) == []
    assert audit.unexplained_task_changes(mission.dispatcher.board.to_dicts(), logbook) == []
    assert audit.decisions_without_reason(logbook) == []
    assert audit.occupancy_violations(mission.scene.trace, mission.scene.site.to_dict()) == []
    assert audit.orders_without_permission(mission.scene.trace, logbook, SCHLEUSE) == []


def test_the_permission_rule_is_a_table_and_the_model_can_only_add_to_it():
    assert set(RISIKO_ZIELORTE) == {"Schleuse"}
    assert risiko(Schritt("bringen", kiste="K1", nach="Lager")) is None
    assert risiko(Schritt("pruefen", zone="Schleuse")) is None  # looking is harmless
    assert "nicht umkehrbar" in risiko(Schritt("bringen", kiste="K1", nach="Schleuse"))
    assert "nicht umkehrbar" in risiko(Schritt("raeumen", von="Halle 2", nach="Schleuse"))
    flagged = Schritt(
        "bringen", kiste="K1", nach="Lager", riskant_laut_modell=True, risiko_grund="Kiste ist schwer"
    )
    assert risiko(flagged) == "das Sprachmodell den Schritt als riskant einstuft (Kiste ist schwer)"
    # a model that calls the airlock harmless changes nothing
    assert "nicht umkehrbar" in risiko(
        Schritt("bringen", kiste="K1", nach="Schleuse", riskant_laut_modell=False)
    )


def test_the_planner_knows_the_zones_for_crates_and_where_each_crate_lies():
    welt = _mission().dispatcher.weltwissen()
    assert list(welt.zonen) == ["Halle 1", "Halle 2", "Lager", "Schleuse", "Werkstatt"]  # no parking spots
    assert welt.kisten == {f"K{n}": "Halle 2" for n in range(1, 9)}
    assert "Ausgang nach draußen" in welt.zonen["Schleuse"]


def test_a_plan_becomes_tasks_and_the_goal_entry_says_how_the_sentence_was_understood():
    mission = _mission()
    plan = [Schritt("raeumen", von="Halle 2", nach="Lager"), Schritt("pruefen", zone="Halle 1")]
    goal = mission.dispatcher.submit_plan(
        "Halle 2 bis heute Abend leer räumen und Halle 1 prüfen", plan, quelle=QUELLE, frist="bis heute Abend"
    )
    tasks = list(mission.dispatcher.board)
    assert [t.kind for t in tasks] == [TaskKind.TRANSPORT] * 8 + [TaskKind.INSPECT] * 2
    assert tasks[8].depends_on == tuple(f"T{n}" for n in range(1, 9))  # the check that ends "raeumen"
    assert tasks[9].depends_on == tuple(f"T{n}" for n in range(1, 10))  # "pruefen" waits for all before it
    assert goal.tasks == tuple(t.id for t in tasks)
    entry = next(iter(mission.dispatcher.logbook))
    assert entry.satz == (
        "Ziel Z1 angenommen: „Halle 2 bis heute Abend leer räumen und Halle 1 prüfen“, verstanden als: "
        "Halle 2 räumen, alles nach Lager; Halle 1 kontrollieren (8 Transportaufgaben, 2 Kontrollen); "
        "die Frist „bis heute Abend“ ist notiert, wird aber nicht eingeplant, weil ein Test den Satz so "
        "übersetzt hat und die Prüfung alle genannten Orte und Kisten kennt."
    )
    assert mission.dispatcher.freigaben == {}
    mission.run_until_done()
    assert {t.status for t in mission.dispatcher.board} == {TaskStatus.ERLEDIGT}
    assert mission.scene.world.items_in_zone("Lager") == [f"K{n}" for n in range(1, 9)]
    assert mission.dispatcher.board.get("T10").note == "leer"
    _checks_pass(mission)


def test_nothing_drives_to_the_airlock_before_a_person_agrees_and_everything_else_starts_at_once():
    mission = _mission()
    plan = [Schritt("bringen", kiste="K1", nach="Werkstatt"), Schritt("bringen", kiste="K2", nach="Schleuse")]
    mission.dispatcher.submit_plan("Bring K1 in die Werkstatt und K2 zur Schleuse.", plan, quelle=QUELLE)
    (freigabe,) = mission.dispatcher.freigaben.values()
    assert (freigabe.id, freigabe.tasks, freigabe.status) == ("E1", ("T2",), "offen")
    (anfrage,) = mission.dispatcher.logbook.of_kind(EntryKind.ANFRAGE)
    assert anfrage.satz == (
        "Erlaubnis E1 angefragt für: K2 nach Schleuse bringen (T2); bis dahin wird dafür nichts gefahren, weil "
        "Ausschleusen nicht umkehrbar ist: was in der Schleuse abgestellt wird, verlässt die Basis."
    )
    assert mission.dispatcher.board.get("T2").status is TaskStatus.WARTET
    mission.run(300.0)
    assert mission.dispatcher.board.get("T1").status is TaskStatus.ERLEDIGT  # the harmless step did not wait
    assert mission.dispatcher.board.get("T2").status is TaskStatus.WARTET
    assert mission.scene.world.items["K2"] == "H2-A"
    assert not mission.dispatcher.idle()  # an open question keeps the mission open
    orders = audit.messages(mission.scene.trace, "order", sender="einsatzleiter")
    assert not any("S-A" in {n["nodeId"] for n in o["payload"]["nodes"]} for o in orders)
    mission.dispatcher.erlaube("E1", "Mira")
    mission.run_until_done()
    assert mission.scene.world.items["K2"] == "S-A"
    assert mission.dispatcher.board.get("T2").status is TaskStatus.ERLEDIGT
    (answer,) = mission.dispatcher.logbook.of_kind(EntryKind.ERLAUBNIS)
    assert answer.satz == "Erlaubnis E1 erteilt von Mira: K2 nach Schleuse bringen; T2 ist freigegeben."
    assert (freigabe.status, freigabe.von, freigabe.beantwortet_t) == ("erteilt", "Mira", 300.0)
    assert [c.status for c in mission.dispatcher.board.get("T2").history] == [
        TaskStatus.WARTET,
        TaskStatus.OFFEN,
        TaskStatus.ZUGETEILT,
        TaskStatus.ERLEDIGT,
    ]
    _checks_pass(mission)


def test_a_refusal_drops_the_step_for_good():
    mission = _mission()
    mission.dispatcher.submit_plan(
        "K6 ausschleusen.", [Schritt("bringen", kiste="K6", nach="Schleuse")], quelle=QUELLE
    )
    _later(mission, 40.0, partial(mission.dispatcher.verweigere, "E1", "Jonas"))
    end = mission.run_until_done()
    assert end < 200.0
    task = mission.dispatcher.board.get("T1")
    assert (task.status, task.note) == (TaskStatus.ABGELEHNT, "von Jonas nicht erlaubt")
    assert mission.scene.world.items["K6"] == "H2-B"
    assert audit.messages(mission.scene.trace, "order", sender="einsatzleiter") == []
    texts = [e.text for e in mission.dispatcher.logbook]
    assert "Erlaubnis E1 verweigert von Jonas: K6 nach Schleuse bringen; T1 wird nicht ausgeführt" in texts
    assert texts[-1] == "Ziel Z1 abgeschlossen: 0 von 1 Aufgaben erledigt, 1 nicht erlaubt"
    with pytest.raises(ValueError, match="bereits verweigert"):
        mission.dispatcher.erlaube("E1", "Mira")
    with pytest.raises(KeyError, match="unbekannte Erlaubnis-Anfrage"):
        mission.dispatcher.erlaube("E9", "Mira")
    _checks_pass(mission)


def test_clearing_a_hall_into_the_airlock_asks_once_for_all_crates_but_not_for_the_final_check():
    mission = _mission()
    mission.dispatcher.submit_plan(
        "Halle 2 ausschleusen", [Schritt("raeumen", von="Halle 2", nach="Schleuse")], quelle=QUELLE
    )
    (freigabe,) = mission.dispatcher.freigaben.values()
    assert freigabe.tasks == tuple(f"T{n}" for n in range(1, 9))
    assert mission.dispatcher.board.get("T9").status is TaskStatus.OFFEN  # the check, waiting for its turn
    _later(mission, 10.0, partial(mission.dispatcher.verweigere, "E1", "Mira"))
    mission.run_until_done()
    assert mission.dispatcher.board.get("T9").note == "nicht leer: K1, K2, K3, K4, K5, K6, K7, K8"
    assert mission.scene.world.items_in_zone("Schleuse") == []
    _checks_pass(mission)


def test_a_step_the_model_marked_as_risky_waits_too():
    mission = _mission()
    step = Schritt(
        "bringen", kiste="K3", nach="Lager", riskant_laut_modell=True, risiko_grund="Kiste könnte kippen"
    )
    mission.dispatcher.submit_plan("Bring K3 vorsichtig ins Lager.", [step], quelle=QUELLE)
    (anfrage,) = mission.dispatcher.logbook.of_kind(EntryKind.ANFRAGE)
    assert anfrage.grund == "das Sprachmodell den Schritt als riskant einstuft (Kiste könnte kippen)"
    _later(mission, 5.0, partial(mission.dispatcher.erlaube, "E1", "Mira"))
    mission.run_until_done()
    assert mission.scene.world.items["K3"].startswith("L-")
    _checks_pass(mission)


def test_a_goal_that_was_not_understood_changes_nothing_and_asks_back():
    mission = _mission()
    entry = mission.dispatcher.reject_goal(
        "Koch mir einen Kaffee.",
        "das Sprachmodell es nicht in Schritte übersetzen konnte (Das kann ich nicht.)",
        "Das kann ich nicht.",
    )
    assert entry.kind is EntryKind.RUECKFRAGE
    assert entry.satz == (
        "Ziel nicht angenommen: „Koch mir einen Kaffee.“; es wird nichts ausgeführt, weil das Sprachmodell es "
        "nicht in Schritte übersetzen konnte (Das kann ich nicht.)."
    )
    mission.run(60.0)
    assert len(mission.dispatcher.board) == 0
    assert mission.dispatcher.goals == {}
    assert audit.messages(mission.scene.trace, sender="einsatzleiter") == []
    assert mission.dispatcher.snapshot()["rueckfragen"][0]["data"]["rueckfrage"] == "Das kann ich nicht."
    assert mission.dispatcher.idle()


def test_permission_survives_a_breakdown_the_reassigned_robot_needs_no_second_yes():
    mission = build_mission(3, goal=None, failures=[Failure("mule-2", 65.0, FailureKind.SILENT)])
    mission.dispatcher.submit_plan(
        "K1 ausschleusen.", [Schritt("bringen", kiste="K1", nach="Schleuse")], quelle=QUELLE
    )
    _later(mission, 60.0, partial(mission.dispatcher.erlaube, "E1", "Mira"))
    mission.run_until_done()
    assigned = [
        e.robot for e in mission.dispatcher.logbook.of_kind(EntryKind.ZUTEILUNG, EntryKind.NEUVERGABE)
    ]
    assert assigned[0] == "mule-2"
    assert len(assigned) == 2  # given again after the breakdown, to another robot
    assert mission.scene.world.items["K1"] == "S-A"
    assert len(mission.dispatcher.freigaben) == 1
    _checks_pass(mission)


def test_the_checker_catches_an_airlock_order_without_or_before_permission():
    mission = _mission()
    mission.dispatcher.submit_plan(
        "K1 ausschleusen.", [Schritt("bringen", kiste="K1", nach="Schleuse")], quelle=QUELLE
    )
    _later(mission, 20.0, partial(mission.dispatcher.erlaube, "E1", "Mira"))
    mission.run_until_done()
    logbook = mission.dispatcher.logbook.to_dicts()
    assert audit.orders_without_permission(mission.scene.trace, logbook, SCHLEUSE) == []
    without = [e for e in logbook if e["kind"] != "Erlaubnis"]
    assert "without permission" in audit.orders_without_permission(mission.scene.trace, without, SCHLEUSE)[0]
    late = [dict(e, t=e["t"] + 1000.0) if e["kind"] == "Erlaubnis" else e for e in logbook]
    assert "before the permission" in audit.orders_without_permission(mission.scene.trace, late, SCHLEUSE)[0]
    assert (
        audit.orders_without_permission(mission.scene.trace, without, ("L-A",)) == []
    )  # only risky nodes count


def test_a_crate_is_never_moved_by_two_tasks_at_once():
    mission = _mission()
    dispatcher = mission.dispatcher
    dispatcher.submit_plan(
        "K6 ausschleusen.", [Schritt("bringen", kiste="K6", nach="Schleuse")], quelle=QUELLE
    )
    before = (len(dispatcher.board), len(dispatcher.logbook), len(dispatcher.goals))
    with pytest.raises(PlanKonflikt, match="K6 bereits von Aufgabe T1 bewegt wird"):
        dispatcher.submit_plan("K6 ins Lager", [Schritt("bringen", kiste="K6", nach="Lager")], quelle=QUELLE)
    twice = [Schritt("bringen", kiste="K1", nach="Lager"), Schritt("bringen", kiste="K6", nach="Lager")]
    with pytest.raises(PlanKonflikt, match="K6 bereits von Aufgabe T1 bewegt wird"):
        dispatcher.submit_plan("K1 und K6 ins Lager", twice, quelle=QUELLE)
    assert (
        len(dispatcher.board),
        len(dispatcher.logbook),
        len(dispatcher.goals),
    ) == before  # nothing half-done
    # clearing the hall leaves the crate alone that is already spoken for, and says so
    dispatcher.submit_plan("Halle 2 räumen", [Schritt("raeumen", von="Halle 2", nach="Lager")], quelle=QUELLE)
    transports = [t for t in dispatcher.board if t.kind is TaskKind.TRANSPORT]
    assert sorted(t.item for t in transports) == sorted(f"K{n}" for n in range(1, 9))  # each crate once
    entry = dispatcher.logbook.of_kind(EntryKind.ZIEL)[-1]
    assert "(7 Transportaufgaben, 1 Kontrolle); K6 wird schon von einer anderen Aufgabe bewegt" in entry.text
    _later(mission, 30.0, partial(dispatcher.erlaube, "E1", "Mira"))
    mission.run_until_done()
    assert mission.scene.world.items["K6"] == "S-A"
    assert len(mission.scene.world.items_in_zone("Lager")) == 7
    assert dispatcher.meldungen == []
    with pytest.raises(PlanKonflikt, match="K6 schon in Schleuse liegt"):
        dispatcher.submit_plan(
            "K6 ausschleusen.", [Schritt("bringen", kiste="K6", nach="Schleuse")], quelle=QUELLE
        )
    _checks_pass(mission)
