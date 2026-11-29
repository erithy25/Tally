"""Command line: ``tally demo`` runs one mission in simulation and prints map, logbook and summary."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from tally import timebase
from tally.dispatch.logbook import EntryKind
from tally.dispatch.tasks import TaskStatus
from tally.mission import Mission, build_mission
from tally.render import render_map
from tally.scenario import DEFAULT_FLEET
from tally.sim.failures import Failure
from tally.sim.robot import FailureKind

_KIND_TEXT = {FailureKind.SILENT: "stumm (sendet nichts mehr)", FailureKind.FATAL: "mit Fehlermeldung"}


def _parse_failure(text: str) -> Failure:
    """``atlas-2@60`` or ``atlas-2@60:fatal``."""
    try:
        robot, rest = text.split("@", 1)
        at, _, kind = rest.partition(":")
        failure = Failure(robot, float(at), FailureKind(kind or "silent"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"erwartet ROBOTER@SEKUNDE[:silent|fatal], bekam {text!r}") from exc
    known = [spec.serial_number for spec in DEFAULT_FLEET]
    if failure.robot not in known:
        raise argparse.ArgumentTypeError(
            f"unbekannter Roboter {failure.robot!r}; bekannt: {', '.join(known)}"
        )
    return failure


def _summary(mission: Mission, end_s: float) -> str:
    dispatcher = mission.dispatcher
    tasks = list(dispatcher.board)
    done = sum(1 for task in tasks if task.status is TaskStatus.ERLEDIGT)
    blocked = [task for task in tasks if task.status is TaskStatus.BLOCKIERT]
    open_ = [task for task in tasks if not task.terminal]
    in_store = len(mission.scene.world.items_in_zone("Lager"))
    lines = [
        "Zusammenfassung",
        f"  Ende nach {end_s:.0f} simulierten Sekunden ({timebase.clock_text(end_s)} Uhr)",
        f"  Aufgaben: {done} erledigt, {len(blocked)} blockiert, {len(open_)} offen (von {len(tasks)})",
        f"  Kisten im Lager (tatsächlich, laut Simulation): {in_store} von {len(mission.scene.items)}",
    ]
    truth = {e["entity"]: e["t"] for e in mission.scene.trace.of_kind("robot_failed")}
    detected: set[str] = set()
    for entry in dispatcher.logbook.of_kind(EntryKind.AUSFALL):
        if entry.robot is None:
            continue
        detected.add(entry.robot)
        if entry.robot in truth:
            happened = truth[entry.robot]
            lines.append(
                f"  Ausfall {dispatcher.robots[entry.robot].name}: passiert bei {happened:.1f} s, "
                f"erkannt bei {entry.t:.1f} s (nach {entry.t - happened:.1f} s)"
            )
    for failure in mission.failures:
        if failure.robot in truth and failure.robot not in detected:
            lines.append(f"  Ausfall {failure.robot} bei {failure.at_s:.1f} s wurde NICHT erkannt")
    lines.append(
        f"  Neuvergaben: {len(dispatcher.logbook.of_kind(EntryKind.NEUVERGABE))}, "
        f"Umleitungen: {len(dispatcher.logbook.of_kind(EntryKind.UMLEITUNG))}, "
        f"Meldungen an den Menschen: {len(dispatcher.meldungen)}"
    )
    for task in blocked:
        lines.append(f"  blockiert: {task.id} ({task.title}), weil {task.note}")
    return "\n".join(lines)


def demo(args: argparse.Namespace) -> int:
    failures = args.ausfall if args.ausfall else None
    mission = build_mission(args.seed, with_failure=not args.kein_ausfall, failures=failures)
    site = mission.scene.site
    print(f"Tally Demo, Startwert {args.seed}. Ziel: Halle 2 räumen, alles ins Lager. Alles ist Simulation.")
    for failure in mission.failures:
        print(
            f"Geplanter Ausfall (der Einsatzleiter weiß davon nichts): {failure.robot} bei {failure.at_s:.1f} s, "
            f"{_KIND_TEXT[failure.kind]}"
        )
    stops = sorted({20.0, *(failure.at_s + 12.0 for failure in mission.failures)})
    for stop in stops:
        if stop < args.dauer:
            mission.run(stop)
            print()
            print(render_map(site, mission.dispatcher.snapshot()))
    end = mission.run_until_done(args.dauer)
    print()
    print(render_map(site, mission.dispatcher.snapshot()))
    print()
    print("Logbuch")
    print(mission.dispatcher.logbook.text())
    print()
    print(_summary(mission, end))
    print(
        f"  Fingerabdruck des Laufs: {mission.scene.trace.digest()[:16]} (gleicher Startwert ergibt denselben)"
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tally", description="Tally: Offline-Einsatzleiter, in Simulation.")
    sub = parser.add_subparsers(dest="command", required=True)
    demo_parser = sub.add_parser("demo", help="eine Mission mit Ausfall durchspielen und das Logbuch zeigen")
    demo_parser.add_argument("--seed", type=int, default=5, help="Startwert (gleicher Wert = gleicher Lauf)")
    demo_parser.add_argument(
        "--dauer", type=float, default=3600.0, help="höchstens so viele simulierte Sekunden"
    )
    demo_parser.add_argument("--kein-ausfall", action="store_true", help="ohne Ausfall laufen lassen")
    demo_parser.add_argument(
        "--ausfall", type=_parse_failure, action="append", metavar="ROBOTER@SEKUNDE[:silent|fatal]",
        help="Ausfall selbst festlegen statt auswürfeln, z. B. atlas-2@60 oder mule-1@90:fatal (mehrfach möglich)",
    )  # fmt: skip
    demo_parser.set_defaults(run=demo)
    args = parser.parse_args(argv)
    result: int = args.run(args)
    return result


if __name__ == "__main__":
    sys.exit(main())
