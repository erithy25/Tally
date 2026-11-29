"""The event log of a run: everything that happened, in order, as plain data.

Two runs are "the same" exactly if their traces are byte-identical; :meth:`Trace.digest` is the fingerprint
used by the reproducibility tests. Events are plain dicts so that an independent checker (and later the UI)
can read them without importing the simulation.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator
from typing import Any

from simclock import Simulation

Event = dict[str, Any]


class Trace:
    """Append-only list of events, each stamped with a running number and the simulation time."""

    def __init__(self, sim: Simulation) -> None:
        self._sim = sim
        self._events: list[Event] = []
        self._listeners: list[Callable[[Event], None]] = []

    def record(self, kind: str, **fields: Any) -> Event:
        event: Event = {"n": len(self._events), "t": self._sim.now, "kind": kind, **fields}
        self._events.append(event)
        for listener in self._listeners:
            listener(event)
        return event

    def listen(self, listener: Callable[[Event], None]) -> None:
        """Call ``listener`` for every event recorded from now on."""
        self._listeners.append(listener)

    def __len__(self) -> int:
        return len(self._events)

    def __iter__(self) -> Iterator[Event]:
        return iter(self._events)

    def of_kind(self, *kinds: str) -> list[Event]:
        return [event for event in self._events if event["kind"] in kinds]

    def to_jsonl(self) -> str:
        """One JSON object per line, keys sorted, so equal traces give equal text."""
        return "".join(
            json.dumps(event, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"
            for event in self._events
        )

    def digest(self) -> str:
        return hashlib.sha256(self.to_jsonl().encode("utf-8")).hexdigest()
