"""Phase 2 measurement: the criteria H2.1 to H2.6 over many seeds, plus the descriptive comparisons.

    python -m tally.experiments.phase2            # 100 seeds, prints a JSON summary
    python -m tally.experiments.phase2 --seeds 20 --no-baseline

``measure(seed)`` runs one mission with one random breakdown and returns everything the criteria need. The
acceptance tests call the same function, so the report and the tests cannot drift apart.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
from collections import Counter
from collections.abc import Sequence
from typing import Any

from tally import audit
from tally.dispatch.eingriff import auswertung, lauf_einstufung
from tally.dispatch.logbook import EntryKind, LogEntry
from tally.dispatch.tasks import TaskStatus
from tally.mission import STANDARD_GOAL, Mission, build_mission
from tally.scenario import FLEETS
from tally.sim.human import Verhalten
from tally.world.sitemap import NodeKind, User

MAX_S = 3600.0
REASSIGN_WITHIN_S = 2.0
DISTANCE_TOLERANCE_M = 0.01


def _watch_allocations(mission: Mission) -> list[dict[str, Any]]:
    """Check every allocation against the simulation's truth at the moment it is logged (H2.4)."""
    checks: list[dict[str, Any]] = []
    world, site, dispatcher = mission.scene.world, mission.scene.site, mission.dispatcher
    speeds = {spec.serial_number: spec.speed_mps for spec in mission.scene.fleet}

    def on_entry(entry: LogEntry) -> None:
        if entry.kind not in (EntryKind.ZUTEILUNG, EntryKind.NEUVERGABE):
            return
        truly_blocked = sorted(
            node
            for node in site.nodes
            if (holder := world.occupant(node)) is not None and world.entities[holder].frozen_at is not None
        )
        first_stop = entry.data["firstStop"]
        true_eta: dict[str, float | None] = {}
        problems: list[str] = []
        for candidate in entry.data["candidates"]:
            robot = candidate["robot"]
            entity = world.entities[robot]
            route = site.route(entity.node, first_stop, User.ROBOT, blocked=truly_blocked)
            true_eta[robot] = None if route is None else route.length / speeds[robot]
            if entity.node != candidate["node"] or entity.motion is not None:
                problems.append(
                    f"{robot}: believed at {candidate['node']}, truly at {entity.node} (moving: {entity.motion is not None})"
                )
            elif route is None:
                problems.append(f"{robot}: no true route to {first_stop}")
            elif abs(route.length - candidate["distanceM"]) > DISTANCE_TOLERANCE_M:
                problems.append(f"{robot}: logged {candidate['distanceM']} m, truly {route.length:.3f} m")
        chosen = true_eta.get(entry.data["chosen"])
        finite = [eta for eta in true_eta.values() if eta is not None]
        if chosen is None or (finite and chosen > min(finite) + 1e-6):
            problems.append(f"chosen {entry.data['chosen']} was not truly the fastest: {true_eta}")
        checks.append(
            {
                "seq": entry.seq,
                "t": entry.t,
                "problems": problems,
                "undetected_blocks": sorted(set(truly_blocked) - set(dispatcher.blocked)),
            }
        )

    dispatcher.logbook.listen(on_entry)
    return checks


HUMAN_TOLERANCE_M = 2.0  # people report their position once a second and walk 1.3 m/s


