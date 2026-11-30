"""Phase 9b measurement: crates a person carried out of a blocked pick-up bay go first.

    python -m tally.experiments.phase9b            # 100 seeds x 2 set-ups, before and after

"vorher" is phase 9 (relocated crates wait in line like any other task); "nachher" gives them priority, as
orphaned tasks have had since phase 2b. Criteria: docs/phasen/phase-9b-vorab.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from typing import Any

from tally.experiments.phase2 import measure, summarize
from tally.experiments.phase9 import AUFBAUTEN as VORHER
from tally.experiments.phase9 import figures

AUFBAUTEN: dict[str, dict[str, Any]] = {
    name: {**options, "prefer_relocated": True} for name, options in VORHER.items()
}


def measure_phase9b(seed: int, aufbau: str = "C") -> dict[str, Any]:
    return measure(seed, **AUFBAUTEN[aufbau])


def zusatz(runs: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """What phase 9b asks beyond the figures of phase 9: are the reasons in the logbook still true?"""
    h2_4 = summarize(runs)["h2_4"]
    return {"allocations": h2_4["allocations"], "allocation_mismatch_share": h2_4["mismatch_share"]}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--seeds", type=int, default=100)
    args = parser.parse_args(argv)
    result: dict[str, Any] = {"seeds": args.seeds, "aufbauten": {}}
    for name in AUFBAUTEN:
        before = [measure(seed, **VORHER[name]) for seed in range(args.seeds)]
        after = [measure_phase9b(seed, name) for seed in range(args.seeds)]
        result["aufbauten"][name] = {
            "vorher": {**figures(before), **zusatz(before), "digests": [run["digest"] for run in before]},
            "nachher": {
                **figures(after),
                **zusatz(after),
                "changed_seeds": sorted(
                    a["seed"] for a, b in zip(after, before, strict=True) if a["digest"] != b["digest"]
                ),
            },
        }
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
