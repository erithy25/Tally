"""Proof that ``simclock`` is Kortyn's virtual-time core, unchanged.

``simclock`` was extracted from ``kortyn/virtual_time.py``. This module keeps that claim checkable:

* :func:`extract_segments` cuts the source text of named top-level definitions out of a Python file;
  :data:`SYMBOLS` lists which definitions were taken over and into which ``simclock`` file.
* :func:`run_scenario` drives a clock implementation through a seeded, randomly generated schedule (events
  with ties in time and priority, processes, signals, slices of ``run(until=...)``, random streams) and
  returns its event log with bit-exact times.
* The command line compares a Kortyn checkout with this package, text for text and log for log, and writes
  the fingerprint file the test suite checks when no Kortyn checkout is at hand::

      python -m simclock.provenance check --kortyn /path/to/kortyn-robotics
      python -m simclock.provenance write --kortyn /path/to/kortyn-robotics \\
          --fixture tests/data/kortyn_fingerprint.json

Only the standard library is used.
"""

from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
import json
import random
import subprocess
import sys
import types
from collections.abc import Callable, Generator, Sequence
from pathlib import Path
from typing import Any, Protocol

# Definitions taken over verbatim, by the simclock file that holds them (order = order in Kortyn's file).
SYMBOLS: dict[str, tuple[str, ...]] = {
    "core.py": (
        "TIME_EPS_S",
        "SimulationError",
        "Priority",
        "WakeAt",
        "Signal",
        "Command",
        "Process",
        "Simulation",
    ),
    "streams.py": ("stream_seed", "stream_rng"),
}
KORTYN_FILE = "kortyn/virtual_time.py"
SCENARIO_COUNT = 200
FIXTURE_VERSION = 1

# Imports the extracted definitions need when they are loaded on their own (all standard library).
_PRELUDE = """\
from __future__ import annotations

import hashlib
import heapq
import itertools
import math
import random
from collections.abc import Callable, Generator
from dataclasses import dataclass
from enum import IntEnum
from functools import partial
from typing import Any, cast
"""


class ProvenanceError(RuntimeError):
    """A definition is missing, or the Kortyn checkout cannot be read."""


def all_symbols() -> tuple[str, ...]:
    return tuple(name for names in SYMBOLS.values() for name in names)


def _node_name(node: ast.stmt) -> str | None:
    if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
        return node.name
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id
    return None


def extract_segments(source: str, names: Sequence[str]) -> dict[str, str]:
    """Source text of the top-level definitions ``names`` (decorators included), in the order of ``names``."""
    lines = source.splitlines()
    found: dict[str, str] = {}
    for node in ast.parse(source).body:
        name = _node_name(node)
        if name is None or name not in names:
            continue
        if name in found:
            raise ProvenanceError(f"{name!r} is defined more than once at module level")
        start = node.lineno
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            start = min([start, *(d.lineno for d in node.decorator_list)])
        if node.end_lineno is None:
            raise ProvenanceError(f"{name!r} has no end position")
        found[name] = "\n".join(lines[start - 1 : node.end_lineno])
    missing = [name for name in names if name not in found]
    if missing:
        raise ProvenanceError(f"definitions not found: {', '.join(missing)}")
    return {name: found[name] for name in names}


def segment_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def package_segments() -> dict[str, str]:
    """The taken-over definitions as they stand in this package."""
    package_dir = Path(__file__).resolve().parent
    segments: dict[str, str] = {}
    for filename, names in SYMBOLS.items():
        segments.update(extract_segments((package_dir / filename).read_text(encoding="utf-8"), names))
    return segments


def kortyn_segments(kortyn_root: Path) -> dict[str, str]:
    """The same definitions as they stand in a Kortyn checkout."""
    path = kortyn_root / KORTYN_FILE
    if not path.is_file():
        raise ProvenanceError(f"no Kortyn source at {path}")
    return extract_segments(path.read_text(encoding="utf-8"), all_symbols())


# --------------------------------------------------------------------------------------------- clock API
class ClockApi(Protocol):
    """The names a clock implementation must provide to be driven by :func:`run_scenario`."""

    Simulation: Any
    Signal: Any
    WakeAt: Any
    Priority: Any
    SimulationError: Any
    stream_rng: Any
    stream_seed: Any


