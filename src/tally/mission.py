"""A complete mission run: the standard scene plus the dispatcher, one goal, optionally one breakdown."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from tally.dispatch.dispatcher import Dispatcher, Goal
from tally.scenario import DEFAULT_FLEET, DEFAULT_PEOPLE, Scenario, build_scenario
from tally.sim.failures import Failure, random_failure
from tally.sim.human import HumanSpec, Verhalten
from tally.sim.robot import RobotSpec
from tally.world.sites import basis_alpha

STANDARD_GOAL = ("Halle 2", "Lager")


@dataclass
class Mission:
    scene: Scenario
    dispatcher: Dispatcher
    goal: Goal | None  # the goal given at the start, if any
    failures: tuple[Failure, ...]

    def run(self, until_s: float) -> None:
        self.scene.run(until_s)

    def run_until_done(self, max_s: float = 3600.0, step_s: float = 5.0) -> float:
        """Run until the dispatcher has nothing left to do (or ``max_s``); returns the simulation time."""
        sim = self.scene.sim
        while sim.now < max_s and not self.dispatcher.idle():
            sim.run(until=min(max_s, sim.now + step_s))
        return sim.now


def build_mission(
    seed: int = 0,
    *,
    with_failure: bool = True,
    failures: Sequence[Failure] | None = None,
    handle_failures: bool = True,
    last_will: bool = True,
    goal: tuple[str, str] | None = STANDARD_GOAL,
    second_access: bool = True,
    prefer_orphans: bool = True,
    fleet: Sequence[RobotSpec] = DEFAULT_FLEET,
    human_tasks: bool = True,
    relocation: bool = True,
    prefer_relocated: bool = True,
    fremde: Sequence[RobotSpec] = (),
    state_timeout_s: float = 12.0,
    verhalten: Verhalten = Verhalten.SELBST,
    people: Sequence[HumanSpec] | None = None,
    accept_timeout_s: float = 120.0,
    done_timeout_s: float = 900.0,
) -> Mission:
    """Standard scene, dispatcher started, goal "clear Halle 2 into the Lager" submitted at time 0
    (``goal=None``: no goal yet, e.g. because it will be given as a sentence).

    ``failures`` overrides the random breakdown; ``handle_failures=False`` gives a dispatcher that ignores
    breakdowns (the baseline for measuring what reassignment is worth). ``second_access=False`` and
    ``prefer_orphans=False`` restore the map and the allocation rule of phase 2 (before/after comparisons).
    ``human_tasks=False`` restores the MVP's behaviour: a load on a dead robot is only reported, no person is
    given a task. ``relocation=False`` restores the behaviour up to phase 8: a crate in a pick-up bay a dead
    robot blocks is only reported. ``prefer_relocated=False`` restores the rule of phase 9: a crate a person
    carried out of a blocked bay waits in line like any other. ``verhalten`` says how the simulated people
    answer tasks (see :class:`~tally.sim.human.Verhalten`).

    ``fremde`` are robots the dispatcher leads but the simulation does not contain: they live elsewhere
    and talk over a real broker (see :mod:`tally.mqtt.bruecke`). ``state_timeout_s`` is how long a robot may
    stay silent before it counts as broken down.
    """
    if failures is None:
        serials = [spec.serial_number for spec in fleet]
        failures = [random_failure(seed, serials)] if with_failure else []
    scene = build_scenario(
        seed,
        site=basis_alpha(second_access),
        fleet=fleet,
        failures=failures,
        last_will=last_will,
        start=False,
        verhalten=verhalten,
        people=DEFAULT_PEOPLE if people is None else people,
    )
    dispatcher = Dispatcher(
        scene.sim,
        scene.bus,
        scene.site,
        (*scene.fleet, *fremde),
        scene.items,
        state_timeout_s=state_timeout_s,
        handle_failures=handle_failures,
        prefer_orphans=prefer_orphans,
        human_tasks=human_tasks,
        relocation=relocation,
        prefer_relocated=prefer_relocated,
        accept_timeout_s=accept_timeout_s,
        done_timeout_s=done_timeout_s,
    )
    dispatcher.start()
    scene.start()
    mission_goal = dispatcher.clear_zone(*goal) if goal is not None else None
    return Mission(scene, dispatcher, mission_goal, tuple(failures))