def _watch_people(mission: Mission) -> list[dict[str, Any]]:
    """Check every task given to a person against the simulation's truth at the moment it is logged
    (H7.4): was the chosen person really the nearest free one?

    "Free" and "near" are recomputed from the simulation itself: who truly has no offer and no task, where
    everyone truly stands (the rest of the stretch of footpath a walking person is on counts), and where
    the broken-down robot truly lies.

    ``problems`` lists what breaks the criterion (a nearer free person was passed over, or the chosen one
    was not free). ``distance_error_m`` is how far the distance written into the logbook is from the true
    length of the way the person is told to take (descriptive).
    """
    checks: list[dict[str, Any]] = []
    scene = mission.scene
    world, site = scene.world, scene.site
    under_way: dict[str, float] = {}  # person -> when an offer to them was sent (it takes a moment to arrive)

    def true_distance(human_id: str, zugang: str, x: float, y: float) -> float | None:
        entity = world.entities[human_id]
        if entity.off_path:
            return None
        start, rest = entity.node, 0.0
        if entity.motion is not None:
            start = entity.motion.end
            px, py = world.xy(human_id)
            ex, ey = site.position(start)
            rest = ((px - ex) ** 2 + (py - ey) ** 2) ** 0.5
        route = site.route(start, zugang, User.HUMAN)
        if route is None:
            return None
        zx, zy = site.position(zugang)
        return float(rest + route.length + ((x - zx) ** 2 + (y - zy) ** 2) ** 0.5)

    def on_entry(entry: LogEntry) -> None:
        if entry.kind is not EntryKind.MENSCH_AUFGABE:
            return
        chosen = entry.data["chosen"]
        aufgabe = mission.dispatcher.aufgaben[str(entry.task)]
        frozen = world.entities[aufgabe.roboter].frozen_at
        problems: list[str] = []
        truth: dict[str, float | None] = {}
        errors: list[float] = []
        if frozen is None:
            problems.append(f"{aufgabe.roboter} has not truly failed")
        else:
            asked_before = {angebot.mensch for angebot in aufgabe.angebote}
            nearest_point = site.nearest(*frozen, NodeKind.WALK)
            logged = {c["mensch"]: c["distanceM"] for c in entry.data["candidates"]}
            for human_id, human in sorted(scene.humans.items()):
                # truly busy: has an offer or a task, or an offer sent this instant has not reached them yet
                arriving = entry.t - under_way.get(human_id, float("-inf")) <= scene.bus.latency_s
                if human.beschaeftigt or arriving or (human_id in asked_before and human_id != chosen):
                    continue
                truth[human_id] = true_distance(human_id, nearest_point, *frozen)
                told = true_distance(human_id, aufgabe.zugang, *frozen)
                if told is not None and human_id not in logged:
                    problems.append(
                        f"{human_id} was truly free ({told:.1f} m) but is not among the candidates"
                    )
                elif told is not None:
                    errors.append(abs(told - logged[human_id]))
            mine = truth.get(chosen)
            others = [d for human_id, d in truth.items() if human_id != chosen and d is not None]
            if mine is None:
                problems.append(f"{chosen} was not truly free or has no way: {truth}")
            elif others and mine > min(others) + HUMAN_TOLERANCE_M:
                problems.append(f"{chosen} was not truly the nearest free person: {truth}")
        under_way[chosen] = entry.t
        checks.append(
            {
                "seq": entry.seq,
                "t": entry.t,
                "chosen": chosen,
                "truth": truth,
                "problems": problems,
                "distance_error_m": round(max(errors), 3) if errors else None,
                "access_point_differs": frozen is not None
                and site.nearest(*frozen, NodeKind.WALK) != aufgabe.zugang,
            }
        )

    mission.dispatcher.logbook.listen(on_entry)
    return checks


