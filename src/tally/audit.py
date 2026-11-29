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


# --------------------------------------------------------------------------------------------- logbook
_LOG_REFERENCE = "Logbuch #"


def _referenced_entry(text: Any, logbook: Mapping[int, Mapping[str, Any]]) -> Mapping[str, Any] | None:
    if not isinstance(text, str) or not text.startswith(_LOG_REFERENCE):
        return None
    digits = text[len(_LOG_REFERENCE) :].split(":", 1)[0].strip()
    return logbook.get(int(digits)) if digits.isdigit() else None


def unexplained_messages(
    events: Iterable[Event], logbook: Iterable[Mapping[str, Any]], sender: str = "einsatzleiter"
) -> list[str]:
    """Orders and instant actions sent by the dispatcher that do not point at a matching decision.

    Every order must carry "Logbuch #n" in ``orderDescription`` and every instant action in
    ``actionDescriptor``; entry *n* must exist, be a decision with a reason, and be about the same robot.
    """
    entries = {int(entry["seq"]): entry for entry in logbook}
    problems: list[str] = []

    def check(reference: Any, robot: str, what: str, t: float) -> None:
        entry = _referenced_entry(reference, entries)
        if entry is None:
            problems.append(f"t={t:.3f}s: {what} to {robot} has no logbook reference ({reference!r})")
        elif entry["art"] != "Entscheidung" or not entry.get("grund"):
            problems.append(
                f"t={t:.3f}s: {what} to {robot} points at #{entry['seq']}, which is no reasoned decision"
            )
        elif entry.get("robot") != robot:
            problems.append(
                f"t={t:.3f}s: {what} to {robot} points at #{entry['seq']} about {entry.get('robot')}"
            )
        elif entry["t"] > t:
            problems.append(f"t={t:.3f}s: {what} to {robot} was sent before its entry #{entry['seq']}")

    for event in events:
        if event["kind"] != "message" or event["sender"] != sender:
            continue
        parts = event["topic"].split("/")
        robot, topic = parts[3], parts[4]
        payload = event["payload"]
        if topic == "order":
            check(payload.get("orderDescription"), robot, f"order {payload.get('orderId')}", event["t"])
        elif topic == "instantActions":
            for action in payload.get("actions", []):
                check(
                    action.get("actionDescriptor"),
                    robot,
                    f"instant action {action.get('actionType')}",
                    event["t"],
                )
        else:
            problems.append(f"t={event['t']:.3f}s: dispatcher published on unexpected topic {event['topic']}")
    return problems


def unexplained_task_changes(
    tasks: Iterable[Mapping[str, Any]], logbook: Iterable[Mapping[str, Any]]
) -> list[str]:
    """Status changes of tasks that no logbook entry about that task (or its goal) explains."""
    entries = {int(entry["seq"]): entry for entry in logbook}
    problems: list[str] = []
    for task in tasks:
        for change in task["history"]:
            entry = entries.get(int(change["logSeq"]))
            if entry is None:
                problems.append(
                    f"{task['id']} -> {change['status']}: entry #{change['logSeq']} does not exist"
                )
            elif entry["t"] != change["t"]:
                problems.append(
                    f"{task['id']} -> {change['status']}: entry #{entry['seq']} is from another time"
                )
            elif entry.get("task") not in (task["id"], None):
                problems.append(
                    f"{task['id']} -> {change['status']}: entry #{entry['seq']} is about {entry['task']}"
                )
    return problems


def decisions_without_reason(logbook: Iterable[Mapping[str, Any]]) -> list[str]:
    return [
        f"#{entry['seq']} {entry['kind']}: {entry['text']}"
        for entry in logbook
        if entry["art"] == "Entscheidung" and (not entry.get("grund") or ", weil " not in entry["satz"])
    ]


# --------------------------------------------------------------------------------------------- permission
def orders_without_permission(
    events: Iterable[Event], logbook: Iterable[Mapping[str, Any]], risky_nodes: Iterable[str]
) -> list[str]:
    """Orders that unload something at a node needing permission, sent without or before that permission.

    An order is risky if one of its nodes in ``risky_nodes`` carries a ``drop`` action. It is covered if the
    logbook entry it points at names a task for which an "Erlaubnis" entry with ``erteilt: true`` exists
    that is not later than the order.
    """
    entries = {int(entry["seq"]): entry for entry in logbook}
    granted_at: dict[str, float] = {}
    for entry in entries.values():
        if entry["kind"] == "Erlaubnis" and entry["data"].get("erteilt") is True:
            for task in entry["data"].get("tasks", []):
                granted_at[task] = min(granted_at.get(task, entry["t"]), entry["t"])
    risky = set(risky_nodes)
    problems: list[str] = []
    for event in events:
        if event["kind"] != "message" or not event["topic"].endswith("/order"):
            continue
        payload = event["payload"]
        unloads = [
            node["nodeId"]
            for node in payload.get("nodes", [])
            if node["nodeId"] in risky and any(a.get("actionType") == "drop" for a in node.get("actions", []))
        ]
        if not unloads:
            continue
        referenced = _referenced_entry(payload.get("orderDescription"), entries)
        task = referenced.get("task") if referenced is not None else None
        order = f"t={event['t']:.3f}s: order {payload.get('orderId')}"
        if task is None:
            problems.append(f"{order} unloads at {unloads[0]} for no known task")
        elif task not in granted_at:
            problems.append(f"{order} unloads at {unloads[0]} for {task} without permission")
        elif granted_at[task] > event["t"]:
            problems.append(f"{order} for {task} was sent before the permission")
    return problems
