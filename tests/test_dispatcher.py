"""The Einsatzleiter: allocation, breakdown handling, rerouting, escalation and the logbook."""

from __future__ import annotations

import pytest

from simclock import Simulation
from tally import audit
from tally.dispatch.logbook import EntryKind, Logbook, LogbookError
from tally.dispatch.tasks import Task, TaskBoard, TaskKind, TaskStatus
from tally.mission import build_mission
from tally.sim.failures import Failure
from tally.sim.robot import FailureKind

SEED = 7


def _mission(*failures: Failure, **kwargs):
    mission = build_mission(SEED, failures=list(failures), **kwargs)
    return mission


def _kinds(mission) -> list[str]:
    return [entry.kind.value for entry in mission.dispatcher.logbook]


def _checks_pass(mission) -> None:
    logbook = mission.dispatcher.logbook.to_dicts()
    assert audit.unexplained_messages(mission.scene.trace, logbook) == []
    assert audit.unexplained_task_changes(mission.dispatcher.board.to_dicts(), logbook) == []
    assert audit.decisions_without_reason(logbook) == []
    assert audit.occupancy_violations(mission.scene.trace, mission.scene.site.to_dict()) == []


def test_goal_is_split_into_one_transport_per_crate_and_a_final_check():
    mission = _mission()
    tasks = list(mission.dispatcher.board)
    assert [task.id for task in tasks] == [f"T{n}" for n in range(1, 10)]
    assert [task.item for task in tasks[:8]] == [f"K{n}" for n in range(1, 9)]
    assert {task.kind for task in tasks[:8]} == {TaskKind.TRANSPORT}
    assert (tasks[8].kind, tasks[8].zone, tasks[8].depends_on) == (
        TaskKind.INSPECT,
        "Halle 2",
        tuple(f"T{n}" for n in range(1, 9)),
    )
    first = next(iter(mission.dispatcher.logbook))
    assert first.kind is EntryKind.ZIEL
    assert first.satz == (
        "Ziel Z1 angenommen: Halle 2 räumen, alles nach Lager (8 Transportaufgaben, 1 Kontrolle), "
        "weil laut Bestand 8 Kisten in Halle 2 liegen."
    )
    assert mission.goal.tasks == tuple(task.id for task in tasks)


def test_without_breakdown_everything_is_delivered_checked_and_parked():
    mission = _mission()
    end = mission.run_until_done()
    assert end < 1200.0
    dispatcher = mission.dispatcher
    assert {task.status for task in dispatcher.board} == {TaskStatus.ERLEDIGT}
    assert mission.scene.world.items_in_zone("Lager") == [f"K{n}" for n in range(1, 9)]
    assert mission.scene.world.items_in_zone("Halle 2") == []
    assert dispatcher.board.get("T9").note == "leer"
    assert dispatcher.inventory == mission.scene.world.items  # belief matches the truth
    assert {view.state.last_node_id for view in dispatcher.robots.values()} == {"P1", "P2", "P3", "P4", "P5"}
    assert dispatcher.claims == {}
    assert dispatcher.blocked == {}
    assert dispatcher.meldungen == []
    kinds = _kinds(mission)
    assert kinds.count("Zuteilung") == 9
    assert kinds.count("Erledigt") == 9
    assert not {"Ausfall", "Neuvergabe", "Umleitung", "Sperrung", "Meldung"} & set(kinds)
    assert list(dispatcher.logbook)[-1].text == "Ziel Z1 abgeschlossen: 9 von 9 Aufgaben erledigt"
    assert mission.goal.done
    _checks_pass(mission)


