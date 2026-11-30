"""A simulated mobile robot that speaks VDA 5050 (version 3.0.0) and nothing else.

The robot knows the map and its own body. It receives ``order`` and ``instantActions`` messages, drives node
by node, runs the actions attached to nodes and reports ``state``, ``visualization`` and ``connection``. It
never talks to fleet control directly, so a real robot of any brand could take its place.

Safety is the robot's own business, as in the standard: it enters the next node only when that node is
physically free (as if it had a distance sensor) and waits otherwise.

Failures:

* ``silent``: the robot dies without a word. Nothing is published any more; after 1.5 keep-alive intervals
  the broker publishes the robot's last will (``CONNECTION_BROKEN``).
* ``fatal``: the robot stops and keeps reporting a state with an error of level ``FATAL``.

In both cases it stays where it is and keeps blocking its node (two nodes if it was driving).
"""

from __future__ import annotations

import itertools
from collections.abc import Generator, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from pydantic import ValidationError

from simclock import Command, Priority, Signal, Simulation, WakeAt
from tally import timebase
from tally.bus import MessageBus, Payload
from tally.vda5050.messages import (
    Action,
    ActionState,
    ActionStatus,
    Connection,
    ConnectionState,
    EdgeState,
    Error,
    ErrorLevel,
    Info,
    InstantActions,
    Load,
    MobileRobotPosition,
    NodeState,
    Order,
    OrderNode,
    PowerSupply,
    Reference,
    State,
    Velocity,
    Visualization,
)
from tally.vda5050.topics import Topic, robot_topic
from tally.world.sitemap import MapError, SiteMap, User
from tally.world.world import EntityKind, World

SOC_PER_METRE = 0.02  # percent of battery per metre driven (no charging in the MVP)

TRANSPORT = "transport"
INSPECT = "inspect"
_ACTION_CAPABILITY = {"pick": TRANSPORT, "drop": TRANSPORT, "inspect": INSPECT}


class FailureKind(StrEnum):
    SILENT = "silent"
    FATAL = "fatal"


@dataclass(frozen=True)
class RobotSpec:
    """What a robot is: identity for the protocol, a name for people, and what it can do."""

    serial_number: str
    manufacturer: str
    name: str
    speed_mps: float
    capabilities: tuple[str, ...]
    home: str
    pick_s: float = 8.0
    drop_s: float = 8.0
    inspect_s: float = 10.0
    # For robots that are not Tally's own (phase 10). A foreign robot does not know Tally's map, so its
    # orders carry the position of every node; and its maker may ask for parameters of its own on "pick"
    # and "drop" (action type -> parameter -> value). Tally's simulated robots need neither.
    positions_in_orders: bool = False
    edge_endpoints: bool = False  # also name the start and end node of every edge (as up to VDA 5050 2.1)
    action_parameters: Mapping[str, Mapping[str, Any]] = field(default_factory=lambda: MappingProxyType({}))

    @property
    def client_id(self) -> str:
        return f"{self.manufacturer}/{self.serial_number}"


