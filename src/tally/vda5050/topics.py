"""Topic names as VDA 5050 3.0.0 suggests them: ``vda5050/v3/<manufacturer>/<serialNumber>/<topic>``.

Humans are not part of the standard; their state travels on Tally's own ``tally/v1/human/<id>/state``.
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
