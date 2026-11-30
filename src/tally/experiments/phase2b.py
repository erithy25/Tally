"""Phase 2b measurement: second access per bay and priority for orphaned tasks, before and after.

    python -m tally.experiments.phase2b            # 100 seeds x 3 variants, prints a JSON comparison

Variants (same seeds, so the same robot breaks down at the same second in the same way):

* **A** single access per bay, allocation by travel time only (the state of phase 2)
* **B** single access per bay, orphaned tasks first
* **C** second access per bay, orphaned tasks first (the default from phase 2b on)
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Sequence
from typing import Any

from tally.experiments.phase2 import measure, summarize

# ``human_tasks`` is off in all three: guided tasks for people came with phase 7, and these variants keep
# measuring what the reports of phases 2 and 2b describe.
VARIANTS: dict[str, dict[str, Any]] = {
    "A": {"second_access": False, "prefer_orphans": False, "human_tasks": False},
    "B": {"second_access": False, "prefer_orphans": True, "human_tasks": False},
    "C": {"second_access": True, "prefer_orphans": True, "human_tasks": False},
}


def cause(grund: str) -> str:
    """Fine-grained cause of one report to a person."""
    if "geborgen werden muss" in grund:
        return "Ladung liegt auf dem ausgefallenen Roboter"
    if "Fähigkeit Kontrolle mehr da ist" in grund:
        return "einziger Kontroll-Roboter ausgefallen"
    if "Abholort" in grund and "gesperrt ist" in grund:
        return "Abholort durch den ausgefallenen Roboter selbst gesperrt"
    if "Parkplatz" in grund:
        return "Roboter kommt zu keinem Parkplatz"
    if "keinen freien Weg zu einem Abstellplatz" in grund and " mit " in grund:
        return "kein freier Weg: beladener Roboter erreicht keinen Abstellplatz"
    if "keinen freien Weg zu einem Abstellplatz" in grund:
        return "kein freier Weg: Ausfahrt des Abholorts gesperrt"
    if "den Abholort" in grund:
        return "kein freier Weg: Zufahrt zum Abholort gesperrt"
    if "noch erreichen kann" in grund:
        return "kein freier Weg: Kontroll-Roboter erreicht die Halle nicht"
    return "sonstiges"


def compare(seeds: Sequence[int]) -> dict[str, Any]:
    result: dict[str, Any] = {"seeds": len(seeds), "variants": {}}
    for name, options in VARIANTS.items():
        runs = [measure(seed, **options) for seed in seeds]
        summary = summarize(runs)
        causes: Counter[str] = Counter()
        examples: dict[str, str] = {}
        for run in runs:
            for grund in run["meldungen"]:
                kind = cause(grund)
                causes[kind] += 1
                examples.setdefault(kind, f"Startwert {run['seed']}: {grund}")
        no_way = sum(count for kind, count in causes.items() if kind.startswith("kein freier Weg"))
        result["variants"][name] = {
            "options": options,
            "runs_with_meldung": summary["descriptive"]["runs_with_meldung"],
            "eingriffe": summary["descriptive"]["eingriffe"],
            "meldungen": sum(causes.values()),
            "meldungen_kein_freier_weg": no_way,
            "causes": dict(causes.most_common()),
            "examples": examples,
            "neuvergaben": summary["h2_3"]["entries"].get("Neuvergabe", 0),
            "umleitungen": summary["h2_3"]["entries"].get("Umleitung", 0),
            "crates_in_store_mean": summary["descriptive"]["crates_in_store_mean"],
            "runs_with_all_8_crates": summary["descriptive"]["crates_in_store"].get(8, 0),
            "end_s": summary["descriptive"]["end_s"],
            "h2_1": summary["h2_1"],
            "h2_2": summary["h2_2"],
            "h2_3_unexplained": summary["h2_3"]["unexplained_messages"]
            + summary["h2_3"]["unexplained_task_changes"]
            + summary["h2_3"]["decisions_without_reason"],
            "h2_4": summary["h2_4"],
            "h2_6": summary["h2_6"],
            "reassign_delays_s": sorted(
                round(run["orphan"]["reassign_delay_s"], 1)
                for run in runs
                if run["orphan"] is not None and run["orphan"]["reassign_delay_s"] is not None
            ),
        }
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--seeds", type=int, default=100)
    args = parser.parse_args(argv)
    json.dump(compare(range(args.seeds)), sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