def measure(
    seed: int,
    *,
    with_failure: bool = True,
    handle_failures: bool = True,
    max_s: float = MAX_S,
    second_access: bool = True,
    prefer_orphans: bool = True,
    fleet: str = "standard",
    satz: str | None = None,
    human_tasks: bool = True,
    verhalten: str = "selbst",
    relocation: bool = True,
    prefer_relocated: bool = True,
) -> dict[str, Any]:
    """Run one mission and return everything the criteria need.

    ``satz`` gives the goal as a sentence, translated by the main model from its recorded answer; without it
    the structured standard goal ("clear Halle 2 into the Lager") is used. ``human_tasks=False`` measures
    the MVP's behaviour (a load on a dead robot is only reported); ``verhalten`` says how the simulated
    people answer tasks.
    """
    mission = build_mission(
        seed,
        with_failure=with_failure,
        handle_failures=handle_failures,
        second_access=second_access,
        prefer_orphans=prefer_orphans,
        fleet=FLEETS[fleet],
        goal=None if satz is not None else STANDARD_GOAL,
        human_tasks=human_tasks,
        relocation=relocation,
        prefer_relocated=prefer_relocated,
        verhalten=Verhalten(verhalten),
    )
    if satz is not None:
        from tally.experiments.phase3 import kassette_fuer
        from tally.planner.auftrag import gib_ziel
        from tally.planner.modell import Wiedergabe
        from tally.planner.planer import HAUPTMODELL, Planer

        ergebnis = gib_ziel(mission.dispatcher, Planer(Wiedergabe(kassette_fuer(HAUPTMODELL))), satz)
        if not ergebnis.verstanden:
            raise RuntimeError(f"the recorded model answer did not accept {satz!r}: {ergebnis.grund}")
    allocation_checks = _watch_allocations(mission)
    people_checks = _watch_people(mission)
    end = mission.run_until_done(max_s)
    dispatcher, scene = mission.dispatcher, mission.scene
    logbook = dispatcher.logbook.to_dicts()
    tasks = dispatcher.board.to_dicts()
    truth = {event["entity"]: event for event in scene.trace.of_kind("robot_failed")}
    detections = {entry.robot: entry for entry in dispatcher.logbook.of_kind(EntryKind.AUSFALL)}
    failure = mission.failures[0] if mission.failures else None

    orphan: dict[str, Any] | None = None
    if failure is not None and failure.robot in detections:
        entry = detections[failure.robot]
        if entry.task is not None:
            history = dispatcher.board.get(entry.task).history
            after = [change for change in history if change.t >= entry.t and change.log_seq >= entry.seq]
            reopened = bool(after) and after[0].status is TaskStatus.OFFEN and after[0].log_seq == entry.seq
            reassigned = (
                next((c for c in after[1:] if c.status is TaskStatus.ZUGETEILT), None) if reopened else None
            )
            reports = [m for m in dispatcher.meldungen if m.task == entry.task]
            orphan = {
                "task": entry.task,
                "ursache": reports[-1].data.get("ursache") if reports else None,
                "reopened": reopened,
                "reassign_delay_s": None if reassigned is None else reassigned.t - entry.t,
                "reassigned_to": None if reassigned is None else reassigned.robot,
                "final": dispatcher.board.get(entry.task).status.value,
            }

    zone_of = {node: zone for zone, nodes in scene.site.zones.items() for node in nodes}
    aufgaben = []
    alle_aufgaben = [*dispatcher.aufgaben_frueher, *dispatcher.aufgaben.values()]
    for aufgabe in alle_aufgaben:
        record = aufgabe.to_dict()
        record["zone_truth"] = zone_of.get(scene.world.items[aufgabe.kiste])  # where the crate really is
        final = dispatcher.board.get(aufgabe.task)
        record["final"] = final.status.value
        record["final_t"] = final.history[-1].t  # when the task reached its last state
        record["detected_at_s"] = aufgabe.angelegt_t
        aufgaben.append(record)
    meldung_ursachen = [entry.data.get("ursache") for entry in dispatcher.meldungen]
    # a guided task counts like a report with the cause that triggered it (docs/kennzahl-eingriffe.md)
    eingriff_ursachen = [*meldung_ursachen, *(aufgabe.ursache for aufgabe in alle_aufgaben)]

    return {
        "seed": seed,
        "end_s": end,
        "idle": dispatcher.idle(),
        "failure": None
        if failure is None
        else {
            "robot": failure.robot,
            "at_s": failure.at_s,
            "kind": failure.kind.value,
            "happened": failure.robot in truth,
            "detected_at_s": detections[failure.robot].t if failure.robot in detections else None,
            "detected_by": detections[failure.robot].data["erkanntDurch"]
            if failure.robot in detections
            else None,
        },
        "false_alarms": sorted(robot for robot in detections if robot not in truth),
        "tasks": dict(Counter(task["status"] for task in tasks)),
        "open_tasks": sorted(
            task["id"]
            for task in tasks
            if task["status"] in ("offen", "zugeteilt", "Mensch gefragt", "Mensch arbeitet")
        ),
        "orphan": orphan,
        "crates_in_store": len(scene.world.items_in_zone("Lager")),
        "meldungen": [entry.grund for entry in dispatcher.meldungen],
        "meldung_ursachen": meldung_ursachen,
        "eingriff_ursachen": eingriff_ursachen,
        "eingriff": lauf_einstufung(eingriff_ursachen),
        "mensch_aufgaben": aufgaben,
        "mensch_zuteilungen": people_checks,
        "begegnungen": audit.near_misses(scene.trace, scene.site.to_dict(), limit_m=2.0),
        "human_distance_m": {
            human_id: round(scene.world.entities[human_id].distance_m, 1) for human_id in sorted(scene.humans)
        },
        "entries": dict(Counter(entry["kind"] for entry in logbook)),
        "unexplained_messages": audit.unexplained_messages(scene.trace, logbook),
        "unexplained_task_changes": audit.unexplained_task_changes(tasks, logbook),
        "decisions_without_reason": audit.decisions_without_reason(logbook),
        "occupancy_violations": audit.occupancy_violations(scene.trace, scene.site.to_dict()),
        "allocations": len(allocation_checks),
        "allocation_mismatches": [check for check in allocation_checks if check["problems"]],
        "dispatcher_messages": len(audit.messages(scene.trace, sender="einsatzleiter")),
        "digest": fingerprint(mission),
    }


