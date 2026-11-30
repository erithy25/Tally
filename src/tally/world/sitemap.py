"""The map of a site: a graph of places (nodes) and directed connections (edges).

Robots drive on *ring* nodes (two one-way lanes around the site) and stop in *bays* (stalls in a hall, storage
slots, parking spots). People walk on *walk* nodes and share only the bays of the halls with the robots.

Routing is a plain shortest-path search with a fixed tie-break, so the same question always gets the same
answer.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class MapError(ValueError):
    """The map description is inconsistent."""


class NodeKind(StrEnum):
    RING = "ring"  # driving lane, robots only
    BAY = "bay"  # work or storage place: one robot or one person at a time
    PARK = "park"  # parking / charging spot, robots only
    WALK = "walk"  # footpath, people only, no capacity limit


class User(StrEnum):
    ROBOT = "robot"
    HUMAN = "human"


@dataclass(frozen=True)
class Node:
    id: str
    x: float
    y: float
    kind: NodeKind
    zone: str | None = None

    @property
    def exclusive(self) -> bool:
        """At most one robot or person can be here at a time."""
        return self.kind is not NodeKind.WALK


@dataclass(frozen=True)
class Edge:
    id: str
    start: str
    end: str
    length: float
    user: User


@dataclass(frozen=True)
class Route:
    """A path through the map: ``nodes[0]`` is the start, ``edges[i]`` leads from ``nodes[i]`` to the next."""

    nodes: tuple[str, ...]
    edges: tuple[str, ...]
    length: float


class SiteMap:
    """Nodes, directed edges and named zones (a zone is a group of bays, e.g. "Halle 2")."""

    def __init__(
        self,
        map_id: str,
        name: str,
        nodes: Collection[Node],
        edges: Collection[Edge],
        zone_info: Mapping[str, str] | None = None,
    ) -> None:
        self.map_id = map_id
        self.name = name
        self.zone_info: dict[str, str] = dict(zone_info or {})  # zone -> what it is, in a few words
        self.nodes: dict[str, Node] = {}
        for node in nodes:
            if node.id in self.nodes:
                raise MapError(f"node {node.id!r} is defined twice")
            self.nodes[node.id] = node
        self.edges: dict[str, Edge] = {}
        self._outgoing: dict[str, list[Edge]] = {node_id: [] for node_id in self.nodes}
        for edge in edges:
            if edge.id in self.edges:
                raise MapError(f"edge {edge.id!r} is defined twice")
            if edge.start not in self.nodes or edge.end not in self.nodes:
                raise MapError(f"edge {edge.id!r} connects unknown nodes {edge.start!r} -> {edge.end!r}")
            if not edge.length > 0 or not math.isfinite(edge.length):
                raise MapError(f"edge {edge.id!r} needs a positive finite length, got {edge.length}")
            self.edges[edge.id] = edge
            self._outgoing[edge.start].append(edge)
        for outgoing in self._outgoing.values():
            outgoing.sort(key=lambda e: e.id)
        self.zones: dict[str, tuple[str, ...]] = {}
        for node in sorted(self.nodes.values(), key=lambda n: n.id):
            if node.zone is not None:
                self.zones[node.zone] = (*self.zones.get(node.zone, ()), node.id)

    # ------------------------------------------------------------------ lookup
    def node(self, node_id: str) -> Node:
        try:
            return self.nodes[node_id]
        except KeyError as exc:
            raise MapError(f"unknown node {node_id!r}") from exc

    def edge_between(self, start: str, end: str, user: User) -> Edge:
        for edge in self._outgoing.get(start, ()):
            if edge.end == end and edge.user is user:
                return edge
        raise MapError(f"no {user.value} edge from {start!r} to {end!r}")

    def exits(self, node_id: str, user: User) -> tuple[str, ...]:
        """Nodes directly reachable from ``node_id`` for ``user``."""
        return tuple(edge.end for edge in self._outgoing.get(node_id, ()) if edge.user is user)

    def zone_nodes(self, zone: str) -> tuple[str, ...]:
        try:
            return self.zones[zone]
        except KeyError as exc:
            raise MapError(f"unknown zone {zone!r}; known: {', '.join(sorted(self.zones))}") from exc

    def position(self, node_id: str) -> tuple[float, float]:
        node = self.node(node_id)
        return node.x, node.y

    def nearest(self, x: float, y: float, *kinds: NodeKind) -> str:
        """The node of one of ``kinds`` that lies closest to the point ``(x, y)`` (ties: smaller id)."""
        candidates = [
            (math.hypot(node.x - x, node.y - y), node.id)
            for node in self.nodes.values()
            if node.kind in kinds
        ]
        if not candidates:
            raise MapError(f"the map has no node of kind {', '.join(kind.value for kind in kinds)}")
        return min(candidates)[1]

    # ------------------------------------------------------------------ routing
    def route(self, start: str, goal: str, user: User, blocked: Collection[str] = ()) -> Route | None:
        """Shortest path from ``start`` to ``goal`` for ``user`` that avoids ``blocked`` nodes; ``None`` if
        there is none. ``start`` itself may be blocked (one can always leave where one stands).

        Bays and parking spots are destinations, not through roads: a route passes through one only as its
        start or goal.
        """
        self.node(start)
        self.node(goal)
        if goal in blocked:
            return None
        if start == goal:
            return Route((start,), (), 0.0)
        best: dict[str, float] = {start: 0.0}
        previous: dict[str, Edge] = {}
        queue: list[tuple[float, int, str]] = [(0.0, 0, start)]
        done: set[str] = set()
        while queue:
            distance, hops, current = heapq.heappop(queue)
            if current in done:
                continue
            done.add(current)
            if current == goal:
                break
            if current != start and self.nodes[current].kind in (NodeKind.BAY, NodeKind.PARK):
                continue  # no through traffic
            for edge in self._outgoing[current]:
                if edge.user is not user or edge.end in blocked or edge.end in done:
                    continue
                candidate = distance + edge.length
                if candidate < best.get(edge.end, math.inf):
                    best[edge.end] = candidate
                    previous[edge.end] = edge
                    heapq.heappush(queue, (candidate, hops + 1, edge.end))
        if goal not in previous:
            return None
        edges: list[Edge] = []
        current = goal
        while current != start:
            edge = previous[current]
            edges.append(edge)
            current = edge.start
        edges.reverse()
        return Route(
            nodes=(start, *(edge.end for edge in edges)),
            edges=tuple(edge.id for edge in edges),
            length=sum(edge.length for edge in edges),
        )

    # ------------------------------------------------------------------ export
    def to_dict(self) -> dict[str, Any]:
        """Plain data for the UI and for tests."""
        return {
            "mapId": self.map_id,
            "name": self.name,
            "nodes": [
                {"id": n.id, "x": n.x, "y": n.y, "kind": n.kind.value, "zone": n.zone}
                for n in sorted(self.nodes.values(), key=lambda n: n.id)
            ],
            "edges": [
                {"id": e.id, "start": e.start, "end": e.end, "length": e.length, "user": e.user.value}
                for e in sorted(self.edges.values(), key=lambda e: e.id)
            ],
            "zones": {zone: list(nodes) for zone, nodes in sorted(self.zones.items())},
            "zoneInfo": dict(sorted(self.zone_info.items())),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SiteMap:
        try:
            nodes = [
                Node(str(n["id"]), float(n["x"]), float(n["y"]), NodeKind(n["kind"]), n.get("zone"))
                for n in data["nodes"]
            ]
            edges = [
                Edge(str(e["id"]), str(e["start"]), str(e["end"]), float(e["length"]), User(e["user"]))
                for e in data["edges"]
            ]
            return cls(str(data["mapId"]), str(data["name"]), nodes, edges, data.get("zoneInfo"))
        except (KeyError, TypeError, ValueError) as exc:
            if isinstance(exc, MapError):
                raise
            raise MapError(f"invalid map description: {exc}") from exc


def straight_length(a: Node, b: Node) -> float:
    return math.hypot(b.x - a.x, b.y - a.y)