def package_api() -> ClockApi:
    import simclock

    return simclock


def load_api_from_segments(segments: dict[str, str], module_name: str) -> ClockApi:
    """Build a module from extracted definitions alone (no Kortyn dependency is imported)."""
    source = _PRELUDE + "\n\n" + "\n\n\n".join(segments[name] for name in all_symbols()) + "\n"
    module = types.ModuleType(module_name)
    sys.modules[module_name] = module  # dataclasses resolve annotations through sys.modules
    exec(compile(source, f"<{module_name}>", "exec"), module.__dict__)
    return module


# --------------------------------------------------------------------------------------------- scenarios
_GRID = (0.0, 0.0, 0.125, 0.25, 0.25, 0.5, 1.0, 1.5)


def run_scenario(api: ClockApi, seed: int) -> list[str]:
    """Run one generated schedule on ``api`` and return its log (``"<time as hex float> <what happened>"``).

    The schedule depends only on ``seed`` and on the order in which the clock runs events, so two
    implementations produce the same log exactly if they order and time every event identically.
    """
    rng = random.Random(seed)
    sim = api.Simulation(start=rng.choice((0.0, 0.0, 2.5)))
    priorities = list(api.Priority)
    log: list[str] = []

    def note(what: str) -> None:
        log.append(f"{sim.now.hex()} {what}")

    signals = [api.Signal(sim) for _ in range(rng.randint(1, 4))]

    def delay() -> float:
        return rng.choice(_GRID) if rng.random() < 0.8 else rng.uniform(0.0, 2.0)

    def trigger_one(label: str) -> None:
        index = rng.randrange(len(signals))
        if not signals[index].triggered:
            signals[index].trigger(f"{label}>s{index}")
            note(f"{label} triggers s{index}")

    def event(label: str, depth: int) -> Callable[[], None]:
        def callback() -> None:
            note(label)
            roll = rng.random()
            if roll < 0.35 and depth < 4:
                for child in range(rng.randint(1, 2)):
                    sim.at(sim.now + delay(), rng.choice(priorities), event(f"{label}.{child}", depth + 1))
            elif roll < 0.55:
                trigger_one(label)
            elif roll < 0.65:
                note(f"{label} draws {api.stream_rng(seed, label, depth).random().hex()}")
            elif roll < 0.70:
                # A hair in the past (float rounding) counts as "now"; clearly in the past is an error.
                sim.at(sim.now - 1e-12, rng.choice(priorities), event(f"{label}.eps", depth + 1))
                try:
                    sim.at(sim.now - 1.0, api.Priority.TICK, lambda: None)
                except api.SimulationError:
                    note(f"{label} rejected past event")

        return callback

    def worker(index: int) -> Generator[Any, Any, str]:
        seen: list[str] = []
        for step in range(rng.randint(1, 6)):
            if rng.random() < 0.6:
                yield api.WakeAt(sim.now + delay(), rng.choice(priorities))
                note(f"p{index} woke at step {step}")
            else:
                target = rng.randrange(len(signals))
                value = yield signals[target]
                seen.append(str(value))
                note(f"p{index} got {value!r} from s{target}")
        return f"p{index}:{len(seen)}"

    for index in range(rng.randint(5, 25)):
        sim.at(sim.now + delay() * 4.0, rng.choice(priorities), event(f"e{index}", 0))
    processes = [sim.process(worker(index)) for index in range(rng.randint(1, 5))]

    def sweep() -> None:
        note("sweep")
        for index, signal in enumerate(signals):
            if not signal.triggered:
                signal.trigger(f"sweep>s{index}")

    horizon = sim.now + 60.0
    sim.at(horizon, api.Priority.DELIVERY, sweep)

    if rng.random() < 0.5:
        until = sim.now
        while until < horizon:
            until += rng.choice((0.25, 1.0, 7.0, 30.0))
            sim.run(until=until)
            note(f"slice until {until.hex()}")
    sim.run()
    note(f"end after {sim.events_processed} events")
    for process in processes:
        note(f"result {process.result if process.done else 'unfinished'}")
    note(f"stream {api.stream_seed(seed, 'tail', len(log))}")
    return log


