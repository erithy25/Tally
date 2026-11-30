"""Topic names as VDA 5050 3.0.0 suggests them: ``vda5050/v3/<manufacturer>/<serialNumber>/<topic>``.

Humans are not part of the standard; their state travels on Tally's own ``tally/v1/human/<id>/state``. A
task for a person goes out on ``tally/v1/human/<id>/task`` and the person's answer ("angenommen",
"erledigt", "geht nicht") comes back on ``tally/v1/human/<id>/response``.
"""

from __future__ import annotations

from enum import StrEnum

INTERFACE = "vda5050"
MAJOR_VERSION = "v3"
HUMAN_PREFIX = "tally/v1/human"


class Topic(StrEnum):
    ORDER = "order"
    INSTANT_ACTIONS = "instantActions"
    STATE = "state"
    CONNECTION = "connection"
    VISUALIZATION = "visualization"


def robot_topic(manufacturer: str, serial_number: str, topic: Topic) -> str:
    return f"{INTERFACE}/{MAJOR_VERSION}/{manufacturer}/{serial_number}/{topic.value}"


def all_robots(topic: Topic) -> str:
    """Subscription pattern for ``topic`` of every robot."""
    return f"{INTERFACE}/{MAJOR_VERSION}/+/+/{topic.value}"


def parse_robot_topic(name: str) -> tuple[str, str, Topic] | None:
    """``(manufacturer, serial number, topic)`` of a robot topic name, ``None`` for anything else."""
    parts = name.split("/")
    if len(parts) != 5 or parts[0] != INTERFACE or parts[1] != MAJOR_VERSION:
        return None
    try:
        return parts[2], parts[3], Topic(parts[4])
    except ValueError:
        return None


def human_topic(human_id: str) -> str:
    return f"{HUMAN_PREFIX}/{human_id}/state"


def all_humans() -> str:
    return f"{HUMAN_PREFIX}/+/state"


def human_task_topic(human_id: str) -> str:
    """Fleet control -> the person's device: a task is offered or withdrawn."""
    return f"{HUMAN_PREFIX}/{human_id}/task"


def human_response_topic(human_id: str) -> str:
    """The person's device -> fleet control: accepted, done, cannot do it."""
    return f"{HUMAN_PREFIX}/{human_id}/response"


def all_human_responses() -> str:
    return f"{HUMAN_PREFIX}/+/response"


def parse_human_topic(name: str) -> tuple[str, str] | None:
    """``(human id, "state" | "task" | "response")`` of a human topic name, ``None`` for anything else."""
    parts = name.split("/")
    if (
        len(parts) != 5
        or "/".join(parts[:3]) != HUMAN_PREFIX
        or parts[4] not in ("state", "task", "response")
    ):
        return None
    return parts[3], parts[4]
