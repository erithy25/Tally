"""Independent checks on a finished run, computed from the event log alone.

Nothing here imports the simulation or the dispatcher: the functions take the plain events of a
:class:`~tally.trace.Trace` and the plain map description. They recompute what happened from movements and
messages, so they can catch the simulation's own bookkeeping being wrong.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

Event = Mapping[str, Any]


def occupancy_violations(events: Iterable[Event], site: Mapping[str, Any]) -> list[str]:
    """Moments at which two robots/people held the same exclusive node.

    A moving entity holds both the node it left and the node it is heading to until it arrives.
    """
    exclusive = {node["id"] for node in site["nodes"] if node["kind"] != "walk"}
    holder: dict[str, str] = {}
    violations: list[str] = []

    def take(entity: str, node: str, t: float) -> None:
        if node not in exclusive:
            return
        other = holder.get(node)
        if other is not None and other != entity:
            violations.append(f"t={t:.3f}s: {entity} enters {node} while {other} is there")
        holder[node] = entity

    for event in events:
        kind = event["kind"]
        if kind == "placed":
            take(event["entity"], event["node"], event["t"])
        elif kind == "depart":
            take(event["entity"], event["end"], event["t"])
        elif kind == "arrive" and holder.get(event["start"]) == event["entity"]:
            del holder[event["start"]]
    return violations


def distances_m(events: Iterable[Event], site: Mapping[str, Any]) -> dict[str, float]:
    """Metres travelled per robot/person, from completed moves."""
    position = {node["id"]: (float(node["x"]), float(node["y"])) for node in site["nodes"]}
    totals: dict[str, float] = {}
    for event in events:
        if event["kind"] == "placed":
            totals.setdefault(event["entity"], 0.0)
        elif event["kind"] == "arrive":
            (x0, y0), (x1, y1) = position[event["start"]], position[event["node"]]
            totals[event["entity"]] = (
                totals.get(event["entity"], 0.0) + ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
            )
    return totals


def messages(
    events: Iterable[Event], topic_suffix: str | None = None, sender: str | None = None
) -> list[Event]:
    """Message events, optionally only those whose topic ends with ``/topic_suffix`` or sent by ``sender``."""
    return [
        event
        for event in events
        if event["kind"] == "message"
        and (topic_suffix is None or event["topic"].endswith("/" + topic_suffix))
        and (sender is None or event["sender"] == sender)
    ]


def failure_visibility(events: Iterable[Event]) -> list[dict[str, Any]]:
    """For every robot breakdown: when it happened and when it first became visible on the bus.

    Visible means a ``connection`` message with ``CONNECTION_BROKEN`` or a ``state`` with a ``FATAL`` error.
    """
    events = list(events)
    result: list[dict[str, Any]] = []
    for failure in (event for event in events if event["kind"] == "robot_failed"):
        robot = failure["entity"]
        seen: float | None = None
        how: str | None = None
        for event in events:
            if event["kind"] != "message" or event["t"] < failure["t"]:
                continue
            parts = event["topic"].split("/")
            if len(parts) != 5 or parts[3] != robot:
                continue
            payload = event["payload"]
            if parts[4] == "connection" and payload.get("connectionState") == "CONNECTION_BROKEN":
                seen, how = event["t"], "CONNECTION_BROKEN"
                break
            if parts[4] == "state" and any(e.get("errorLevel") == "FATAL" for e in payload.get("errors", [])):
                seen, how = event["t"], "FATAL"
                break
        result.append(
            {
                "robot": robot,
                "t_failed": failure["t"],
                "t_visible": seen,
                "delay_s": None if seen is None else seen - failure["t"],
                "how": how,
                "blocks": list(failure["blocks"]),
            }
        )
    return result


def last_message_time(events: Iterable[Event], sender: str) -> float | None:
    times = [event["t"] for event in events if event["kind"] == "message" and event["sender"] == sender]
    return max(times) if times else None
