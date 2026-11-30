"""The bridge between Tally's in-process bus and a real MQTT broker, for robots that are not simulated.

The dispatcher talks to every robot over the bus and does not know which kind it is. For a foreign robot the
bridge carries the messages across:

* **out:** ``order`` and ``instantActions`` the dispatcher publishes for that robot are sent to the broker
  (with a wall-clock timestamp instead of the simulation's);
* **in:** ``state``, ``connection`` and ``visualization`` the robot publishes are put onto the bus, as if a
  simulated robot had sent them.

The bridge also keeps count: how many messages went each way, and how many incoming ones Tally could not
read (not JSON, or not the fields Tally's models require).
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError

from tally.bus import MessageBus, Payload
from tally.mqtt.client import MqttClient, MqttFehler
from tally.sim.robot import RobotSpec
from tally.vda5050.messages import Connection, State, Visualization, WireModel
from tally.vda5050.topics import Topic, parse_robot_topic, robot_topic

_OUT = (Topic.ORDER, Topic.INSTANT_ACTIONS)
_IN: dict[Topic, type[WireModel]] = {
    Topic.STATE: State,
    Topic.CONNECTION: Connection,
    Topic.VISUALIZATION: Visualization,
}


def jetzt() -> str:
    """Wall-clock time in the format VDA 5050 asks for (ISO 8601, UTC, milliseconds)."""
    now = datetime.now(UTC)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


class Bruecke:
    def __init__(
        self,
        bus: MessageBus,
        client: MqttClient,
        robots: Sequence[RobotSpec],
        lock: threading.RLock,
        *,
        uhr: Callable[[], str] = jetzt,
    ) -> None:
        """``lock`` guards the simulation: incoming messages arrive on the client's thread and are put onto
        the bus while holding it."""
        self._bus = bus
        self._client = client
        self._robots = {spec.serial_number: spec for spec in robots}
        self._lock = lock
        self._uhr = uhr
        self.hinaus: dict[str, int] = {}
        self.herein: dict[str, int] = {}
        self.unlesbar: list[dict[str, Any]] = []
        self.sende_fehler: list[str] = []

    def start(self) -> None:
        """Subscribe on both sides. The client must be connected.

        Must be called *without* holding the lock: the first messages arrive while the subscriptions are
        still being confirmed, and putting them onto the bus needs the lock.
        """
        self._client.on_message = self._von_mqtt
        with self._lock:
            for spec in self._robots.values():
                for topic in _OUT:
                    self._bus.subscribe(
                        robot_topic(spec.manufacturer, spec.serial_number, topic), self._zu_mqtt
                    )
        for spec in self._robots.values():
            for topic in _IN:
                # connection: quality of service 1, as the standard asks; it also delivers the retained state
                qos = 1 if topic is Topic.CONNECTION else 0
                self._client.subscribe(robot_topic(spec.manufacturer, spec.serial_number, topic), qos=qos)

    # ------------------------------------------------------------------ out: bus -> broker
    def _zu_mqtt(self, topic: str, payload: Payload) -> None:
        message = dict(payload)
        message["timestamp"] = self._uhr()  # a real robot expects real time, not the simulation's calendar
        name = topic.rsplit("/", 1)[1]
        try:
            self._client.publish(topic, json.dumps(message, ensure_ascii=False))
        except MqttFehler as exc:
            self.sende_fehler.append(f"{name}: {exc}")
            return
        self.hinaus[name] = self.hinaus.get(name, 0) + 1

    # ------------------------------------------------------------------ in: broker -> bus
    def _von_mqtt(self, topic: str, raw: bytes) -> None:
        parsed = parse_robot_topic(topic)
        if parsed is None or parsed[1] not in self._robots or parsed[2] not in _IN:
            return
        manufacturer, serial, kind = parsed
        try:
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("kein JSON-Objekt")
            _IN[kind].from_wire(
                payload
            )  # can Tally read it? (the dispatcher would silently drop it otherwise)
        except (UnicodeDecodeError, ValueError, ValidationError) as exc:
            self.unlesbar.append({"topic": topic, "grund": str(exc)[:300]})
            return
        self.herein[kind.value] = self.herein.get(kind.value, 0) + 1
        with self._lock:
            self._bus.publish(
                topic, payload, sender=f"{manufacturer}/{serial}", retain=kind is Topic.CONNECTION
            )

    def zahlen(self) -> dict[str, Any]:
        return {
            "hinaus": dict(sorted(self.hinaus.items())),
            "herein": dict(sorted(self.herein.items())),
            "unlesbar": list(self.unlesbar),
            "sende_fehler": list(self.sende_fehler),
        }