class SimRobot:
    def __init__(
        self,
        sim: Simulation,
        world: World,
        bus: MessageBus,
        spec: RobotSpec,
        *,
        state_interval_s: float = 5.0,
        visualization_interval_s: float = 1.0,
        keep_alive_s: float = 5.0,
    ) -> None:
        self._sim = sim
        self._world = world
        self._bus = bus
        self._site: SiteMap = world.site
        self.spec = spec
        self.id = spec.serial_number
        self._state_interval_s = state_interval_s
        self._visualization_interval_s = visualization_interval_s
        self._keep_alive_s = keep_alive_s
        self._header_ids: dict[Topic, int] = {}
        self._last_state_header_id = 0
        # order bookkeeping
        self._order: Order | None = None
        self._nodes: list[OrderNode] = []
        self._index = 0  # position of the last reached node in ``_nodes``
        self._order_open = False  # there is still something to drive or do
        self._last_node_id = spec.home
        self._last_node_sequence_id = 0
        self._driving = False
        self._action_states: list[ActionState] = []
        self._instant_action_states: list[ActionState] = []
        self._errors: list[Error] = []
        self._information: list[Info] = []
        self._soc = 100.0
        self._cancel_action_id: str | None = None
        self._interrupt: Signal | None = None
        self.failed: FailureKind | None = None

    # ------------------------------------------------------------------ life cycle
    def start(self) -> None:
        """Put the robot on its home node, connect it to the broker and start its processes."""
        self._world.add_entity(self.id, EntityKind.ROBOT, self.spec.home)
        connection_topic = self._topic(Topic.CONNECTION)
        will = Connection(
            header_id=0,
            timestamp=timebase.timestamp(self._sim.now),
            manufacturer=self.spec.manufacturer,
            serial_number=self.spec.serial_number,
            connection_state=ConnectionState.CONNECTION_BROKEN,
        )
        self._bus.connect(
            self.spec.client_id,
            will_topic=connection_topic,
            will_payload=will.to_wire(),
            keep_alive_s=self._keep_alive_s,
        )
        online = Connection(
            header_id=self._next_header_id(Topic.CONNECTION),
            timestamp=timebase.timestamp(self._sim.now),
            manufacturer=self.spec.manufacturer,
            serial_number=self.spec.serial_number,
            connection_state=ConnectionState.ONLINE,
        )
        self._bus.publish(connection_topic, online.to_wire(), sender=self.spec.client_id, retain=True)
        self._bus.subscribe(self._topic(Topic.ORDER), self._on_order)
        self._bus.subscribe(self._topic(Topic.INSTANT_ACTIONS), self._on_instant_actions)
        self._publish_state()
        self._sim.process(self._drive())
        self._sim.process(self._heartbeat())

    def fail(self, kind: FailureKind) -> None:
        """The robot breaks down now."""
        if self.failed is not None:
            return
        self.failed = kind
        self._world.freeze(self.id)
        self._driving = False
        if kind is FailureKind.FATAL:
            self._errors.append(
                Error(
                    error_type="DRIVE_FAILURE",
                    error_level=ErrorLevel.FATAL,
                    error_description="Antrieb ausgefallen, Roboter steht",
                    error_references=[Reference(reference_key="nodeId", reference_value=self._last_node_id)],
                )
            )
            self._publish_state()

    # ------------------------------------------------------------------ helpers
    def _topic(self, topic: Topic) -> str:
        return robot_topic(self.spec.manufacturer, self.spec.serial_number, topic)

    def _next_header_id(self, topic: Topic) -> int:
        value = self._header_ids.get(topic, 0)
        self._header_ids[topic] = value + 1
        return value

    def _wait(self, *signals: Signal) -> Signal:
        """Signal that triggers when any of ``signals`` does or when the robot is interrupted (new order,
        cancel)."""
        event = Signal(self._sim)

        def fire(_value: Any) -> None:
            if not event.triggered:
                event.trigger()

        for signal in signals:
            signal.wait(fire)
        self._interrupt = event
        return event

    def _interrupt_now(self) -> None:
        if self._interrupt is not None and not self._interrupt.triggered:
            self._interrupt.trigger()

    def _add_error(self, error_type: str, level: ErrorLevel, description: str, **references: str) -> None:
        self._errors.append(
            Error(
                error_type=error_type,
                error_level=level,
                error_description=description,
                error_references=[
                    Reference(reference_key=key, reference_value=value) for key, value in references.items()
                ],
            )
        )

    # ------------------------------------------------------------------ incoming messages
    def _on_order(self, _topic: str, payload: Payload) -> None:
        if self.failed is not None:
            return
        try:
            order = Order.from_wire(payload)
        except ValidationError as exc:
            self._add_error(
                "VALIDATION_ERROR", ErrorLevel.WARNING, f"order not understood: {exc.error_count()} errors"
            )
            self._publish_state()
            return
        problem = self._order_problem(order)
        if problem is not None:
            error_type, description = problem
            self._add_error(error_type, ErrorLevel.WARNING, description, orderId=order.order_id)
            self._publish_state()
            return
        self._order = order
        self._nodes = sorted(order.nodes, key=lambda node: node.sequence_id)
        self._index = 0
        self._order_open = True
        self._last_node_sequence_id = self._nodes[0].sequence_id
        self._action_states = [
            ActionState(action_id=a.action_id, action_type=a.action_type, action_status=ActionStatus.WAITING)
            for node in self._nodes
            for a in node.actions
        ]
        self._instant_action_states = []
        self._errors = [e for e in self._errors if e.error_level != ErrorLevel.WARNING]
        self._cancel_action_id = None
        self._publish_state()
        self._interrupt_now()

    def _order_problem(self, order: Order) -> tuple[str, str] | None:
        """Why ``order`` cannot be accepted (VDA 5050 error type and a description), or ``None``."""
        if self._order is not None and order.order_id == self._order.order_id:
            if order.order_update_id <= self._order.order_update_id:
                return "SAME_ORDER_UPDATE_ID", "order with this orderId and orderUpdateId was received before"
            return "VALIDATION_ERROR", "order updates are not supported; send a new order"
        if self._order_open:
            return "OTHER_ORDER_ACTIVE", "another order is still active"
        if not order.nodes:
            return "VALIDATION_ERROR", "order without nodes"
        nodes = sorted(order.nodes, key=lambda node: node.sequence_id)
        if nodes[0].node_id != self._last_node_id:
            return (
                "START_NODE_OUT_OF_RANGE",
                f"order starts at {nodes[0].node_id}, robot is at {self._last_node_id}",
            )
        if any(not node.released for node in nodes):
            return "VALIDATION_ERROR", "orders with a horizon (unreleased nodes) are not supported"
        for here, there in itertools.pairwise(nodes):
            try:
                self._site.edge_between(here.node_id, there.node_id, User.ROBOT)
            except MapError:
                return "NO_ROUTE_TO_TARGET", f"no edge from {here.node_id} to {there.node_id}"
        for node in nodes:
            for action in node.actions:
                capability = _ACTION_CAPABILITY.get(action.action_type)
                if capability is None or capability not in self.spec.capabilities:
                    return (
                        "INVALID_ORDER_ACTION",
                        f"action {action.action_type!r} is not supported by this robot",
                    )
        return None

    def _on_instant_actions(self, _topic: str, payload: Payload) -> None:
        if self.failed is not None:
            return
        try:
            message = InstantActions.from_wire(payload)
        except ValidationError:
            self._add_error("VALIDATION_ERROR", ErrorLevel.WARNING, "instantActions not understood")
            self._publish_state()
            return
        for action in message.actions:
            state = ActionState(
                action_id=action.action_id, action_type=action.action_type, action_status=ActionStatus.RUNNING
            )
            self._instant_action_states.append(state)
            if action.action_type != "cancelOrder":
                state.action_status = ActionStatus.FAILED
                self._add_error(
                    "INVALID_INSTANT_ACTION",
                    ErrorLevel.WARNING,
                    "unsupported instant action",
                    actionId=action.action_id,
                )
            elif not self._order_open:
                state.action_status = ActionStatus.FAILED
                self._add_error(
                    "NO_ORDER_TO_CANCEL", ErrorLevel.WARNING, "no active order", actionId=action.action_id
                )
            else:
                self._cancel_action_id = action.action_id
        self._publish_state()
        self._interrupt_now()

    # ------------------------------------------------------------------ driving
    def _drive(self) -> Generator[Command, Any, None]:
        while self.failed is None:
            if not self._order_open:
                yield self._wait()
                continue
            yield from self._execute_order()

    def _execute_order(self) -> Generator[Command, Any, None]:
        while True:
            for action in self._nodes[self._index].actions:
                if self._cancel_action_id is not None:
                    break
                if self._action_state(action.action_id).action_status != ActionStatus.WAITING:
                    continue
                yield from self._run_action(action)
                if self.failed is not None:
                    return
            if self._cancel_action_id is not None:
                self._finish_cancel()
                return
            if self._index == len(self._nodes) - 1:
                self._order_open = False
                self._publish_state()
                return
            target = self._nodes[self._index + 1].node_id
            announced = False
            while not self._world.is_free(target):
                if not announced:
                    self._information = [
                        Info(
                            info_type="WAITING_FOR_NODE",
                            info_descriptor=f"wartet, weil {target} belegt ist",
                            info_references=[Reference(reference_key="nodeId", reference_value=target)],
                        )
                    ]
                    self._publish_state()
                    announced = True
                yield self._wait(self._world.freed(target))
                if self.failed is not None:
                    return
                if self._cancel_action_id is not None:
                    self._information = []
                    self._finish_cancel()
                    return
            self._information = []
            edge = self._site.edge_between(self._last_node_id, target, User.ROBOT)
            self._world.depart(self.id, target, edge.length / self.spec.speed_mps)
            self._driving = True
            self._publish_state()
            yield WakeAt(self._sim.now + edge.length / self.spec.speed_mps)
            if self.failed is not None:
                return
            self._world.arrive(self.id)
            self._driving = False
            self._soc = max(0.0, self._soc - edge.length * SOC_PER_METRE)
            self._index += 1
            self._last_node_id = target
            self._last_node_sequence_id = self._nodes[self._index].sequence_id
            self._publish_state()

    def _action_state(self, action_id: str) -> ActionState:
        return next(state for state in self._action_states if state.action_id == action_id)

    def _run_action(self, action: Action) -> Generator[Command, Any, None]:
        state = self._action_state(action.action_id)
        state.action_status = ActionStatus.RUNNING
        self._publish_state()
        duration = {"pick": self.spec.pick_s, "drop": self.spec.drop_s, "inspect": self.spec.inspect_s}[
            action.action_type
        ]
        yield WakeAt(self._sim.now + duration)
        if self.failed is not None:
            return
        ok, result = self._action_effect(action)
        state.action_status = ActionStatus.FINISHED if ok else ActionStatus.FAILED
        state.action_result = result
        if not ok:
            self._add_error(
                "ACTION_FAILED",
                ErrorLevel.WARNING,
                f"{action.action_type}: {result}",
                actionId=action.action_id,
            )
        self._publish_state()

    def _action_effect(self, action: Action) -> tuple[bool, str]:
        if action.action_type == "inspect":
            zone = action.parameter("zone")
            if isinstance(zone, str) and zone in self._site.zones:
                return True, "items=" + ",".join(self._world.items_in_zone(zone))
            return True, "items=" + ",".join(self._world.items_at(self._last_node_id))
        load_id = action.parameter("loadId")
        if not isinstance(load_id, str):
            return False, "parameter loadId missing"
        if action.action_type == "pick":
            return (
                (True, f"picked {load_id}")
                if self._world.pick(load_id, self.id)
                else (False, "load not found")
            )
        return (
            (True, f"dropped {load_id}")
            if self._world.drop(load_id, self.id)
            else (False, "load not on robot")
        )

    def _finish_cancel(self) -> None:
        """Stop the order at the current node: open actions fail, the rest of the route is dropped."""
        for state in self._action_states:
            if state.action_status in (ActionStatus.WAITING, ActionStatus.RUNNING):
                state.action_status = ActionStatus.FAILED
                state.action_result = "order cancelled"
        for state in self._instant_action_states:
            if state.action_id == self._cancel_action_id:
                state.action_status = ActionStatus.FINISHED
        self._cancel_action_id = None
        self._order_open = False
        self._nodes = self._nodes[: self._index + 1]
        self._publish_state()

    # ------------------------------------------------------------------ reporting
    def _heartbeat(self) -> Generator[Command, Any, None]:
        """Position every ``visualization_interval_s``, full state every ``state_interval_s``."""
        tick = 0
        every = max(1, round(self._state_interval_s / self._visualization_interval_s))
        while True:
            yield WakeAt(self._sim.now + self._visualization_interval_s, Priority.TICK)
            if self.failed is FailureKind.SILENT:
                return
            tick += 1
            if tick % every == 0:
                self._publish_state()
            else:
                self._publish_visualization()

    def _position(self) -> MobileRobotPosition:
        x, y = self._world.xy(self.id)
        return MobileRobotPosition(x=round(x, 3), y=round(y, 3), map_id=self._site.map_id)

    def _velocity(self) -> Velocity:
        vx, vy = self._world.velocity(self.id)
        return Velocity(vx=round(vx, 3), vy=round(vy, 3))

    def build_state(self) -> State:
        remaining = self._nodes[self._index + 1 :] if self._order_open else []
        order = self._order
        edge_states: list[EdgeState] = []
        if order is not None and self._order_open:
            edge_states = [
                EdgeState(edge_id=edge.edge_id, sequence_id=edge.sequence_id)
                for edge in sorted(order.edges, key=lambda e: e.sequence_id)
                if edge.sequence_id > self._last_node_sequence_id
            ]
        header_id = self._next_header_id(Topic.STATE)
        self._last_state_header_id = header_id
        return State(
            header_id=header_id,
            timestamp=timebase.timestamp(self._sim.now),
            manufacturer=self.spec.manufacturer,
            serial_number=self.spec.serial_number,
            order_id=order.order_id if order is not None else "",
            order_update_id=order.order_update_id if order is not None else 0,
            last_node_id=self._last_node_id,
            last_node_sequence_id=self._last_node_sequence_id,
            node_states=[NodeState(node_id=n.node_id, sequence_id=n.sequence_id) for n in remaining],
            edge_states=edge_states,
            mobile_robot_position=self._position(),
            velocity=self._velocity(),
            loads=[Load(load_id=item, load_type="Kiste") for item in self._world.carried(self.id)],
            driving=self._driving,
            action_states=[state.model_copy() for state in self._action_states],
            instant_action_states=[state.model_copy() for state in self._instant_action_states],
            power_supply=PowerSupply(state_of_charge=round(self._soc, 2)),
            errors=[error.model_copy() for error in self._errors],
            information=[info.model_copy() for info in self._information],
        )

    def _publish_state(self) -> None:
        if self.failed is FailureKind.SILENT:
            return
        self._bus.publish(self._topic(Topic.STATE), self.build_state().to_wire(), sender=self.spec.client_id)

    def _publish_visualization(self) -> None:
        message = Visualization(
            header_id=self._next_header_id(Topic.VISUALIZATION),
            timestamp=timebase.timestamp(self._sim.now),
            manufacturer=self.spec.manufacturer,
            serial_number=self.spec.serial_number,
            reference_state_header_id=self._last_state_header_id,
            mobile_robot_position=self._position(),
            velocity=self._velocity(),
        )
        self._bus.publish(self._topic(Topic.VISUALIZATION), message.to_wire(), sender=self.spec.client_id)
