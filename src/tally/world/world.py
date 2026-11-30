"""Physical truth of the simulation: who stands where, who is moving, where every item is.

This is what a real site *is*; nobody may read it except the simulated robots and people themselves (their
"sensors") and the tests. Fleet control must work from messages alone.

Rules of the physics:

* An exclusive node (ring, bay, parking) holds at most one robot or person. Whoever moves claims the target
  node on departure and frees the old node on arrival, so the two are never closer than one node apart.
* A robot that fails keeps its claims forever: it stays where it is, mid-way if it was driving.
* A person can leave the footpath and walk in a straight line to a free point (to a broken-down robot, say)
  and back. Off the path a person holds no node; nothing checks whether a driving robot comes close (real
  robots brake for people; that is not modelled).
* An item can be taken from a broken-down robot by someone standing within reach of it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from simclock import Signal, Simulation
from tally.trace import Trace
from tally.world.sitemap import SiteMap


class WorldError(RuntimeError):
    """A simulated robot or person tried something physically impossible (a bug in the simulation)."""


class EntityKind(StrEnum):
    ROBOT = "robot"
    HUMAN = "human"


@dataclass
class Motion:
    start: str
    end: str
    t_depart: float
    t_arrive: float


@dataclass
class FreeMove:
    """A straight walk off the map's edges, from one point to another."""

    x0: float
    y0: float
    x1: float
    y1: float
    t_depart: float
    t_arrive: float


@dataclass
class Entity:
    id: str
    kind: EntityKind
    node: str  # last node reached
    motion: Motion | None = None
    frozen_at: tuple[float, float] | None = None  # position of a failed robot
    distance_m: float = 0.0
    free: FreeMove | None = None  # a person walking off the footpath
    point: tuple[float, float] | None = None  # a person standing off the footpath

    @property
    def off_path(self) -> bool:
        return self.free is not None or self.point is not None


def carried_by(entity_id: str) -> str:
    """Location marker of an item carried by ``entity_id``."""
    return f"@{entity_id}"