def test_first_round_gives_each_task_to_the_fastest_free_robot_and_says_so():
    mission = _mission()
    mission.run(1.0)
    entries = mission.dispatcher.logbook.of_kind(EntryKind.ZUTEILUNG)
    assert [(e.task, e.robot) for e in entries] == [("T1", "mule-2"), ("T4", "atlas-2"), ("T7", "atlas-1")]
    first = entries[0]
    assert first.satz.startswith(
        "T1 (K1 von H2-A nach Lager) geht an Mule 2, weil er von den freien Robotern am schnellsten"
    )
    candidates = first.data["candidates"]
    assert candidates[0]["robot"] == "mule-2"
    assert [c["etaS"] for c in candidates] == sorted(c["etaS"] for c in candidates)
    assert {c["robot"] for c in candidates} == {
        "atlas-1",
        "atlas-2",
        "mule-1",
        "mule-2",
    }  # the scout cannot carry
    # one robot per bay: the three pick bays and three drop bays are reserved, the fourth carrier waits
    assert sorted(mission.dispatcher.claims) == ["H2-A", "H2-B", "H2-C", "L-A", "L-B", "L-C"]
    assert mission.dispatcher.robots["mule-1"].order_id is None


def test_task_of_a_robot_that_breaks_down_before_loading_is_given_to_another_robot():
    mission = _mission(Failure("atlas-2", 10.0, FailureKind.SILENT))
    mission.run_until_done()
    dispatcher = mission.dispatcher
    failure = dispatcher.logbook.of_kind(EntryKind.AUSFALL)
    assert [(e.robot, e.task) for e in failure] == [("atlas-2", "T4")]
    assert failure[0].satz == "Atlas 2 gilt als ausgefallen, weil die Verbindung zu ihm abgebrochen ist."
    assert 10.0 < failure[0].t <= 10.0 + 7.6
    (again,) = dispatcher.logbook.of_kind(EntryKind.NEUVERGABE)
    assert (again.task, again.robot) == ("T4", "mule-1")
    assert again.text == "T4 (K4 von H2-B nach Lager) neu vergeben an Mule 1, vorher Atlas 2"
    assert again.t - failure[0].t <= 2.0
    task = dispatcher.board.get("T4")
    assert [c.status for c in task.history] == [
        TaskStatus.OFFEN,
        TaskStatus.ZUGETEILT,
        TaskStatus.OFFEN,
        TaskStatus.ZUGETEILT,
        TaskStatus.ERLEDIGT,
    ]
    assert task.earlier_robots == ["atlas-2"]
    assert mission.scene.world.items["K4"].startswith("L-")
    assert len(mission.scene.world.items_in_zone("Lager")) == 8
    closed = [e.data["node"] for e in dispatcher.logbook.of_kind(EntryKind.SPERRUNG)]
    assert set(closed) == set(dispatcher.blocked)
    assert set(closed) == set(
        mission.scene.trace.of_kind("robot_failed")[0]["blocks"]
    )  # exactly the truly blocked nodes
    assert dispatcher.meldungen == []
    # O14, the first way into Mule 1's parking spot P3, is closed: it gets home through the second one
    parked = [e for e in dispatcher.logbook.of_kind(EntryKind.PARKEN) if e.robot == "mule-1"]
    assert parked[-1].text == "Mule 1 fährt auf seinen Parkplatz P3"
    assert mission.scene.world.entities["mule-1"].node == "P3"
    assert again.grund.startswith("verwaiste Aufgaben Vorrang haben und er ")
    _checks_pass(mission)


def test_with_single_access_bays_a_robot_cut_off_from_its_own_spot_parks_on_a_spare_one():
    mission = _mission(
        Failure("atlas-2", 10.0, FailureKind.SILENT), second_access=False, prefer_orphans=False
    )
    mission.run_until_done()
    dispatcher = mission.dispatcher
    assert mission.scene.site.map_id == "basis-alpha-single-access"
    (again,) = dispatcher.logbook.of_kind(EntryKind.NEUVERGABE)
    assert (again.task, again.robot) == ("T4", "mule-1")
    assert again.grund.startswith("er als einziger freier Roboter")  # no priority rule in the old allocation
    parked = [e for e in dispatcher.logbook.of_kind(EntryKind.PARKEN) if e.robot == "mule-1"]
    assert parked[-1].text == "Mule 1 fährt auf den freien Parkplatz P2 statt auf seinen eigenen P3"
    assert parked[-1].grund.endswith("und P3 wegen einer Sperrung nicht mehr nutzbar ist")
    assert mission.scene.world.entities["mule-1"].node == "P2"
    assert len(mission.scene.world.items_in_zone("Lager")) == 8
    _checks_pass(mission)


