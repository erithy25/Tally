"""Phase 7 measurement: guided tasks for people instead of bare reports.

    python -m tally.experiments.phase7            # 100 seeds x 2 set-ups, plus the "geht nicht" runs

Set-ups (docs/phasen/phase-7-vorab.md), same 100 seeds as phases 2b and 5, one random breakdown per run:

* **C** the set-up of phase 2b, variant C: standard fleet, second access per bay, orphaned tasks first
* **ABNAHME** the acceptance set-up of phase 5: two inspectors, the goal given as a sentence

Each is measured with tasks for people switched on. The same runs with tasks switched off are the MVP; their
fingerprints must equal the ones recorded on ``main`` before phase 7 (criterion H7.0).

Two more measurements over the seeds in which a person got a task (set-up C): whoever is asked first says
"geht nicht", and everybody says "geht nicht" (criterion H7.5).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter
from collections.abc import Sequence
from typing import Any

from tally.dispatch.eingriff import auswertung
from tally.experiments.phase2 import measure, summarize
from tally.experiments.phase2b import VARIANTS
from tally.experiments.phase5 import ABNAHME

LADUNG = "ladung_auf_ausgefallenem_roboter"
# ``relocation`` is off: carrying crates out of a blocked pick-up bay came with phase 9, and these set-ups
# keep measuring what the report of phase 7 describes.
AUFBAUTEN: dict[str, dict[str, Any]] = {
    "C": {**VARIANTS["C"], "human_tasks": True, "relocation": False},
    "ABNAHME": {**ABNAHME, "human_tasks": True, "relocation": False},
}
MVP: dict[str, dict[str, Any]] = {"C": VARIANTS["C"], "ABNAHME": ABNAHME}


def measure_phase7(seed: int, aufbau: str = "C", *, verhalten: str = "selbst") -> dict[str, Any]:
    return measure(seed, verhalten=verhalten, **AUFBAUTEN[aufbau])


def _spread(values: Sequence[float]) -> dict[str, float] | None:
    if not values:
        return None
    ordered = sorted(values)
    return {
        "n": len(ordered),
        "min": round(ordered[0], 1),
        "median": round(statistics.median(ordered), 1),
        "p90": round(ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))], 1),
        "max": round(ordered[-1], 1),
    }


def figures(runs: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """What phase 7 asks about a set of runs: what became of the loads lying on broken-down robots."""
    aufgaben = [(run, aufgabe) for run in runs for aufgabe in run["mensch_aufgaben"]]
    solved = [
        (run, aufgabe)
        for run, aufgabe in aufgaben
        if aufgabe["final"] == "erledigt" and aufgabe["zone_truth"] == aufgabe["zielZone"]
    ]
    checks = [check for run in runs for check in run["mensch_zuteilungen"]]
    summary = summarize(runs)
    names = Counter(str(aufgabe["mensch"]) for _, aufgabe in solved)
    return {
        "runs": len(runs),
        "runs_with_task_for_a_person": sum(1 for run in runs if run["mensch_aufgaben"]),
        "tasks_for_people": len(aufgaben),
        "seeds_with_task_for_a_person": sorted(run["seed"] for run in runs if run["mensch_aufgaben"]),
        "bare_reports_load_on_dead_robot": sum(run["meldung_ursachen"].count(LADUNG) for run in runs),
        "solved": len(solved),
        "unsolved": [
            {"seed": run["seed"], "task": aufgabe["task"], "final": aufgabe["final"]}
            for run, aufgabe in aufgaben
            if (run, aufgabe) not in solved
        ],
        "time_to_solution_s": _spread([a["erledigtT"] - a["detected_at_s"] for _, a in solved]),
        "time_to_accept_s": _spread(
            [a["angenommenT"] - a["detected_at_s"] for _, a in solved if a["angenommenT"] is not None]
        ),
        "way_to_robot_m": _spread(
            [o["entfernungM"] for _, a in solved for o in a["angebote"] if o["ergebnis"] == "angenommen"]
        ),
        "offers": sum(len(aufgabe["angebote"]) for _, aufgabe in aufgaben),
        "offer_results": dict(
            Counter(offer["ergebnis"] for _, aufgabe in aufgaben for offer in aufgabe["angebote"])
        ),
        "solved_by": dict(sorted(names.items())),
        "put_down_elsewhere": sum(1 for _, a in solved if a["abgestelltIn"] != a["ziel"]),
        "allocations_to_people": len(checks),
        "allocation_mismatches": [check for check in checks if check["problems"]],
        "logged_distance_error_m_max": max(
            (check["distance_error_m"] for check in checks if check["distance_error_m"] is not None),
            default=None,
        ),
        "allocations_with_other_access_point": sum(1 for check in checks if check["access_point_differs"]),
        "near_misses_under_2m": sum(len(run["begegnungen"]) for run in runs),
        "runs_with_near_miss": sum(1 for run in runs if run["begegnungen"]),
        "closest_m": min((b["distance_m"] for run in runs for b in run["begegnungen"]), default=None),
        "crates_in_store_mean": statistics.fmean(run["crates_in_store"] for run in runs),
        "runs_with_all_8_crates": sum(1 for run in runs if run["crates_in_store"] == 8),
        "end_s": summary["descriptive"]["end_s"],
        "walked_by_people_m_mean": {
            human_id: round(statistics.fmean(run["human_distance_m"][human_id] for run in runs), 1)
            for human_id in sorted(runs[0]["human_distance_m"])
        }
        if runs
        else {},
        "eingriffe": auswertung([run["eingriff_ursachen"] for run in runs]),
        "meldungen": auswertung([run["meldung_ursachen"] for run in runs]),
        "runs_with_all_tasks_ended": summary["h2_2"]["runs_with_all_tasks_ended"],
        "runs_idle_at_end": summary["h2_2"]["runs_idle_at_end"],
        "occupancy_violations": summary["h2_6"]["occupancy_violations"],
        "unexplained": summary["h2_3"]["unexplained_messages"]
        + summary["h2_3"]["unexplained_task_changes"]
        + summary["h2_3"]["decisions_without_reason"],
        "detected": summary["h2_1"]["detected"],
        "false_alarms": summary["h2_1"]["false_alarms"],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--seeds", type=int, default=100)
    args = parser.parse_args(argv)
    seeds = range(args.seeds)
    result: dict[str, Any] = {"seeds": args.seeds, "aufbauten": {}}
    for name in AUFBAUTEN:
        before = [measure(seed, **MVP[name]) for seed in seeds]
        after = [measure_phase7(seed, name) for seed in seeds]
        with_task = [run for run in after if run["mensch_aufgaben"]]
        result["aufbauten"][name] = {
            "end_s_of_runs_with_task_for_a_person": _spread([run["end_s"] for run in with_task]),
            "vorher": {
                "crates_in_store_mean": statistics.fmean(run["crates_in_store"] for run in before),
                "runs_with_all_8_crates": sum(1 for run in before if run["crates_in_store"] == 8),
                "eingriffe": auswertung([run["eingriff_ursachen"] for run in before]),
                "end_s": summarize(before)["descriptive"]["end_s"],
                "end_s_of_runs_with_load_on_dead_robot": _spread(
                    [run["end_s"] for run in before if LADUNG in run["meldung_ursachen"]]
                ),
                "digests": [run["digest"] for run in before],
            },
            "nachher": figures(after),
        }
    affected = result["aufbauten"]["C"]["nachher"]["seeds_with_task_for_a_person"]
    for verhalten in ("erster_lehnt_ab", "alle_lehnen_ab"):
        runs = [measure_phase7(seed, "C", verhalten=verhalten) for seed in affected]
        result[verhalten] = figures(runs)
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