class World:
    def __init__(self, sim: Simulation, site: SiteMap, trace: Trace) -> None:
        self._sim = sim
        self.site = site
        self.trace = trace
        self.entities: dict[str, Entity] = {}
        self._occupant: dict[str, str] = {}
        self._freed: dict[str, Signal] = {}
        self.items: dict[str, str] = {}

    # ------------------------------------------------------------------ occupancy
    def occupant(self, node_id: str) -> str | None:
        return self._occupant.get(node_id)

    def is_free(self, node_id: str) -> bool:
        return not self.site.node(node_id).exclusive or node_id not in self._occupant

    def freed(self, node_id: str) -> Signal:
        """Signal that triggers the next time ``node_id`` becomes free."""
        signal = self._freed.get(node_id)
        if signal is None:
            signal = Signal(self._sim)
            self._freed[node_id] = signal
        return signal

    def _claim(self, node_id: str, entity_id: str) -> None:
        if not self.site.node(node_id).exclusive:
            return
        holder = self._occupant.get(node_id)
        if holder is not None and holder != entity_id:
            raise WorldError(f"{entity_id} cannot enter {node_id}: occupied by {holder}")
        self._occupant[node_id] = entity_id

    def _release(self, node_id: str, entity_id: str) -> None:
        if self._occupant.get(node_id) != entity_id:
            return
        del self._occupant[node_id]
        signal = self._freed.pop(node_id, None)
        if signal is not None:
            signal.trigger(node_id)

    # ------------------------------------------------------------------ entities
    def add_entity(self, entity_id: str, kind: EntityKind, node_id: str) -> Entity:
        if entity_id in self.entities:
            raise WorldError(f"entity {entity_id!r} exists already")
        self._claim(node_id, entity_id)
        entity = Entity(entity_id, kind, node_id)
        self.entities[entity_id] = entity
        self.trace.record("placed", entity=entity_id, entity_kind=kind.value, node=node_id)
        return entity

    def depart(self, entity_id: str, to_node: str, duration_s: float) -> None:
        """``entity_id`` starts moving from its node to the neighbouring ``to_node``."""
        entity = self.entities[entity_id]
        if entity.motion is not None:
            raise WorldError(f"{entity_id} is already moving")
        if entity.frozen_at is not None:
            raise WorldError(f"{entity_id} has failed and cannot move")
        if entity.off_path:
            raise WorldError(f"{entity_id} is off the footpath and must walk back first")
        if duration_s <= 0:
            raise WorldError(f"{entity_id}: a move needs a positive duration, got {duration_s}")
        self._claim(to_node, entity_id)
        now = self._sim.now
        entity.motion = Motion(entity.node, to_node, now, now + duration_s)
        self.trace.record(
            "depart", entity=entity_id, start=entity.node, end=to_node, t_arrive=now + duration_s
        )

    def arrive(self, entity_id: str) -> str:
        """``entity_id`` reaches the node it was moving to; returns that node."""
        entity = self.entities[entity_id]
        motion = entity.motion
        if motion is None:
            raise WorldError(f"{entity_id} is not moving")
        start, end = self.site.node(motion.start), self.site.node(motion.end)
        entity.distance_m += ((end.x - start.x) ** 2 + (end.y - start.y) ** 2) ** 0.5
        entity.motion = None
        entity.node = motion.end
        self.trace.record("arrive", entity=entity_id, node=motion.end, start=motion.start)
        self._release(motion.start, entity_id)
        return motion.end

    def leave_path(self, entity_id: str, x: float, y: float, duration_s: float) -> None:
        """A person starts walking in a straight line from where they stand to the point ``(x, y)``.

        Only from the footpath (or from a point reached this way): whoever stands in a bay has to step out
        first, so the bay's occupancy stays a matter of :meth:`depart` and :meth:`arrive` alone.
        """
        entity = self.entities[entity_id]
        if entity.kind is not EntityKind.HUMAN:
            raise WorldError(f"{entity_id}: only people walk off the paths")
        if entity.motion is not None or entity.free is not None:
            raise WorldError(f"{entity_id} is already moving")
        if self.site.node(entity.node).exclusive:
            raise WorldError(f"{entity_id} stands in {entity.node} and must step onto the footpath first")
        if duration_s <= 0:
            raise WorldError(f"{entity_id}: a move needs a positive duration, got {duration_s}")
        x0, y0 = self.xy(entity_id)
        now = self._sim.now
        entity.free = FreeMove(x0, y0, x, y, now, now + duration_s)
        entity.point = None
        self.trace.record(
            "free_depart",
            entity=entity_id,
            node=entity.node,
            x0=x0,
            y0=y0,
            x=x,
            y=y,
            t_arrive=now + duration_s,
        )

    def reach_point(self, entity_id: str) -> tuple[float, float]:
        """The person arrives at the point they were walking to; back on the path if it is their node."""
        entity = self.entities[entity_id]
        move = entity.free
        if move is None:
            raise WorldError(f"{entity_id} is not walking off the path")
        entity.distance_m += math.hypot(move.x1 - move.x0, move.y1 - move.y0)
        entity.free = None
        back = (move.x1, move.y1) == self.site.position(entity.node)
        entity.point = None if back else (move.x1, move.y1)
        self.trace.record(
            "free_arrive", entity=entity_id, node=entity.node, x=move.x1, y=move.y1, on_path=back
        )
        return move.x1, move.y1

    def freeze(self, entity_id: str) -> None:
        """A robot fails: it stays exactly where it is and keeps blocking its node(s)."""
        entity = self.entities[entity_id]
        if entity.frozen_at is not None:
            return
        entity.frozen_at = self.xy(entity_id)
        holds = sorted(node for node, holder in self._occupant.items() if holder == entity_id)
        self.trace.record(
            "robot_failed",
            entity=entity_id,
            node=entity.node,
            x=entity.frozen_at[0],
            y=entity.frozen_at[1],
            blocks=holds,
            moving=entity.motion is not None,
        )

    def xy(self, entity_id: str) -> tuple[float, float]:
        """Current position; interpolated along the edge while moving."""
        entity = self.entities[entity_id]
        if entity.frozen_at is not None:
            return entity.frozen_at
        if entity.free is not None:
            move = entity.free
            span = move.t_arrive - move.t_depart
            share = min(1.0, max(0.0, (self._sim.now - move.t_depart) / span))
            return move.x0 + (move.x1 - move.x0) * share, move.y0 + (move.y1 - move.y0) * share
        if entity.point is not None:
            return entity.point
        if entity.motion is None:
            return self.site.position(entity.node)
        motion = entity.motion
        x0, y0 = self.site.position(motion.start)
        x1, y1 = self.site.position(motion.end)
        span = motion.t_arrive - motion.t_depart
        share = min(1.0, max(0.0, (self._sim.now - motion.t_depart) / span))
        return x0 + (x1 - x0) * share, y0 + (y1 - y0) * share

    def velocity(self, entity_id: str) -> tuple[float, float]:
        entity = self.entities[entity_id]
        if entity.motion is None or entity.frozen_at is not None:
            return 0.0, 0.0
        motion = entity.motion
        x0, y0 = self.site.position(motion.start)
        x1, y1 = self.site.position(motion.end)
        span = motion.t_arrive - motion.t_depart
        return (x1 - x0) / span, (y1 - y0) / span

    # ------------------------------------------------------------------ items
    def add_item(self, item_id: str, node_id: str) -> None:
        if item_id in self.items:
            raise WorldError(f"item {item_id!r} exists already")
        self.site.node(node_id)
        self.items[item_id] = node_id
        self.trace.record("item_placed", item=item_id, node=node_id)

    def items_at(self, node_id: str) -> list[str]:
        return sorted(item for item, location in self.items.items() if location == node_id)

    def items_in_zone(self, zone: str) -> list[str]:
        nodes = set(self.site.zone_nodes(zone))
        return sorted(item for item, location in self.items.items() if location in nodes)

    def carried(self, entity_id: str) -> list[str]:
        return sorted(item for item, location in self.items.items() if location == carried_by(entity_id))

    def pick(self, item_id: str, entity_id: str) -> bool:
        """Move ``item_id`` onto ``entity_id`` if it lies at the entity's node; ``False`` if it does not."""
        entity = self.entities[entity_id]
        if self.items.get(item_id) != entity.node or entity.motion is not None or entity.off_path:
            return False
        self.items[item_id] = carried_by(entity_id)
        self.trace.record("pick", item=item_id, entity=entity_id, node=entity.node)
        return True

    def drop(self, item_id: str, entity_id: str) -> bool:
        """Put ``item_id`` down at the entity's node; ``False`` if the entity does not carry it."""
        entity = self.entities[entity_id]
        if self.items.get(item_id) != carried_by(entity_id) or entity.motion is not None or entity.off_path:
            return False
        self.items[item_id] = entity.node
        self.trace.record("drop", item=item_id, entity=entity_id, node=entity.node)
        return True

    def take_at(self, item_id: str, node_id: str, entity_id: str, reach_m: float) -> bool:
        """``entity_id`` takes ``item_id`` that lies at ``node_id``, standing beside the node rather than on
        it (the node may be occupied, for example by a broken-down robot).

        ``False`` (and nothing changes) unless the item lies there and the taker stands still within
        ``reach_m`` of the node.
        """
        entity = self.entities[entity_id]
        if self.items.get(item_id) != node_id or entity.motion is not None or entity.free is not None:
            return False
        x, y = self.xy(entity_id)
        nx, ny = self.site.position(node_id)
        distance = math.hypot(x - nx, y - ny)
        if distance > reach_m:
            return False
        self.items[item_id] = carried_by(entity_id)
        self.trace.record(
            "taken", item=item_id, entity=entity_id, node=node_id, x=x, y=y, distance_m=round(distance, 3)
        )
        return True

    def take_from(self, item_id: str, robot_id: str, entity_id: str, reach_m: float) -> bool:
        """``entity_id`` takes ``item_id`` off the broken-down robot ``robot_id``.

        ``False`` (and nothing changes) unless the robot has failed, carries the item, and the taker stands
        still within ``reach_m`` of where the robot really lies.
        """
        entity = self.entities[entity_id]
        robot = self.entities.get(robot_id)
        if robot is None or robot.frozen_at is None or self.items.get(item_id) != carried_by(robot_id):
            return False
        if entity.motion is not None or entity.free is not None:
            return False
        x, y = self.xy(entity_id)
        distance = math.hypot(x - robot.frozen_at[0], y - robot.frozen_at[1])
        if distance > reach_m:
            return False
        self.items[item_id] = carried_by(entity_id)
        self.trace.record(
            "handover",
            item=item_id,
            entity=entity_id,
            source=robot_id,
            x=x,
            y=y,
            distance_m=round(distance, 3),
        )
        return True
