"""A simulated person on site.

People are not part of VDA 5050 and nobody steers them: each one walks between a list of work places, stays
a while and moves on. They matter to the robots in one way only: a bay holds one robot *or* one person, so a
robot has to wait while someone works in the bay it wants (and the other way round).

Each person reports position and activity on ``tally/v1/human/<id>/state`` (think of a wearable).
"""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass
from typing import Any

from simclock import Command, Priority, Signal, Simulation, WakeAt, stream_rng
from tally import timebase
from tally.bus import MessageBus
from tally.vda5050.topics import human_topic
from tally.world.sitemap import SiteMap, User
from tally.world.world import EntityKind, World

GIVE_UP_AFTER_S = 30.0


@dataclass(frozen=True)
class HumanSpec:
    id: str
    name: str
    role: str
    start: str  # a footpath node
    places: tuple[str, ...]  # bays this person works in
    speed_mps: float = 1.3
    stay_s: tuple[float, float] = (20.0, 60.0)


class SimHuman:
    def __init__(
        self,
        sim: Simulation,
        world: World,
        bus: MessageBus,
        spec: HumanSpec,
        seed: int,
        *,
        report_interval_s: float = 1.0,
    ) -> None:
        if len(spec.places) < 2:
            raise ValueError(f"{spec.id}: a person needs at least two work places")
        self._sim = sim
        self._world = world
        self._bus = bus
        self._site: SiteMap = world.site
        self.spec = spec
        self.id = spec.id
        self._seed = seed
        self._report_interval_s = report_interval_s
        self._header_id = 0
        self._node = spec.start
        self._moving = False
        self._activity = "bereit"
        self._target: str | None = None

    def start(self) -> None:
        self._world.add_entity(self.id, EntityKind.HUMAN, self.spec.start)
        self._publish()
        self._sim.process(self._live())
        self._sim.process(self._report())

    # ------------------------------------------------------------------ behaviour
    def _live(self) -> Generator[Command, Any, None]:
        trip = 0
        while True:
            rng = stream_rng(self._seed, "human", self.id, trip)
            trip += 1
            choices = [place for place in self.spec.places if place != self._node]
            self._target = rng.choice(choices)
            route = self._site.route(self._node, self._target, User.HUMAN)
            if route is None:
                raise RuntimeError(f"{self.id}: no footpath from {self._node} to {self._target}")
            reached = True
            for node_id in route.nodes[1:]:
                if not self._world.is_free(node_id):
                    self._set(False, f"wartet vor {node_id}")
                    if not (yield from self._wait_for(node_id)):
                        reached = False
                        break
                edge = self._site.edge_between(self._node, node_id, User.HUMAN)
                self._world.depart(self.id, node_id, edge.length / self.spec.speed_mps)
                self._set(True, f"geht zu {self._target}")
                yield WakeAt(self._sim.now + edge.length / self.spec.speed_mps)
                self._node = self._world.arrive(self.id)
            if not reached:
                continue  # the bay stayed occupied: go somewhere else
            self._set(False, f"arbeitet in {self._node}")
            yield WakeAt(self._sim.now + rng.uniform(*self.spec.stay_s))

    def _wait_for(self, node_id: str) -> Generator[Command, Any, bool]:
        """Wait until ``node_id`` is free; ``False`` if that takes longer than a person is willing to wait."""
        deadline = self._sim.now + GIVE_UP_AFTER_S
        while not self._world.is_free(node_id):
            event = Signal(self._sim)

            def fire(_value: Any = None, event: Signal = event) -> None:
                if not event.triggered:
                    event.trigger()

            self._world.freed(node_id).wait(fire)
            self._sim.at(deadline, Priority.TICK, fire)
            yield event
            if self._sim.now >= deadline and not self._world.is_free(node_id):
                return False
        return True

    def _set(self, moving: bool, activity: str) -> None:
        self._moving = moving
        self._activity = activity
        self._publish()

    # ------------------------------------------------------------------ reporting
    def _report(self) -> Generator[Command, Any, None]:
        while True:
            yield WakeAt(self._sim.now + self._report_interval_s)
            self._publish()

    def _publish(self) -> None:
        x, y = self._world.xy(self.id)
        payload = {
            "headerId": self._header_id,
            "timestamp": timebase.timestamp(self._sim.now),
            "humanId": self.id,
            "name": self.spec.name,
            "role": self.spec.role,
            "position": {"x": round(x, 3), "y": round(y, 3), "mapId": self._site.map_id},
            "lastNodeId": self._node,
            "targetNodeId": self._target,
            "moving": self._moving,
            "activity": self._activity,
        }
        self._header_id += 1
        self._bus.publish(human_topic(self.id), payload, sender=f"human/{self.id}")
