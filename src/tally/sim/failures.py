"""Robot breakdowns, drawn from a seed so that "random" failures repeat exactly."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import partial

from simclock import Priority, Simulation, stream_rng
from tally.sim.robot import FailureKind, SimRobot

SILENT_SHARE = 0.7


@dataclass(frozen=True)
class Failure:
    robot: str  # serial number
    at_s: float
    kind: FailureKind


def random_failure(
    seed: int, robots: Sequence[str], window_s: tuple[float, float] = (20.0, 240.0)
) -> Failure:
    """One breakdown: which robot, when (uniform in ``window_s``) and how (70 % silent, 30 % reported)."""
    if not robots:
        raise ValueError("no robots to fail")
    rng = stream_rng(seed, "failure")
    robot = rng.choice(sorted(robots))
    at_s = round(rng.uniform(*window_s), 3)
    kind = FailureKind.SILENT if rng.random() < SILENT_SHARE else FailureKind.FATAL
    return Failure(robot, at_s, kind)


def schedule_failures(sim: Simulation, robots: Mapping[str, SimRobot], failures: Sequence[Failure]) -> None:
    for failure in failures:
        if failure.robot not in robots:
            raise KeyError(f"unknown robot {failure.robot!r}")
        sim.at(failure.at_s, Priority.TICK, partial(robots[failure.robot].fail, failure.kind))
