"""simclock: a deterministic virtual clock for simulations (extracted from Kortyn, standard library only).

from simclock import Priority, Simulation, WakeAt

sim = Simulation()

def robot():
    yield WakeAt(sim.now + 12.5)      # "drive for 12.5 simulated seconds"; no real time passes
    return sim.now

assert sim.run_process(robot()) == 12.5
"""

from simclock.core import (
    TIME_EPS_S,
    Command,
    Priority,
    Process,
    Signal,
    Simulation,
    SimulationError,
    WakeAt,
)
from simclock.streams import stream_rng, stream_seed

__version__ = "0.1.0"

__all__ = [
    "TIME_EPS_S",
    "Command",
    "Priority",
    "Process",
    "Signal",
    "Simulation",
    "SimulationError",
    "WakeAt",
    "__version__",
    "stream_rng",
    "stream_seed",
]
