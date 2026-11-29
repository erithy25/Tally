"""Ready-made sites. ``basis_alpha`` is the default: a small base with two halls, a store and an airlock.

Layout (not to scale; y grows downwards as on a screen)::

        Halle 2            Halle 1
      H2-A H2-B H2-C     H1-A H1-B
     +--------------------------------+
     |   outer lane (one-way, ->)     |  S-A   Schleuse
  P4 |   inner lane (one-way, ->)     |
  P3 |                                |  P5
     +--------------------------------+
      P2  P1   W-A   L-C  L-B  L-A
             Werkstatt     Lager

Both lanes run clockwise; a robot can change lanes at every node, so robots never meet head-on on a lane.
Every bay hangs between two neighbouring outer-lane nodes and is joined to each of them by a short spur. With
``second_access`` (the default since phase 2b) both spurs can be driven in both directions: a bay can be
entered and left through either one, so a robot lying on one of the two lane nodes does not cut the bay off.
Without it (the layout of phases 1 and 2) a bay is entered from the node before it and left to the node after
it only. People walk on a footpath outside the lanes and reach the bays of the halls, the store, the workshop
and the airlock from there.
"""

from __future__ import annotations

import math

from tally.world.sitemap import Edge, Node, NodeKind, SiteMap, User, straight_length

RING_SIZE = 16
_OUTER = (
    (10.0, 6.0), (20.0, 6.0), (30.0, 6.0), (40.0, 6.0), (50.0, 6.0), (60.0, 6.0),
    (66.0, 13.0), (66.0, 23.0),
    (60.0, 30.0), (50.0, 30.0), (40.0, 30.0), (30.0, 30.0), (20.0, 30.0), (10.0, 30.0),
    (4.0, 23.0), (4.0, 13.0),
)  # fmt: skip
_CENTER = (35.0, 18.0)
_INSET = 0.86  # inner lane = outer lane scaled towards the centre
_BAY_OFFSET_M = 5.0
_WALK_OFFSET_M = 9.5

# gap g lies between outer-lane nodes g and g+1: (bay id, zone, kind, people may enter)
_BAYS: dict[int, tuple[str, str, NodeKind, bool]] = {
    0: ("H2-A", "Halle 2", NodeKind.BAY, True),
    1: ("H2-B", "Halle 2", NodeKind.BAY, True),
    2: ("H2-C", "Halle 2", NodeKind.BAY, True),
    3: ("H1-A", "Halle 1", NodeKind.BAY, True),
    4: ("H1-B", "Halle 1", NodeKind.BAY, True),
    6: ("S-A", "Schleuse", NodeKind.BAY, True),
    7: ("P5", "Parkplatz", NodeKind.PARK, False),
    8: ("L-A", "Lager", NodeKind.BAY, True),
    9: ("L-B", "Lager", NodeKind.BAY, True),
    10: ("L-C", "Lager", NodeKind.BAY, True),
    11: ("W-A", "Werkstatt", NodeKind.BAY, True),
    12: ("P1", "Parkplatz", NodeKind.PARK, False),
    13: ("P2", "Parkplatz", NodeKind.PARK, False),
    14: ("P3", "Parkplatz", NodeKind.PARK, False),
    15: ("P4", "Parkplatz", NodeKind.PARK, False),
}


ZONE_INFO: dict[str, str] = {
    "Halle 1": "Halle",
    "Halle 2": "Halle",
    "Lager": "Lager; üblicher Zielort, wenn kein Zielort genannt ist",
    "Werkstatt": "Werkstatt",
    "Schleuse": "Ausgang nach draußen; was hier abgestellt wird, verlässt die Basis",
    "Parkplatz": "Parkplätze der Roboter; kein Ort für Kisten",
}


def walk_node_of(bay_id: str) -> str:
    """Footpath node in front of ``bay_id``."""
    return f"F-{bay_id}"


def _outward(gap: int, offset_m: float) -> tuple[float, float]:
    """Point ``offset_m`` outside the outer lane, at the middle of gap ``gap``."""
    x0, y0 = _OUTER[gap]
    x1, y1 = _OUTER[(gap + 1) % RING_SIZE]
    mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    dx, dy = mx - _CENTER[0], my - _CENTER[1]
    norm = math.hypot(dx, dy)
    return round(mx + dx / norm * offset_m, 3), round(my + dy / norm * offset_m, 3)


def basis_alpha(second_access: bool = True) -> SiteMap:
    nodes: list[Node] = []
    for index, (x, y) in enumerate(_OUTER):
        nodes.append(Node(f"O{index}", x, y, NodeKind.RING))
        inner_x = round(_CENTER[0] + (x - _CENTER[0]) * _INSET, 3)
        inner_y = round(_CENTER[1] + (y - _CENTER[1]) * _INSET, 3)
        nodes.append(Node(f"I{index}", inner_x, inner_y, NodeKind.RING))
    walk_order: list[str] = []
    for gap, (bay_id, zone, kind, people) in sorted(_BAYS.items()):
        x, y = _outward(gap, _BAY_OFFSET_M)
        nodes.append(Node(bay_id, x, y, kind, zone))
        if people:
            wx, wy = _outward(gap, _WALK_OFFSET_M)
            nodes.append(Node(walk_node_of(bay_id), wx, wy, NodeKind.WALK))
            walk_order.append(bay_id)
    by_id = {node.id: node for node in nodes}

    def edge(start: str, end: str, user: User) -> Edge:
        length = round(straight_length(by_id[start], by_id[end]), 3)
        return Edge(f"{start}>{end}", start, end, length, user)

    edges: list[Edge] = []
    for index in range(RING_SIZE):
        following = (index + 1) % RING_SIZE
        edges.append(edge(f"O{index}", f"O{following}", User.ROBOT))
        edges.append(edge(f"I{index}", f"I{following}", User.ROBOT))
        edges.append(edge(f"O{index}", f"I{following}", User.ROBOT))
        edges.append(edge(f"I{index}", f"O{following}", User.ROBOT))
    for gap, (bay_id, _zone, _kind, people) in sorted(_BAYS.items()):
        before, after = f"O{gap}", f"O{(gap + 1) % RING_SIZE}"
        edges.append(edge(before, bay_id, User.ROBOT))
        edges.append(edge(bay_id, after, User.ROBOT))
        if second_access:
            edges.append(edge(after, bay_id, User.ROBOT))
            edges.append(edge(bay_id, before, User.ROBOT))
        if people:
            walk = walk_node_of(bay_id)
            edges.append(
                Edge(f"{walk}>{bay_id}", walk, bay_id, edge(walk, bay_id, User.HUMAN).length, User.HUMAN)
            )
            edges.append(
                Edge(f"{bay_id}>{walk}", bay_id, walk, edge(bay_id, walk, User.HUMAN).length, User.HUMAN)
            )
    for position, bay_id in enumerate(walk_order):
        here = walk_node_of(bay_id)
        there = walk_node_of(walk_order[(position + 1) % len(walk_order)])
        edges.append(edge(here, there, User.HUMAN))
        edges.append(edge(there, here, User.HUMAN))
    map_id = "basis-alpha" if second_access else "basis-alpha-single-access"
    return SiteMap(map_id, "Basis Alpha", nodes, edges, ZONE_INFO)
