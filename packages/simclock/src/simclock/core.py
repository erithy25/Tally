"""Discrete-event simulation core: a virtual clock, events, processes and signals.

Nothing here waits for real time. Events sit in a queue ordered by (time, priority, insertion); the clock
jumps from one event to the next, so a simulated day runs in seconds and two runs with the same inputs
execute exactly the same events in exactly the same order.

Event order at equal times follows :class:`Priority`: deliveries, then controller ("brain") events, then
resumed processes, then ticks. A message that arrives exactly at a tick's start is therefore seen by that
tick.

Provenance: every definition below is taken verbatim from Kortyn (``kortyn/virtual_time.py``, commit
``a35cf7d7``); ``simclock.provenance`` and the test suite verify that character for character. Do not edit
these definitions here; extensions belong in separate modules.
"""

from __future__ import annotations

import heapq
import itertools
import math
from collections.abc import Callable, Generator
from dataclasses import dataclass
from enum import IntEnum
from functools import partial
from typing import Any, cast

# Scheduling an event this little in the past (float rounding) is treated as "now".
TIME_EPS_S = 1e-9


class SimulationError(RuntimeError):
    """Inconsistent use of the simulation (event in the past, deadlock, process misuse)."""


class Priority(IntEnum):
    """Order of events that fall on the same instant (lower first)."""

    DELIVERY = 0  # a message reaches a robot: visible to a tick at the same instant
    BRAIN = 1  # a request reaches the Brain, a service completes
    RESUME = 2  # a process waiting for a signal continues
    TICK = 3  # a control tick: sees everything up to and including its start time


@dataclass(frozen=True)
class WakeAt:
    """Process command: continue at simulation time ``time``."""

    time: float
    priority: Priority = Priority.TICK


class Signal:
    """One-shot event inside the simulation; a process can wait for it with ``value = yield signal``."""

    def __init__(self, sim: Simulation) -> None:
        self._sim = sim
        self.triggered = False
        self.value: Any = None
        self._waiters: list[Callable[[Any], None]] = []

    def trigger(self, value: Any = None) -> None:
        if self.triggered:
            raise SimulationError("signal triggered twice")
        self.triggered = True
        self.value = value
        waiters, self._waiters = self._waiters, []
        for waiter in waiters:
            self._sim.at(self._sim.now, Priority.RESUME, partial(waiter, value))

    def wait(self, callback: Callable[[Any], None]) -> None:
        if self.triggered:
            self._sim.at(self._sim.now, Priority.RESUME, partial(callback, self.value))
        else:
            self._waiters.append(callback)


Command = WakeAt | Signal


class Process[T]:
    """A generator driven by the simulation: yields :class:`WakeAt` or :class:`Signal`, returns ``T``."""

    def __init__(self, sim: Simulation, generator: Generator[Command, Any, T]) -> None:
        self._sim = sim
        self._generator = generator
        self.done = False
        self._result: T | None = None
        sim.at(sim.now, Priority.RESUME, partial(self._resume, None))

    @property
    def result(self) -> T:
        if not self.done:
            raise SimulationError("process has not finished")
        return cast(T, self._result)

    def _resume(self, value: Any) -> None:
        try:
            command = self._generator.send(value)
        except StopIteration as stop:
            self.done = True
            self._result = cast(T, stop.value)
            return
        if isinstance(command, WakeAt):
            self._sim.at(command.time, command.priority, partial(self._resume, None))
        elif isinstance(command, Signal):
            command.wait(self._resume)
        else:
            raise SimulationError(f"process yielded {command!r}; expected WakeAt or Signal")


class Simulation:
    """Event loop with a virtual clock: events run in (time, priority, insertion) order."""

    def __init__(self, start: float = 0.0) -> None:
        if not math.isfinite(start):
            raise SimulationError(f"start time must be finite, got {start}")
        self._now = start
        self._queue: list[tuple[float, int, int, Callable[[], None]]] = []
        self._sequence = itertools.count()
        self.events_processed = 0

    @property
    def now(self) -> float:
        return self._now

    def at(self, time: float, priority: Priority, callback: Callable[[], None]) -> None:
        """Schedule ``callback`` at simulation time ``time``."""
        if not math.isfinite(time):
            raise SimulationError(f"event time must be finite, got {time}")
        if time < self._now:
            if time < self._now - TIME_EPS_S:
                raise SimulationError(f"event at t={time:.9f} s lies before now={self._now:.9f} s")
            time = self._now
        heapq.heappush(self._queue, (time, int(priority), next(self._sequence), callback))

    def process[T](self, generator: Generator[Command, Any, T]) -> Process[T]:
        return Process(self, generator)

    def step(self) -> bool:
        """Run the next event; ``False`` if none is left."""
        if not self._queue:
            return False
        time, _, _, callback = heapq.heappop(self._queue)
        self._now = time
        callback()
        self.events_processed += 1
        return True

    def run(self, until: float | None = None) -> None:
        """Run all events up to and including ``until`` (all events if ``None``)."""
        while self._queue and (until is None or self._queue[0][0] <= until):
            self.step()
        if until is not None and until > self._now:
            self._now = until

    def run_process[T](self, generator: Generator[Command, Any, T]) -> T:
        """Start ``generator`` as a process and run events until it has finished."""
        process = self.process(generator)
        while not process.done:
            if not self.step():
                raise SimulationError("deadlock: the process waits, but no event is scheduled")
        return process.result
