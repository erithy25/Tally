"""The logbook: every decision of the dispatcher as one plain German sentence with its reason.

Two sorts of entries:

* **Entscheidung** (decision): something the dispatcher chose to do. It must carry a reason; the sentence
  reads "<was>, weil <Grund>."
* **Beobachtung** (observation): something that happened and is worth knowing ("Aufgabe erledigt"). No reason
  needed.

Entries are numbered. Orders and instant actions the dispatcher sends carry "Logbuch #<Nummer>", so every
message on the bus can be traced back to the decision behind it.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from simclock import Simulation
from tally import timebase

LOG_REFERENCE = re.compile(r"Logbuch #(\d+)")


class EntryKind(StrEnum):
    ZIEL = "Ziel"  # a goal was accepted and split into tasks
    ZUTEILUNG = "Zuteilung"  # a task was given to a robot
    NEUVERGABE = "Neuvergabe"  # a task was given to another robot after a failure
    AUSFALL = "Ausfall"  # a robot is treated as broken down
    SPERRUNG = "Sperrung"  # a node is closed for traffic
    UMLEITUNG = "Umleitung"  # a robot is stopped or sent another way
    PARKEN = "Parken"  # a robot is sent to its parking spot
    MELDUNG = "Meldung"  # a person is asked to step in (escalation)
    MENSCH_AUFGABE = "Aufgabe an Mensch"  # a guided task is offered to one particular person
    RUECKZUG = "Rückzug"  # a task offered to or accepted by a person is taken back
    ANFRAGE = "Anfrage"  # a person is asked for permission before a risky step
    RUECKFRAGE = "Rückfrage"  # a goal was not accepted; the person is asked to rephrase
    ERLAUBNIS = "Erlaubnis"  # observation: a person granted or refused a permission
    ANTWORT = "Antwort"  # observation: a person accepted a task or said they cannot do it
    ERLEDIGT = "Erledigt"  # observation: a task is done
    BEOBACHTUNG = "Beobachtung"  # observation: anything else worth noting


DECISIONS = frozenset(
    {
        EntryKind.ZIEL,
        EntryKind.ZUTEILUNG,
        EntryKind.NEUVERGABE,
        EntryKind.AUSFALL,
        EntryKind.SPERRUNG,
        EntryKind.UMLEITUNG,
        EntryKind.PARKEN,
        EntryKind.MELDUNG,
        EntryKind.MENSCH_AUFGABE,
        EntryKind.RUECKZUG,
        EntryKind.ANFRAGE,
        EntryKind.RUECKFRAGE,
    }
)


class LogbookError(ValueError):
    """An entry breaks the rules of the logbook (a decision without a reason)."""


@dataclass(frozen=True)
class LogEntry:
    seq: int
    t: float
    kind: EntryKind
    text: str
    grund: str | None = None
    robot: str | None = None
    task: str | None = None
    data: Mapping[str, Any] = field(default_factory=dict)

    @property
    def decision(self) -> bool:
        return self.kind in DECISIONS

    @property
    def satz(self) -> str:
        """The entry as one sentence."""
        return f"{self.text}, weil {self.grund}." if self.grund else f"{self.text}."

    @property
    def reference(self) -> str:
        """Marker that orders and instant actions carry to point at this entry."""
        return f"Logbuch #{self.seq}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "t": self.t,
            "zeit": timebase.clock_text(self.t),
            "art": "Entscheidung" if self.decision else "Beobachtung",
            "kind": self.kind.value,
            "satz": self.satz,
            "text": self.text,
            "grund": self.grund,
            "robot": self.robot,
            "task": self.task,
            "data": dict(self.data),
        }


class Logbook:
    """Append-only list of entries."""

    def __init__(self, sim: Simulation) -> None:
        self._sim = sim
        self._entries: list[LogEntry] = []
        self._listeners: list[Callable[[LogEntry], None]] = []

    def add(
        self,
        kind: EntryKind,
        text: str,
        *,
        grund: str | None = None,
        robot: str | None = None,
        task: str | None = None,
        data: Mapping[str, Any] | None = None,
    ) -> LogEntry:
        if kind in DECISIONS and not (grund and grund.strip()):
            raise LogbookError(f"a decision needs a reason: {kind.value}: {text}")
        entry = LogEntry(
            len(self._entries) + 1, self._sim.now, kind, text, grund, robot, task, dict(data or {})
        )
        self._entries.append(entry)
        for listener in self._listeners:
            listener(entry)
        return entry

    def listen(self, listener: Callable[[LogEntry], None]) -> None:
        self._listeners.append(listener)

    def __len__(self) -> int:
        return len(self._entries)

    def __iter__(self) -> Iterator[LogEntry]:
        return iter(self._entries)

    def get(self, seq: int) -> LogEntry | None:
        return self._entries[seq - 1] if 1 <= seq <= len(self._entries) else None

    def of_kind(self, *kinds: EntryKind) -> list[LogEntry]:
        return [entry for entry in self._entries if entry.kind in kinds]

    def to_dicts(self) -> list[dict[str, Any]]:
        return [entry.to_dict() for entry in self._entries]

    def digest(self) -> str:
        text = json.dumps(self.to_dicts(), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def text(self) -> str:
        """The whole logbook, one line per entry: ``#3 06:00:12 Zuteilung: ...``."""
        return "\n".join(
            f"#{entry.seq:<3} {timebase.clock_text(entry.t)} {entry.kind.value + ':':<12} {entry.satz}"
            for entry in self._entries
        )
