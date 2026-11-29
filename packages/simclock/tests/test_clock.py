"""Kortyn's own tests of the clock and the random streams, run against ``simclock``.

Taken from ``tests/test_virtual_time.py`` (sections "clock" and "random") of Kortyn commit ``a35cf7d7``;
only the import below differs from the original.
"""

from __future__ import annotations

import pytest

from simclock import (
    Priority,
    Signal,
    Simulation,
    SimulationError,
    WakeAt,
    stream_rng,
    stream_seed,
)


# --------------------------------------------------------------------------------------------- clock
def test_events_run_in_time_then_priority_then_insertion_order():
    sim = Simulation()
    log: list[str] = []
    sim.at(2.0, Priority.TICK, lambda: log.append("tick@2"))
    sim.at(1.0, Priority.TICK, lambda: log.append("tick@1"))
    sim.at(2.0, Priority.DELIVERY, lambda: log.append("delivery@2"))
    sim.at(2.0, Priority.BRAIN, lambda: log.append("brain@2a"))
    sim.at(2.0, Priority.BRAIN, lambda: log.append("brain@2b"))
    sim.run()
    assert log == ["tick@1", "delivery@2", "brain@2a", "brain@2b", "tick@2"]
    assert sim.now == 2.0
    assert sim.events_processed == 5


def test_run_until_stops_at_the_horizon_and_advances_the_clock():
    sim = Simulation()
    log: list[float] = []
    for t in (0.5, 1.0, 1.5):
        sim.at(t, Priority.TICK, lambda t=t: log.append(t))
    sim.run(until=1.0)
    assert log == [0.5, 1.0]
    assert sim.now == 1.0
    sim.run(until=1.2)
    assert sim.now == 1.2
    sim.run()
    assert log == [0.5, 1.0, 1.5]


def test_events_in_the_past_are_rejected_but_rounding_is_tolerated():
    sim = Simulation(start=1.0)
    with pytest.raises(SimulationError, match="before now"):
        sim.at(0.5, Priority.TICK, lambda: None)
    sim.at(1.0 - 1e-12, Priority.TICK, lambda: None)  # float rounding: treated as "now"
    with pytest.raises(SimulationError, match="finite"):
        sim.at(float("nan"), Priority.TICK, lambda: None)


def test_processes_wait_for_time_and_signals_and_return_results():
    sim = Simulation()
    signal = Signal(sim)
    sim.at(3.0, Priority.DELIVERY, lambda: signal.trigger("plan"))

    def robot():
        yield WakeAt(1.0)
        first = sim.now
        value = yield signal
        return first, sim.now, value

    assert sim.run_process(robot()) == (1.0, 3.0, "plan")


def test_waiting_on_an_already_triggered_signal_resumes_immediately():
    sim = Simulation()
    signal = Signal(sim)
    signal.trigger(7)

    def waiter():
        value = yield signal
        return value

    assert sim.run_process(waiter()) == 7
    with pytest.raises(SimulationError, match="twice"):
        signal.trigger(8)


def test_deadlock_and_bad_commands_are_reported():
    sim = Simulation()

    def stuck():
        yield Signal(sim)

    with pytest.raises(SimulationError, match="deadlock"):
        sim.run_process(stuck())

    def bad():
        yield 1.0

    with pytest.raises(SimulationError, match="expected WakeAt or Signal"):
        Simulation().run_process(bad())


# --------------------------------------------------------------------------------------------- random
def test_stream_seeds_are_stable_and_independent():
    # Fixed value: the derivation must not change between processes or Python versions (reproducibility).
    assert stream_seed(1000, 0, "kortyn-agent-0", "service", 8) == stream_seed(
        1000, 0, "kortyn-agent-0", "service", 8
    )
    assert stream_seed(1, "a") == 6125863210126610986
    assert stream_seed(1000, "service", 8) != stream_seed(1000, "service", 16)
    assert stream_seed(1000, "service", 8) != stream_seed(1001, "service", 8)
    assert stream_rng(5, "x").random() == stream_rng(5, "x").random()