def fingerprint(mission: Mission) -> str:
    """SHA-256 over the event log and the logbook of a run."""
    combined = mission.scene.trace.digest() + mission.dispatcher.logbook.digest()
    return hashlib.sha256(combined.encode("ascii")).hexdigest()


def summarize(
    results: Sequence[dict[str, Any]], baseline: Sequence[dict[str, Any]] | None = None
) -> dict[str, Any]:
    failures = [r for r in results if r["failure"] is not None]
    delays = {
        kind: [
            r["failure"]["detected_at_s"] - r["failure"]["at_s"]
            for r in failures
            if r["failure"]["kind"] == kind and r["failure"]["detected_at_s"] is not None
        ]
        for kind in ("silent", "fatal")
    }
    orphans = [r["orphan"] for r in results if r["orphan"] is not None]
    reopened = [o for o in orphans if o["reopened"]]
    reassigned = [o for o in reopened if o["reassign_delay_s"] is not None]
    reasons: Counter[str] = Counter()
    for r in results:
        for grund in r["meldungen"]:
            reasons[_reason_class(grund)] += 1
    allocations = sum(r["allocations"] for r in results)
    mismatches = [m for r in results for m in r["allocation_mismatches"]]
    summary: dict[str, Any] = {
        "runs": len(results),
        "h2_1": {
            "failures": len(failures),
            "detected": sum(1 for r in failures if r["failure"]["detected_at_s"] is not None),
            "silent_delay_s": _spread(delays["silent"]),
            "fatal_delay_s": _spread(delays["fatal"]),
            "false_alarms": sum(len(r["false_alarms"]) for r in results),
        },
        "h2_2": {
            "runs_with_all_tasks_ended": sum(1 for r in results if not r["open_tasks"]),
            "runs_idle_at_end": sum(1 for r in results if r["idle"]),
            "failed_robot_had_a_task": len(orphans),
            "task_blocked_at_once": len(orphans) - len(reopened),
            "task_reopened": len(reopened),
            "reopened_then_reassigned": len(reassigned),
            "reassigned_within_limit": sum(
                1 for o in reassigned if o["reassign_delay_s"] <= REASSIGN_WITHIN_S
            ),
            "reassign_delay_s": _spread([o["reassign_delay_s"] for o in reassigned]),
            "reopened_then_blocked": sum(
                1 for o in reopened if o["reassign_delay_s"] is None and o["final"] == "blockiert"
            ),
            "reopened_never_ended": sum(
                1 for o in reopened if o["reassign_delay_s"] is None and o["final"] != "blockiert"
            ),
        },
        "h2_3": {
            "dispatcher_messages": sum(r["dispatcher_messages"] for r in results),
            "unexplained_messages": sum(len(r["unexplained_messages"]) for r in results),
            "unexplained_task_changes": sum(len(r["unexplained_task_changes"]) for r in results),
            "decisions_without_reason": sum(len(r["decisions_without_reason"]) for r in results),
            "entries": dict(sum((Counter(r["entries"]) for r in results), Counter())),
        },
        "h2_4": {
            "allocations": allocations,
            "mismatches": len(mismatches),
            "mismatch_share": len(mismatches) / allocations if allocations else 0.0,
            "mismatches_without_undetected_failure": sum(1 for m in mismatches if not m["undetected_blocks"]),
        },
        "h2_6": {"occupancy_violations": sum(len(r["occupancy_violations"]) for r in results)},
        "descriptive": {
            "end_s": _spread([r["end_s"] for r in results]),
            "crates_in_store": dict(sorted(Counter(r["crates_in_store"] for r in results).items())),
            "crates_in_store_mean": statistics.fmean(r["crates_in_store"] for r in results),
            "runs_with_meldung": sum(1 for r in results if r["meldungen"]),
            "eingriffe": auswertung([r["meldung_ursachen"] for r in results]),
            "meldung_reasons": dict(reasons.most_common()),
        },
    }
    if baseline is not None:
        summary["descriptive"]["baseline_without_failure_handling"] = {
            "crates_in_store_mean": statistics.fmean(r["crates_in_store"] for r in baseline),
            "crates_in_store": dict(sorted(Counter(r["crates_in_store"] for r in baseline).items())),
            "runs_with_all_tasks_ended": sum(1 for r in baseline if not r["open_tasks"]),
        }
    return summary


