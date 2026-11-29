"""A text picture of the site for the terminal (until the real screen exists in phase 4)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from tally.world.sitemap import NodeKind, SiteMap

_COLUMNS = 86
_ROWS = 21
_X_RANGE = (-9.0, 79.0)
_Y_RANGE = (-6.0, 42.0)


def _cell(x: float, y: float) -> tuple[int, int]:
    column = round((x - _X_RANGE[0]) / (_X_RANGE[1] - _X_RANGE[0]) * (_COLUMNS - 1))
    row = round((y - _Y_RANGE[0]) / (_Y_RANGE[1] - _Y_RANGE[0]) * (_ROWS - 1))
    return min(_ROWS - 1, max(0, row)), min(_COLUMNS - 1, max(0, column))


def robot_marks(snapshot: Mapping[str, Any]) -> dict[str, str]:
    """Two-character mark per robot: first letter of its name and its number, e.g. ``A1``."""
    marks: dict[str, str] = {}
    for robot in snapshot["robots"]:
        name = str(robot["name"])
        digits = "".join(ch for ch in name if ch.isdigit())
        marks[robot["id"]] = (name[:1] + digits)[:2].upper()
    return marks


def render_map(site: SiteMap, snapshot: Mapping[str, Any]) -> str:
    """The map with everyone on it, as seen by the dispatcher (its beliefs, not the simulation's truth).

    ``·`` lane node, ``x`` closed node, ``[H2-A]`` bay, ``A1`` robot, ``!!`` broken-down robot, ``m1`` person.
    """
    grid = [[" "] * _COLUMNS for _ in range(_ROWS)]

    def put(row: int, column: int, text: str) -> None:
        for offset, char in enumerate(text):
            if 0 <= column + offset < _COLUMNS:
                grid[row][column + offset] = char

    blocked = snapshot.get("blocked", {})
    beside: dict[str, tuple[int, int]] = {}  # bay -> cell right after its label
    for node in sorted(site.nodes.values(), key=lambda n: n.id):
        row, column = _cell(node.x, node.y)
        if node.kind is NodeKind.RING:
            put(row, column, "x" if node.id in blocked else "·")
        elif node.kind in (NodeKind.BAY, NodeKind.PARK):
            label = f"[{node.id}]"
            start = column - len(label) // 2
            put(row, start, label)
            beside[node.id] = (row, start + len(label))

    def place(x: float, y: float, node_id: str | None, mark: str) -> None:
        """Draw ``mark`` at its position, or right after the label when it stands in a bay."""
        at_node = node_id in beside and site.position(node_id) == (x, y) if node_id is not None else False
        if at_node and node_id is not None:
            row, column = beside[node_id]
        else:
            row, column = _cell(x, y)
        put(row, column, mark)

    for human in snapshot["humans"]:
        if human["x"] is not None:
            place(human["x"], human["y"], human["node"], str(human["id"])[:2])
    marks = robot_marks(snapshot)
    for robot in snapshot["robots"]:
        if robot["x"] is not None:
            mark = "!!" if robot["status"] == "ausgefallen" else marks[robot["id"]]
            place(robot["x"], robot["y"], robot["node"], mark)
    lines = ["".join(line).rstrip() for line in grid]
    legend = [f"  {marks[r['id']]} {r['name']:<8} {r['activity']}" for r in snapshot["robots"]]
    legend += [f"  {h['id']} {h['name'] or '':<8} {h['activity']}" for h in snapshot["humans"]]
    return "\n".join([f"Karte {site.name}, {snapshot['zeit']} Uhr", *lines, *legend])
