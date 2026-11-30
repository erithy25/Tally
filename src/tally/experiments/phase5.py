"""Phase 5 measurement: the MVP acceptance over 100 seeds.

    python -m tally.experiments.phase5            # prints a JSON summary

Acceptance set-up (docs/phasen/phase-5-vorab.md): five robots of which two can inspect, two people, the goal
given as the sentence "Halle 2 bis heute Abend leer räumen" (translated by the main model, replayed from its
recorded answer), one random breakdown per run.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections.abc import Sequence
from typing import Any

from tally.experiments.phase2 import measure, summarize

SATZ = "Halle 2 bis heute Abend leer räumen"
# ``human_tasks`` is off: the acceptance of the MVP was measured before people were given tasks (phase 7).
ABNAHME: dict[str, Any] = {"fleet": "abnahme", "satz": SATZ, "human_tasks": False}


def measure_acceptance(seed: int, *, with_failure: bool = True) -> dict[str, Any]:
    return measure(seed, with_failure=with_failure, **ABNAHME)


def reassignments(runs: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """What became of the task of the robot that broke down, over all runs (criterion H5.3)."""
    orphans = [run["orphan"] for run in runs if run["orphan"] is not None]
    reopened = [orphan for orphan in orphans if orphan["reopened"]]
    reassigned = [orphan for orphan in reopened if orphan["reassign_delay_s"] is not None]
    return {
        "failed_robot_had_a_task": len(orphans),
        "blocked_at_once": len(orphans) - len(reopened),
        "reopened": len(reopened),
        "reassigned": len(reassigned),
        "reassigned_and_done": sum(1 for orphan in reassigned if orphan["final"] == "erledigt"),
        "reopened_not_reassigned": [
            {"task": orphan["task"], "final": orphan["final"], "ursache": orphan["ursache"]}
            for orphan in reopened
            if orphan["reassign_delay_s"] is None
        ],
        "reassign_delays_s": sorted(round(orphan["reassign_delay_s"], 1) for orphan in reassigned),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--seeds", type=int, default=100)
    args = parser.parse_args(argv)
    runs = [measure_acceptance(seed) for seed in range(args.seeds)]
    quiet = [measure_acceptance(seed, with_failure=False) for seed in range(min(20, args.seeds))]
    summary = summarize(runs)
    summary["h5_3"] = reassignments(runs)
    summary["without_failure"] = {
        "runs": len(quiet),
        "false_alarms": sum(len(run["false_alarms"]) for run in quiet),
        "crates_in_store_mean": statistics.fmean(run["crates_in_store"] for run in quiet),
        "end_s_median": statistics.median(run["end_s"] for run in quiet),
    }
    json.dump(summary, sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