def _spread(values: Sequence[float]) -> dict[str, float] | None:
    if not values:
        return None
    return {
        "n": len(values),
        "min": round(min(values), 3),
        "median": round(statistics.median(values), 3),
        "max": round(max(values), 3),
    }


def _reason_class(grund: str) -> str:
    if "geborgen werden muss" in grund:
        return "Ladung liegt auf dem ausgefallenen Roboter"
    if "Fähigkeit Kontrolle mehr da ist" in grund:
        return "einziger Kontroll-Roboter ausgefallen"
    if "gesperrt ist" in grund:
        return "Abholort durch den ausgefallenen Roboter gesperrt"
    if "Parkplatz" in grund:
        return "Roboter kommt zu keinem Parkplatz"
    return "kein freier Weg (Zufahrt oder Ausfahrt gesperrt)"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--seeds", type=int, default=100)
    parser.add_argument("--no-baseline", action="store_true", help="skip the runs without failure handling")
    args = parser.parse_args(argv)
    # human_tasks=False: this script keeps measuring what the phase-2 criteria were written for
    results = [measure(seed, human_tasks=False) for seed in range(args.seeds)]
    baseline = None
    if not args.no_baseline:
        baseline = [
            measure(seed, handle_failures=False, max_s=1800.0, human_tasks=False)
            for seed in range(args.seeds)
        ]
    quiet = [measure(seed, with_failure=False, human_tasks=False) for seed in range(min(20, args.seeds))]
    summary = summarize(results, baseline)
    summary["without_failure"] = {
        "runs": len(quiet),
        "false_alarms": sum(len(r["false_alarms"]) for r in quiet),
        "end_s": _spread([r["end_s"] for r in quiet]),
        "crates_in_store_mean": statistics.fmean(r["crates_in_store"] for r in quiet),
    }
    json.dump(summary, sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