def test_load_on_a_broken_down_robot_is_reported_to_a_person_not_reassigned():
    """The behaviour of the MVP. Since phase 7 a person gets a guided task instead (see
    test_menschen_aufgaben.py); the bare report remains for sites where people are given no tasks."""
    mission = _mission(Failure("atlas-2", 60.0, FailureKind.FATAL), human_tasks=False)
    mission.run_until_done()
    dispatcher = mission.dispatcher
    assert mission.scene.world.items["K4"] == "@atlas-2"
    (failure,) = dispatcher.logbook.of_kind(EntryKind.AUSFALL)
    assert failure.grund == "er einen schweren Fehler meldet (Antrieb ausgefallen, Roboter steht)"
    assert failure.t - 60.0 <= 0.05
    (meldung,) = dispatcher.meldungen
    assert meldung.kind is EntryKind.MELDUNG
    assert meldung.task == "T4"
    assert "K4 auf dem ausgefallenen Atlas 2" in meldung.satz
    assert meldung.satz.startswith(
        "Mensch gefragt: T4 (K4 von H2-B nach Lager) kann nicht ausgeführt werden, weil"
    )
    assert dispatcher.board.get("T4").status is TaskStatus.BLOCKIERT
    assert dispatcher.logbook.of_kind(EntryKind.NEUVERGABE) == []
    assert len(mission.scene.world.items_in_zone("Lager")) == 7
    assert dispatcher.board.get("T9").status is TaskStatus.ERLEDIGT  # the check still runs
    assert list(dispatcher.logbook)[-1].text == (
        "Ziel Z1 abgeschlossen: 8 von 9 Aufgaben erledigt, 1 blockiert und an einen Menschen gemeldet"
    )
    _checks_pass(mission)


def test_losing_the_only_inspector_blocks_the_check_and_says_why():
    mission = _mission(Failure("scout-1", 30.0, FailureKind.SILENT))
    mission.run_until_done()
    dispatcher = mission.dispatcher
    check = dispatcher.board.get("T9")
    assert check.status is TaskStatus.BLOCKIERT
    assert check.note == "kein einsatzfähiger Roboter mit der Fähigkeit Kontrolle mehr da ist"
    assert len(mission.scene.world.items_in_zone("Lager")) == 8
    assert dispatcher.blocked == {"P5": "scout-1"}
    _checks_pass(mission)


def test_robots_routed_across_a_closed_node_are_stopped_and_sent_another_way():
    mission = build_mission(
        7
    )  # the random breakdown of seed 7: Atlas 2, reported, while driving on the inner lane
    assert mission.failures[0].robot == "atlas-2"
    mission.run_until_done()
    dispatcher = mission.dispatcher
    reroutes = dispatcher.logbook.of_kind(EntryKind.UMLEITUNG)
    assert len(reroutes) == 2
    stop, onward = reroutes
    assert stop.text == "Mule 2 hält am nächsten Knoten an"
    assert "gesperrt ist" in stop.grund
    assert onward.text.startswith("Mule 2 setzt T5 auf einem anderen Weg fort")
    cancels = audit.messages(mission.scene.trace, "instantActions")
    assert [(e["sender"], e["payload"]["actions"][0]["actionType"]) for e in cancels] == [
        ("einsatzleiter", "cancelOrder")
    ]
    assert cancels[0]["payload"]["actions"][0]["actionDescriptor"] == stop.reference
    # after the stop no order of Mule 2 touches a closed node, and its task is finished all the same
    later = [
        e["payload"]
        for e in audit.messages(mission.scene.trace, "order")
        if e["t"] > stop.t and e["topic"].split("/")[3] == "mule-2"
    ]
    assert later
    for order in later:
        assert not {node["nodeId"] for node in order["nodes"]} & set(dispatcher.blocked)
    assert dispatcher.board.get("T5").status is TaskStatus.ERLEDIGT
    assert len(dispatcher.blocked) == 2  # it broke down between two nodes
    assert len(mission.scene.world.items_in_zone("Lager")) == 8
    _checks_pass(mission)


