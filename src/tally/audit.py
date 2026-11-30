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


_Point = tuple[float, float]
_Stretch = tuple[float, float, _Point, _Point]  # from time, to time, from point, to point


def _along(stretch: _Stretch, t: float) -> _Point:
    t0, t1, (x0, y0), (x1, y1) = stretch
    share = 0.0 if t1 <= t0 else min(1.0, max(0.0, (t - t0) / (t1 - t0)))
    return x0 + (x1 - x0) * share, y0 + (y1 - y0) * share


def near_misses(
    events: Iterable[Event], site: Mapping[str, Any], limit_m: float = 2.0, step_s: float = 0.25
) -> list[dict[str, Any]]:
    """Moments at which a *driving* robot was closer than ``limit_m`` to a person off the footpath.

    People leave the footpath to reach a broken-down robot (events ``free_depart``/``free_arrive``); the
    simulation does not make robots brake for them. This recomputes, from movements alone, how often that
    would have mattered: one record per person, robot and outing, with the smallest distance seen (sampled
    every ``step_s`` seconds, positions interpolated along straight moves).
    """
    events = list(events)
    position = {node["id"]: (float(node["x"]), float(node["y"])) for node in site["nodes"]}
    kinds = {str(event["entity"]): event["entity_kind"] for event in events if event["kind"] == "placed"}
    drives: dict[str, list[_Stretch]] = {}  # per robot: every move from node to node
    failed_at: dict[str, float] = {}  # a broken-down robot stops driving for good
    outings: dict[
        str, list[list[_Stretch]]
    ] = {}  # per person: each stretch off the footpath, walks and waits
    standing: dict[str, tuple[float, _Point]] = {}
    for event in events:
        kind = event["kind"]
        if kind not in ("robot_failed", "depart", "free_depart", "free_arrive"):
            continue
        who = str(event["entity"])
        if kind == "robot_failed":
            failed_at[who] = event["t"]
        elif kind == "depart":
            if kinds.get(who) == "robot":
                drives.setdefault(who, []).append(
                    (event["t"], event["t_arrive"], position[event["start"]], position[event["end"]])
                )
        elif kind == "free_depart":
            trips = outings.setdefault(who, [])
            if who in standing:  # waited at a point since the last walk: same outing
                since, where = standing.pop(who)
                trips[-1].append((since, event["t"], where, where))
            else:
                trips.append([])
            trips[-1].append(
                (event["t"], event["t_arrive"], (event["x0"], event["y0"]), (event["x"], event["y"]))
            )
        elif not event["on_path"]:
            standing[who] = (event["t"], (event["x"], event["y"]))

    found: list[dict[str, Any]] = []
    for human, trips in sorted(outings.items()):
        for outing in trips:
            closest: dict[str, tuple[float, float]] = {}
            for stretch in outing:
                steps = max(1, int((stretch[1] - stretch[0]) / step_s))
                for index in range(steps + 1):
                    t = stretch[0] + (stretch[1] - stretch[0]) * index / steps
                    hx, hy = _along(stretch, t)
                    for robot, moves in drives.items():
                        if t >= failed_at.get(robot, float("inf")):
                            continue
                        move = next((m for m in moves if m[0] <= t <= m[1]), None)
                        if move is None:
                            continue  # standing still
                        rx, ry = _along(move, t)
                        distance = ((hx - rx) ** 2 + (hy - ry) ** 2) ** 0.5
                        if distance < limit_m and distance < closest.get(robot, (limit_m, 0.0))[0]:
                            closest[robot] = (distance, t)
            for robot, (distance, t) in sorted(closest.items()):
                found.append(
                    {"t": round(t, 3), "human": human, "robot": robot, "distance_m": round(distance, 2)}
                )
    return found


# --------------------------------------------------------------------------------------------- logbook
_LOG_REFERENCE = "Logbuch #"
_HUMAN_PREFIX = "tally/v1/human/"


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
        elif event["topic"].startswith(_HUMAN_PREFIX) and topic == "task":
            # a task for a person (or its withdrawal): must point at a reasoned decision about that person
            human, t = parts[3], event["t"]
            what = f"task message ({payload.get('art')}) to {human}"
            entry = _referenced_entry(payload.get("beschreibung"), entries)
            if entry is None:
                problems.append(f"t={t:.3f}s: {what} has no logbook reference")
            elif entry["art"] != "Entscheidung" or not entry.get("grund"):
                problems.append(
                    f"t={t:.3f}s: {what} points at #{entry['seq']}, which is no reasoned decision"
                )
            elif entry["data"].get("mensch") != human or entry.get("task") != payload.get("taskId"):
                problems.append(
                    f"t={t:.3f}s: {what} points at #{entry['seq']} about someone or something else"
                )
            elif entry["t"] > t:
                problems.append(f"t={t:.3f}s: {what} was sent before its entry #{entry['seq']}")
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