def scenario_digest(log: Sequence[str]) -> str:
    return hashlib.sha256("\n".join(log).encode("utf-8")).hexdigest()


def scenario_digests(api: ClockApi, count: int = SCENARIO_COUNT) -> list[str]:
    return [scenario_digest(run_scenario(api, seed)) for seed in range(count)]


# --------------------------------------------------------------------------------------------- comparison
def compare_text(original: dict[str, str], package: dict[str, str]) -> list[str]:
    """Unified diffs of the definitions whose text differs (empty = character-identical)."""
    problems: list[str] = []
    for name in all_symbols():
        if original[name] == package[name]:
            continue
        diff = difflib.unified_diff(
            original[name].splitlines(),
            package[name].splitlines(),
            fromfile=f"kortyn:{name}",
            tofile=f"simclock:{name}",
            lineterm="",
        )
        problems.append("\n".join(diff))
    return problems


def compare_behaviour(original: ClockApi, package: ClockApi, count: int = SCENARIO_COUNT) -> list[str]:
    """Descriptions of the scenarios whose logs differ (empty = bit-identical logs)."""
    problems: list[str] = []
    for seed in range(count):
        expected = run_scenario(original, seed)
        actual = run_scenario(package, seed)
        if expected == actual:
            continue
        line = next(
            (i for i, (a, b) in enumerate(zip(expected, actual, strict=False)) if a != b),
            min(len(expected), len(actual)),
        )
        problems.append(f"seed {seed}: logs differ from entry {line}")
    return problems


def kortyn_commit(kortyn_root: Path) -> str:
    try:
        completed = subprocess.run(
            ["git", "-C", str(kortyn_root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ProvenanceError(f"cannot read the commit of {kortyn_root}: {exc}") from exc
    return completed.stdout.strip()


def build_fixture(kortyn_root: Path) -> dict[str, Any]:
    """Fingerprint of the Kortyn original: text digests per definition and the scenario log digests."""
    segments = kortyn_segments(kortyn_root)
    original = load_api_from_segments(segments, "_kortyn_original_fixture")
    return {
        "version": FIXTURE_VERSION,
        "kortyn_commit": kortyn_commit(kortyn_root),
        "kortyn_file": KORTYN_FILE,
        "python": ".".join(str(part) for part in sys.version_info[:3]),
        "symbols": {name: segment_digest(text) for name, text in segments.items()},
        "scenario_count": SCENARIO_COUNT,
        "scenario_digests": scenario_digests(original),
        "sample_log_seed_0": run_scenario(original, 0),
    }


def check(kortyn_root: Path) -> list[str]:
    """Compare a Kortyn checkout with this package; returns the list of differences."""
    original_segments = kortyn_segments(kortyn_root)
    problems = compare_text(original_segments, package_segments())
    original = load_api_from_segments(original_segments, "_kortyn_original_check")
    problems.extend(compare_behaviour(original, package_api()))
    return problems


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "write"):
        command = sub.add_parser(name)
        command.add_argument("--kortyn", type=Path, required=True, help="path of a Kortyn checkout")
        if name == "write":
            command.add_argument("--fixture", type=Path, required=True, help="fingerprint file to write")
    args = parser.parse_args(argv)
    try:
        if args.command == "write":
            fixture = build_fixture(args.kortyn)
            args.fixture.parent.mkdir(parents=True, exist_ok=True)
            args.fixture.write_text(json.dumps(fixture, indent=2) + "\n", encoding="utf-8")
            print(f"fingerprint of Kortyn {fixture['kortyn_commit'][:8]} written to {args.fixture}")
            return 0
        problems = check(args.kortyn)
    except ProvenanceError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if problems:
        print("\n\n".join(problems))
        print(f"\nFAILED: {len(problems)} difference(s) between Kortyn and simclock", file=sys.stderr)
        return 1
    print(
        f"OK: {len(all_symbols())} definitions are character-identical with Kortyn "
        f"{kortyn_commit(args.kortyn)[:8]}, {SCENARIO_COUNT} scenario logs are bit-identical"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