def test_without_the_brokers_last_will_the_watchdog_still_notices_the_silence():
    mission = _mission(Failure("atlas-2", 10.0, FailureKind.SILENT), last_will=False)
    mission.run_until_done()
    (failure,) = mission.dispatcher.logbook.of_kind(EntryKind.AUSFALL)
    assert failure.grund == "seit 12 s keine Zustandsmeldung von ihm kam"
    assert failure.data["erkanntDurch"] == "timeout"
    # at the first check at which the last state (sent before t = 10 s) is more than 12 s old
    assert 10.0 < failure.t <= 10.0 + 12.0 + 1.0 + 0.02
    assert failure.t > 10.0 + 7.6  # later than the last will would have been
    assert len(mission.scene.world.items_in_zone("Lager")) == 8
    _checks_pass(mission)


def test_a_dispatcher_that_ignores_breakdowns_leaves_the_task_hanging():
    mission = _mission(Failure("atlas-2", 10.0, FailureKind.SILENT), handle_failures=False)
    end = mission.run_until_done(max_s=1800.0)
    assert end == 1800.0
    dispatcher = mission.dispatcher
    assert dispatcher.logbook.of_kind(EntryKind.AUSFALL, EntryKind.NEUVERGABE) == []
    assert dispatcher.board.get("T4").status is TaskStatus.ZUGETEILT
    assert dispatcher.board.get("T9").status is TaskStatus.OFFEN
    assert mission.scene.world.items["K4"] == "H2-B"
    assert not mission.goal.done


def test_every_order_points_at_the_decision_behind_it():
    mission = _mission(Failure("atlas-2", 10.0, FailureKind.SILENT))
    mission.run_until_done()
    orders = audit.messages(mission.scene.trace, "order", sender="einsatzleiter")
    assert len(orders) >= 12
    for event in orders:
        seq = int(event["payload"]["orderDescription"].split("#")[1].split(":")[0])
        entry = mission.dispatcher.logbook.get(seq)
        assert entry.decision
        assert entry.robot == event["topic"].split("/")[3]
        assert entry.t == event["t"]
    ids = [event["payload"]["orderId"] for event in orders]
    assert ids == sorted(set(ids))  # unique, increasing


def test_the_checkers_notice_missing_and_wrong_references():
    mission = _mission()
    mission.run(60.0)
    logbook = mission.dispatcher.logbook.to_dicts()
    events = [dict(event) for event in mission.scene.trace]
    order = next(e for e in events if e["kind"] == "message" and e["topic"].endswith("/order"))
    good = order["payload"]["orderDescription"]
    order["payload"] = {**order["payload"], "orderDescription": "T1"}
    assert len(audit.unexplained_messages(events, logbook)) == 1
    order["payload"]["orderDescription"] = "Logbuch #999: T1"
    assert "no logbook reference" in audit.unexplained_messages(events, logbook)[0]
    order["payload"]["orderDescription"] = "Logbuch #1: T1"  # the goal entry: about no robot
    assert "about None" in audit.unexplained_messages(events, logbook)[0]
    order["payload"]["orderDescription"] = good
    assert audit.unexplained_messages(events, logbook) == []
    tasks = mission.dispatcher.board.to_dicts()
    tasks[0]["history"][-1]["logSeq"] = 999
    assert audit.unexplained_task_changes(tasks, logbook) == ["T1 -> zugeteilt: entry #999 does not exist"]
    broken = [dict(entry) for entry in logbook]
    broken[1]["grund"] = None
    assert len(audit.decisions_without_reason(broken)) == 1


