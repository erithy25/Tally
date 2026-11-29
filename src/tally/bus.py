"""In-process message broker with MQTT semantics, running on the simulation clock.

Robots and fleet control never call each other; they publish and subscribe on topics, exactly as they would
over MQTT (the transport VDA 5050 prescribes). The broker offers what the standard relies on:

* topic wildcards ``+`` (one level) and ``#`` (all remaining levels),
* retained messages (a late subscriber still learns the last ``connection`` state),
* the *last will*: a client registers a message when it connects; if the client then falls silent for
  1.5 keep-alive intervals, the broker publishes that message on its behalf.

Delivery takes ``latency_s`` of simulated time. Payloads are copied through JSON on publish, so sender and
receivers cannot share mutable state by accident, and everything on the bus is guaranteed to be serializable.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from typing import Any

from simclock import Priority, Simulation
from tally.trace import Trace

Payload = dict[str, Any]
Handler = Callable[[str, Payload], None]

KEEP_ALIVE_FACTOR = 1.5


def topic_matches(pattern: str, topic: str) -> bool:
    """MQTT topic filter: ``+`` matches one level, a trailing ``#`` matches all remaining levels."""
    pattern_levels = pattern.split("/")
    topic_levels = topic.split("/")
    for index, level in enumerate(pattern_levels):
        if level == "#":
            return index == len(pattern_levels) - 1
        if index >= len(topic_levels):
            return False
        if level not in ("+", topic_levels[index]):
            return False
    return len(pattern_levels) == len(topic_levels)


@dataclass
class _Client:
    will_topic: str
    will_payload: Payload
    keep_alive_s: float
    last_seen: float
    connected: bool = True


class MessageBus:
    """Broker for one simulation. All timing uses the simulation clock."""

    def __init__(
        self, sim: Simulation, trace: Trace, latency_s: float = 0.02, last_will: bool = True
    ) -> None:
        if latency_s < 0:
            raise ValueError(f"latency_s must be >= 0, got {latency_s}")
        self._sim = sim
        self._trace = trace
        self.latency_s = latency_s
        self.last_will = last_will
        self._subscriptions: list[tuple[str, Handler]] = []
        self._retained: dict[str, Payload] = {}
        self._clients: dict[str, _Client] = {}
        self.published = 0

    # ------------------------------------------------------------------ publish / subscribe
    def subscribe(self, pattern: str, handler: Handler) -> None:
        """Deliver every message whose topic matches ``pattern`` to ``handler(topic, payload)``."""
        self._subscriptions.append((pattern, handler))
        for topic in sorted(self._retained):
            if topic_matches(pattern, topic):
                self._deliver_later(handler, topic, self._retained[topic])

    def publish(self, topic: str, payload: Mapping[str, Any], *, sender: str, retain: bool = False) -> None:
        """Publish ``payload`` on ``topic``; ``sender`` names the client (event log, keep-alive)."""
        message: Payload = json.loads(json.dumps(payload))
        self.published += 1
        self._trace.record("message", topic=topic, sender=sender, payload=message)
        self.keep_alive(sender)
        if retain:
            self._retained[topic] = message
        for pattern, handler in list(self._subscriptions):
            if topic_matches(pattern, topic):
                self._deliver_later(handler, topic, message)

    def _deliver_later(self, handler: Handler, topic: str, message: Payload) -> None:
        copy: Payload = json.loads(json.dumps(message))
        self._sim.at(self._sim.now + self.latency_s, Priority.DELIVERY, partial(handler, topic, copy))

    # ------------------------------------------------------------------ clients and last will
    def connect(
        self, client_id: str, *, will_topic: str, will_payload: Mapping[str, Any], keep_alive_s: float
    ) -> None:
        """Register a client with its last will. The client must show activity every ``keep_alive_s``."""
        if keep_alive_s <= 0:
            raise ValueError(f"keep_alive_s must be > 0, got {keep_alive_s}")
        self._clients[client_id] = _Client(
            will_topic=will_topic,
            will_payload=json.loads(json.dumps(will_payload)),
            keep_alive_s=keep_alive_s,
            last_seen=self._sim.now,
        )
        self._schedule_check(client_id)

    def keep_alive(self, client_id: str) -> None:
        """Sign of life of a client (every publish counts as one)."""
        client = self._clients.get(client_id)
        if client is not None and client.connected:
            client.last_seen = self._sim.now

    def _schedule_check(self, client_id: str) -> None:
        client = self._clients[client_id]
        deadline = client.last_seen + KEEP_ALIVE_FACTOR * client.keep_alive_s
        self._sim.at(deadline, Priority.BRAIN, partial(self._check, client_id))

    def _check(self, client_id: str) -> None:
        client = self._clients[client_id]
        if not client.connected:
            return
        deadline = client.last_seen + KEEP_ALIVE_FACTOR * client.keep_alive_s
        if self._sim.now + 1e-9 < deadline:
            self._schedule_check(client_id)
            return
        client.connected = False
        self._trace.record("client_lost", client=client_id, silent_since=client.last_seen)
        if self.last_will:
            self.publish(client.will_topic, client.will_payload, sender="broker", retain=True)
