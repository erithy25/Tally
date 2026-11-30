"""The standard scene: Basis Alpha with five robots of three makes, two people and eight crates in Halle 2."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from simclock import Simulation
from tally.bus import MessageBus
from tally.sim.failures import Failure, schedule_failures
from tally.sim.human import HumanSpec, SimHuman, Verhalten
from tally.sim.robot import INSPECT, TRANSPORT, RobotSpec, SimRobot
from tally.trace import Trace
from tally.world.sitemap import SiteMap
from tally.world.sites import basis_alpha, walk_node_of
from tally.world.world import World

DEFAULT_FLEET: tuple[RobotSpec, ...] = (
    RobotSpec("atlas-1", "Nordbot", "Atlas 1", speed_mps=1.2, capabilities=(TRANSPORT,), home="P1"),
    RobotSpec("atlas-2", "Nordbot", "Atlas 2", speed_mps=1.2, capabilities=(TRANSPORT,), home="P2"),
    RobotSpec("mule-1", "Ferrum", "Mule 1", speed_mps=0.8, capabilities=(TRANSPORT,), home="P3"),
    RobotSpec("mule-2", "Ferrum", "Mule 2", speed_mps=0.8, capabilities=(TRANSPORT,), home="P4"),
    RobotSpec("scout-1", "Lumen", "Scout 1", speed_mps=1.6, capabilities=(INSPECT,), home="P5"),
)

# The fleet of the MVP acceptance (phase 5): still five robots, but two of them can inspect. With a single
# inspector, losing it made every final check impossible, which measured the fleet list, not the dispatcher.
ACCEPTANCE_FLEET: tuple[RobotSpec, ...] = (
    RobotSpec("atlas-1", "Nordbot", "Atlas 1", speed_mps=1.2, capabilities=(TRANSPORT,), home="P1"),
    RobotSpec("atlas-2", "Nordbot", "Atlas 2", speed_mps=1.2, capabilities=(TRANSPORT,), home="P2"),
    RobotSpec("mule-1", "Ferrum", "Mule 1", speed_mps=0.8, capabilities=(TRANSPORT,), home="P3"),
    RobotSpec("scout-2", "Lumen", "Scout 2", speed_mps=1.6, capabilities=(INSPECT,), home="P4"),
    RobotSpec("scout-1", "Lumen", "Scout 1", speed_mps=1.6, capabilities=(INSPECT,), home="P5"),
)

FLEETS: dict[str, tuple[RobotSpec, ...]] = {"standard": DEFAULT_FLEET, "abnahme": ACCEPTANCE_FLEET}

DEFAULT_PEOPLE: tuple[HumanSpec, ...] = (
    HumanSpec("m1", "Mira", "Technik", start=walk_node_of("W-A"), places=("W-A", "H1-A", "H1-B", "S-A")),
    HumanSpec("m2", "Jonas", "Logistik", start=walk_node_of("L-B"), places=("L-A", "L-B", "L-C", "H2-B")),
)

DEFAULT_ITEMS: Mapping[str, str] = {
    "K1": "H2-A", "K2": "H2-A", "K3": "H2-A",
    "K4": "H2-B", "K5": "H2-B", "K6": "H2-B",
    "K7": "H2-C", "K8": "H2-C",
}  # fmt: skip


@dataclass
class Scenario:
    """One wired-up simulation: clock, event log, broker, world, robots and people."""

    seed: int
    sim: Simulation
    trace: Trace
    bus: MessageBus
    site: SiteMap
    world: World
    robots: dict[str, SimRobot]
    humans: dict[str, SimHuman]
    fleet: tuple[RobotSpec, ...]
    items: dict[str, str]

    started: bool = False
    _failures: tuple[Failure, ...] = ()

    def start(self) -> None:
        """Robots and people come to life (anything that wants to hear their first messages must already
        be subscribed)."""
        if self.started:
            return
        self.started = True
        for robot in self.robots.values():
            robot.start()
        for human in self.humans.values():
            human.start()
        schedule_failures(self.sim, self.robots, self._failures)

    def run(self, until_s: float) -> None:
        self.start()
        self.sim.run(until=until_s)


def build_scenario(
    seed: int = 0,
    *,
    site: SiteMap | None = None,
    fleet: Sequence[RobotSpec] = DEFAULT_FLEET,
    people: Sequence[HumanSpec] = DEFAULT_PEOPLE,
    items: Mapping[str, str] = DEFAULT_ITEMS,
    failures: Sequence[Failure] = (),
    latency_s: float = 0.02,
    last_will: bool = True,
    start: bool = True,
    verhalten: Verhalten = Verhalten.SELBST,
) -> Scenario:
    """Build the scene. With ``start`` (default) robots and people start at simulation time 0; pass
    ``start=False`` to subscribe to the bus first and call :meth:`Scenario.start` afterwards.
    ``verhalten`` says how the people answer tasks they are offered (by themselves, or on the screen)."""
    sim = Simulation()
    trace = Trace(sim)
    bus = MessageBus(sim, trace, latency_s=latency_s, last_will=last_will)
    site = site if site is not None else basis_alpha()
    world = World(sim, site, trace)
    trace.record("scenario", seed=seed, map=site.map_id, robots=[spec.serial_number for spec in fleet])
    for item_id, node_id in sorted(items.items()):
        world.add_item(item_id, node_id)
    robots = {spec.serial_number: SimRobot(sim, world, bus, spec) for spec in fleet}
    humans = {spec.id: SimHuman(sim, world, bus, spec, seed, verhalten=verhalten) for spec in people}
    scenario = Scenario(
        seed,
        sim,
        trace,
        bus,
        site,
        world,
        robots,
        humans,
        tuple(fleet),
        dict(items),
        _failures=tuple(failures),
    )
    if start:
        scenario.start()
    return scenario