def test_snapshot_holds_everything_a_screen_needs():
    mission = _mission(Failure("atlas-2", 10.0, FailureKind.SILENT))
    mission.run(40.0)
    snapshot = mission.dispatcher.snapshot()
    assert snapshot["zeit"] == "06:00:40"
    assert [r["id"] for r in snapshot["robots"]] == ["atlas-1", "atlas-2", "mule-1", "mule-2", "scout-1"]
    by_id = {r["id"]: r for r in snapshot["robots"]}
    assert by_id["atlas-2"]["status"] == "ausgefallen"
    assert by_id["mule-1"]["status"] in ("arbeitet", "wartet")
    assert by_id["mule-1"]["activity"].startswith("T4: K4 von H2-B nach Lager")
    assert by_id["scout-1"]["activity"] == "frei bei P5"
    assert all(r["x"] is not None and r["stateOfCharge"] is not None for r in snapshot["robots"])
    assert [h["id"] for h in snapshot["humans"]] == ["m1", "m2"]
    assert len(snapshot["tasks"]) == 9
    assert set(snapshot["blocked"].values()) == {"atlas-2"}
    assert snapshot["logbook"][-1]["seq"] == len(snapshot["logbook"])
    assert snapshot["goals"] == [
        {
            "id": "Z1",
            "text": "Halle 2 räumen, alles nach Lager",
            "tasks": [f"T{n}" for n in range(1, 10)],
            "done": False,
        }
    ]


def test_logbook_refuses_a_decision_without_a_reason():
    logbook = Logbook(Simulation())
    with pytest.raises(LogbookError, match="needs a reason"):
        logbook.add(EntryKind.ZUTEILUNG, "T1 geht an Atlas 1")
    with pytest.raises(LogbookError):
        logbook.add(EntryKind.MELDUNG, "Mensch gefragt", grund="  ")
    entry = logbook.add(EntryKind.ERLEDIGT, "T1 erledigt")
    assert (entry.seq, entry.satz, entry.decision, entry.reference) == (
        1,
        "T1 erledigt.",
        False,
        "Logbuch #1",
    )
    second = logbook.add(EntryKind.PARKEN, "Atlas 1 parkt", grund="nichts zu tun ist", robot="atlas-1")
    assert second.satz == "Atlas 1 parkt, weil nichts zu tun ist."
    assert logbook.get(2) is second
    assert logbook.get(3) is None
    assert (
        logbook.text().splitlines()[1] == "#2   06:00:00 Parken:      Atlas 1 parkt, weil nichts zu tun ist."
    )


def test_task_board_rules():
    board = TaskBoard(Simulation())
    first = board.add(Task("T1", TaskKind.TRANSPORT, "a", "transport"), log_seq=1)
    second = board.add(Task("T2", TaskKind.INSPECT, "b", "inspect", depends_on=("T1",)), log_seq=1)
    assert board.next_id() == "T3"
    assert board.ready() == [first]
    board.change(first, TaskStatus.BLOCKIERT, 2)
    assert board.ready() == [second]  # a blocked prerequisite no longer holds the next task back
    assert not board.all_terminal()
    with pytest.raises(ValueError, match="exists already"):
        board.add(Task("T1", TaskKind.TRANSPORT, "a", "transport"), log_seq=3)
    with pytest.raises(ValueError, match="unknown tasks"):
        board.add(Task("T9", TaskKind.TRANSPORT, "a", "transport", depends_on=("T8",)), log_seq=3)
