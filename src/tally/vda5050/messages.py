"""Messages modelled on VDA 5050 version 3.0.0 (order, state, connection, instantActions, visualization).

Field names follow the official JSON schemas (camelCase on the wire, snake_case in Python). Only the parts
Tally uses are modelled; every field the schemas require is present. Optional parts of the standard that Tally
does not use (zones, corridors, trajectories, planned paths, maps) are left out.

``to_wire()`` gives the JSON-ready dict that travels over the bus, ``from_wire()`` reads one back.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

PROTOCOL_VERSION = "3.0.0"


class WireModel(BaseModel):
    """Base of all messages: camelCase aliases, unknown fields ignored (forward compatibility)."""

    model_config = ConfigDict(
        alias_generator=to_camel, populate_by_name=True, extra="ignore", use_enum_values=True
    )

    def to_wire(self) -> dict[str, Any]:
        return self.model_dump(by_alias=True, exclude_none=True, mode="json")

    @classmethod
    def from_wire(cls, payload: dict[str, Any]) -> Self:
        return cls.model_validate(payload)


class Header(WireModel):
    """Fields every VDA 5050 message starts with."""

    header_id: int = Field(ge=0)
    timestamp: str
    version: str = PROTOCOL_VERSION
    manufacturer: str
    serial_number: str


# --------------------------------------------------------------------------------------------- actions
class BlockingType(StrEnum):
    NONE = "NONE"
    SOFT = "SOFT"
    SINGLE = "SINGLE"
    HARD = "HARD"


class ActionParameter(WireModel):
    key: str
    value: str | int | float | bool | list[Any] | dict[str, Any]


class Action(WireModel):
    action_type: str
    action_id: str
    action_descriptor: str | None = None
    blocking_type: BlockingType = BlockingType.HARD
    action_parameters: list[ActionParameter] = Field(default_factory=list)

    def parameter(self, key: str) -> Any:
        """Value of the action parameter ``key`` (``None`` if absent)."""
        for parameter in self.action_parameters:
            if parameter.key == key:
                return parameter.value
        return None


class ActionStatus(StrEnum):
    WAITING = "WAITING"
    INITIALIZING = "INITIALIZING"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    RETRIABLE = "RETRIABLE"
    FINISHED = "FINISHED"
    FAILED = "FAILED"


class ActionState(WireModel):
    action_id: str
    action_type: str | None = None
    action_descriptor: str | None = None
    action_status: ActionStatus
    action_result: str | None = None


# --------------------------------------------------------------------------------------------- order
class NodePosition(WireModel):
    x: float
    y: float
    map_id: str


class OrderNode(WireModel):
    node_id: str
    sequence_id: int = Field(ge=0)
    node_descriptor: str | None = None
    released: bool = True
    node_position: NodePosition | None = None
    actions: list[Action] = Field(default_factory=list)


class OrderEdge(WireModel):
    edge_id: str
    sequence_id: int = Field(ge=0)
    released: bool = True
    length: float | None = None
    # Not part of VDA 5050 3.0.0 any more (they were mandatory up to 2.1). Some robots still ask for them;
    # the schema of 3.0.0 allows additional fields. Tally sends them only where a robot's profile says so.
    start_node_id: str | None = None
    end_node_id: str | None = None
    actions: list[Action] = Field(default_factory=list)


class Order(Header):
    """Fleet control -> robot: drive along ``nodes``/``edges`` and run the actions attached to the nodes."""

    order_id: str
    order_update_id: int = Field(ge=0)
    order_description: str | None = None
    nodes: list[OrderNode]
    edges: list[OrderEdge]


class InstantActions(Header):
    """Fleet control -> robot: actions to run immediately, outside the order (here: ``cancelOrder``)."""

    actions: list[Action]


# --------------------------------------------------------------------------------------------- connection
class ConnectionState(StrEnum):
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"
    HIBERNATING = "HIBERNATING"
    CONNECTION_BROKEN = "CONNECTION_BROKEN"


class Connection(Header):
    """Robot (or, as last will, the broker on its behalf) -> everyone: is the robot connected?"""

    connection_state: ConnectionState


# --------------------------------------------------------------------------------------------- state
class NodeState(WireModel):
    node_id: str
    sequence_id: int
    released: bool = True


class EdgeState(WireModel):
    edge_id: str
    sequence_id: int
    released: bool = True


class MobileRobotPosition(WireModel):
    x: float
    y: float
    theta: float = 0.0
    map_id: str
    localized: bool = True


class Velocity(WireModel):
    vx: float = 0.0
    vy: float = 0.0
    omega: float = 0.0


class Load(WireModel):
    load_id: str | None = None
    load_type: str | None = None


class PowerSupply(WireModel):
    state_of_charge: float = Field(ge=0.0, le=100.0)
    charging: bool = False


class ErrorLevel(StrEnum):
    WARNING = "WARNING"
    URGENT = "URGENT"
    CRITICAL = "CRITICAL"
    FATAL = "FATAL"


class Reference(WireModel):
    reference_key: str
    reference_value: str


class Error(WireModel):
    error_type: str
    error_references: list[Reference] = Field(default_factory=list)
    error_description: str | None = None
    error_level: ErrorLevel


class InfoLevel(StrEnum):
    INFO = "INFO"
    DEBUG = "DEBUG"


class Info(WireModel):
    info_type: str
    info_references: list[Reference] = Field(default_factory=list)
    info_descriptor: str | None = None
    info_level: InfoLevel = InfoLevel.INFO


class EmergencyStop(StrEnum):
    MANUAL = "MANUAL"
    REMOTE = "REMOTE"
    NONE = "NONE"


class SafetyState(WireModel):
    active_emergency_stop: EmergencyStop = EmergencyStop.NONE
    field_violation: bool = False


class OperatingMode(StrEnum):
    STARTUP = "STARTUP"
    AUTOMATIC = "AUTOMATIC"
    SEMIAUTOMATIC = "SEMIAUTOMATIC"
    INTERVENED = "INTERVENED"
    MANUAL = "MANUAL"
    SERVICE = "SERVICE"
    TEACH_IN = "TEACH_IN"


class State(Header):
    """Robot -> fleet control: the full status of the robot and of the order it holds."""

    order_id: str
    order_update_id: int
    last_node_id: str
    last_node_sequence_id: int
    node_states: list[NodeState]
    edge_states: list[EdgeState]
    mobile_robot_position: MobileRobotPosition | None = None
    velocity: Velocity | None = None
    loads: list[Load] = Field(default_factory=list)
    driving: bool
    action_states: list[ActionState]
    instant_action_states: list[ActionState]
    power_supply: PowerSupply
    operating_mode: OperatingMode = OperatingMode.AUTOMATIC
    errors: list[Error]
    information: list[Info] = Field(default_factory=list)
    safety_state: SafetyState = Field(default_factory=SafetyState)

    @property
    def order_finished(self) -> bool:
        """The robot holds an order and has nothing left to drive or do for it."""
        return (
            bool(self.order_id)
            and not self.driving
            and not self.node_states
            and not self.edge_states
            and all(
                a.action_status in (ActionStatus.FINISHED, ActionStatus.FAILED) for a in self.action_states
            )
        )

    def fatal_error(self) -> Error | None:
        return next((e for e in self.errors if e.error_level == ErrorLevel.FATAL), None)


class Visualization(Header):
    """Robot -> anyone watching: position at a higher rate than ``state`` (for the live map)."""

    reference_state_header_id: int
    mobile_robot_position: MobileRobotPosition | None = None
    velocity: Velocity | None = None
