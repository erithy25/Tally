"""A stand-in for fleet control that only keeps robots moving (phase 1, before the dispatcher exists).

Whenever a robot is idle it gets an order to a randomly chosen bay that no other robot stands in or is heading
for. There is no task logic and no failure handling; robots queue behind whatever blocks them. It exists so
that movement, messages and failures can be tested without the real dispatcher.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from simclock import Simulation, stream_rng
from tally import timebase
from tally.bus import MessageBus, Payload
from tally.vda5050.messages import Order, OrderEdge, OrderNode, State
from tally.vda5050.topics import Topic, all_robots, parse_robot_topic, robot_topic
from tally.world.sitemap import NodeKind, Route, SiteMap, User

if TYPE_CHECKING:
    from tally.scenario import Scenario

SENDER = "patrol"


def order_for_route(
    route: Route,
    *,
    order_id: str,
    manufacturer: str,
    serial_number: str,
    header_id: int,
    sim_time: float,
    description: str | None = None,
) -> Order:
    """A fully released VDA 5050 order along ``route`` (nodes get even, edges odd sequence numbers)."""
    return Order(
        header_id=header_id,
        timestamp=timebase.timestamp(sim_time),
        manufacturer=manufacturer,
        serial_number=serial_number,
        order_id=order_id,
        order_update_id=0,
        order_description=description,
        nodes=[
            OrderNode(node_id=node_id, sequence_id=2 * index) for index, node_id in enumerate(route.nodes)
        ],
        edges=[
            OrderEdge(edge_id=edge_id, sequence_id=2 * index + 1) for index, edge_id in enumerate(route.edges)
        ],
    )


class Patrol:
    def __init__(self, sim: Simulation, bus: MessageBus, site: SiteMap, seed: int) -> None:
        self._sim = sim
        self._bus = bus
        self._site = site
        self._seed = seed
        self._sent: dict[str, int] = {}
        self._waiting_for: dict[str, str] = {}  # serial number -> order id not yet seen in a state
        self._heading_for: dict[str, str] = {}  # serial number -> bay it was last sent to
        self._at: dict[str, str] = {}  # serial number -> node it last reported
        self._destinations = sorted(node.id for node in site.nodes.values() if node.kind is NodeKind.BAY)
        self.orders_sent = 0

    def start(self) -> None:
        self._bus.subscribe(all_robots(Topic.STATE), self._on_state)

    def _on_state(self, topic: str, payload: Payload) -> None:
        parsed = parse_robot_topic(topic)
        if parsed is None:
            return
        manufacturer, serial_number, _ = parsed
        state = State.from_wire(payload)
        self._at[serial_number] = state.last_node_id
        pending = self._waiting_for.get(serial_number)
        if pending is not None:
            if state.order_id != pending:
                return  # our last order has not reached the robot yet
            del self._waiting_for[serial_number]
        if state.fatal_error() is not None or (state.order_id and not state.order_finished):
            return
        count = self._sent.get(serial_number, 0)
        rng = stream_rng(self._seed, "patrol", serial_number, count)
        taken = {node for other, node in self._heading_for.items() if other != serial_number}
        taken |= {node for other, node in self._at.items() if other != serial_number}
        candidates = [node for node in self._destinations if node != state.last_node_id and node not in taken]
        if not candidates:
            return
        destination = rng.choice(candidates)
        route = self._site.route(state.last_node_id, destination, User.ROBOT)
        if route is None:
            return
        self._heading_for[serial_number] = destination
        order = order_for_route(
            route,
            order_id=f"patrol-{serial_number}-{count}",
            manufacturer=manufacturer,
            serial_number=serial_number,
            header_id=count,
            sim_time=self._sim.now,
            description="Zufallsfahrt",
        )
        self._sent[serial_number] = count + 1
        self._waiting_for[serial_number] = order.order_id
        self.orders_sent += 1
        self._bus.publish(
            robot_topic(manufacturer, serial_number, Topic.ORDER), order.to_wire(), sender=SENDER
        )


def run_patrol_scene(
    seed: int, *, with_failure: bool = True, until_s: float = 600.0, fleet: str = "standard"
) -> Scenario:
    """The phase-1 standard run: full scene, random drives, optionally one random breakdown."""
    from tally.scenario import FLEETS, build_scenario
    from tally.sim.failures import random_failure

    robots = FLEETS[fleet]
    failures = [random_failure(seed, [spec.serial_number for spec in robots])] if with_failure else []
    scene = build_scenario(seed, fleet=robots, failures=failures)
    Patrol(scene.sim, scene.bus, scene.site, seed).start()
    scene.run(until_s)
    return scene
