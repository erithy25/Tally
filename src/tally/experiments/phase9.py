"""Phase 9 measurement: crates in a pick-up bay a dead robot blocks are carried out by a person.

    python -m tally.experiments.phase9            # 100 seeds x 2 set-ups, plus the "geht nicht" runs

Set-ups as in phase 7 (docs/phasen/phase-9-vorab.md): **C** (phase 2b, variant C) and **ABNAHME** (phase 5),
seeds 0 to 99, one random breakdown per run. "vorher" is the state after phase 8 (people recover crates from
dead robots, but a blocked pick-up bay is only reported); "nachher" adds the relocation.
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
from tally.experiments.phase7 import AUFBAUTEN as VORHER
from tally.experiments.phase7 import _spread

GESPERRT = "abholort_gesperrt"
LADUNG = "ladung_auf_ausgefallenem_roboter"
# ``prefer_relocated`` is off: priority for relocated crates came with phase 9b, and these set-ups keep
# measuring what the report of phase 9 describes.
AUFBAUTEN: dict[str, dict[str, Any]] = {
    name: {**options, "relocation": True, "prefer_relocated": False} for name, options in VORHER.items()
}


def measure_phase9(seed: int, aufbau: str = "C", *, verhalten: str = "selbst") -> dict[str, Any]:
    return measure(seed, verhalten=verhalten, **AUFBAUTEN[aufbau])


def figures(runs: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """What phase 9 asks about a set of runs: what became of the crates in blocked pick-up bays."""
    alle = [(run, aufgabe) for run in runs for aufgabe in run["mensch_aufgaben"]]
    umlagern = [(run, a) for run, a in alle if a["art"] == "umlagern"]
    bergung = [(run, a) for run, a in alle if a["art"] == "bergung"]
    arrived = [(run, a) for run, a in umlagern if a["final"] == "erledigt" and a["zone_truth"] == "Lager"]
    moved = [(run, a) for run, a in umlagern if a["erledigtT"] is not None]
    checks = [check for run in runs for check in run["mensch_zuteilungen"]]
    summary = summarize(runs)
    return {
        "runs": len(runs),
        "runs_with_relocation": sum(
            1 for run in runs if any(a["art"] == "umlagern" for a in run["mensch_aufgaben"])
        ),
        "seeds_with_relocation": sorted(
            run["seed"] for run in runs if any(a["art"] == "umlagern" for a in run["mensch_aufgaben"])
        ),
        "relocations": len(umlagern),
        "bare_reports_blocked_pickup": sum(run["meldung_ursachen"].count(GESPERRT) for run in runs),
        "relocated": len(moved),
        "arrived_in_store": len(arrived),
        "not_arrived": [
            {"seed": run["seed"], "task": a["task"], "final": a["final"], "zone": a["zone_truth"]}
            for run, a in umlagern
            if (run, a) not in arrived
        ],
        "time_to_neighbour_bay_s": _spread(
            [a["erledigtT"] - run["failure"]["detected_at_s"] for run, a in moved]
        ),
        "time_to_store_s": _spread([a["final_t"] - run["failure"]["detected_at_s"] for run, a in arrived]),
        "relocated_by": dict(sorted(Counter(str(a["mensch"]) for _, a in moved).items())),
        "put_down_elsewhere": sum(1 for _, a in moved if a["abgestelltIn"] != a["ziel"]),
        "offer_results": dict(Counter(o["ergebnis"] for _, a in umlagern for o in a["angebote"])),
        "recoveries": len(bergung),
        "recoveries_solved": sum(
            1 for _, a in bergung if a["final"] == "erledigt" and a["zone_truth"] == a["zielZone"]
        ),
        "allocations_to_people": len(checks),
        "allocation_mismatches": [check for check in checks if check["problems"]],
        "near_misses_under_2m": sum(len(run["begegnungen"]) for run in runs),
        "runs_with_near_miss": sum(1 for run in runs if run["begegnungen"]),
        "crates_in_store_sum": sum(run["crates_in_store"] for run in runs),
        "crates_in_store_mean": statistics.fmean(run["crates_in_store"] for run in runs),
        "runs_with_all_8_crates": sum(1 for run in runs if run["crates_in_store"] == 8),
        "blocked_tasks": sum(run["tasks"].get("blockiert", 0) for run in runs),
        "end_s": summary["descriptive"]["end_s"],
        "end_s_of_runs_with_relocation": _spread(
            [run["end_s"] for run in runs if any(a["art"] == "umlagern" for a in run["mensch_aufgaben"])]
        ),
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
        before = [measure(seed, **VORHER[name]) for seed in seeds]
        after = [measure_phase9(seed, name) for seed in seeds]
        blocked = [run for run in before if GESPERRT in run["meldung_ursachen"]]
        result["aufbauten"][name] = {
            "vorher": {
                "runs_with_blocked_pickup": len(blocked),
                "reports_blocked_pickup": sum(run["meldung_ursachen"].count(GESPERRT) for run in before),
                "crates_in_store_sum": sum(run["crates_in_store"] for run in before),
                "runs_with_all_8_crates": sum(1 for run in before if run["crates_in_store"] == 8),
                "blocked_tasks": sum(run["tasks"].get("blockiert", 0) for run in before),
                "end_s_of_runs_with_blocked_pickup": _spread([run["end_s"] for run in blocked]),
                "eingriffe": auswertung([run["eingriff_ursachen"] for run in before]),
                "digests": [run["digest"] for run in before],
            },
            "nachher": figures(after),
        }
    affected = result["aufbauten"]["C"]["nachher"]["seeds_with_relocation"]
    for verhalten in ("erster_lehnt_ab", "alle_lehnen_ab"):
        result[verhalten] = figures([measure_phase9(seed, "C", verhalten=verhalten) for seed in affected])
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
