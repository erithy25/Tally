"""Guided tasks for people: what the dispatcher remembers about one of them.

Since phase 7 a task no robot can finish any more is not just reported: one particular person is asked to do
it, with a sentence that says where to go, what to take and where to bring it. The rules (who is asked, what
happens on "angenommen", "erledigt", "geht nicht" and on silence) are laid down in
``docs/phasen/phase-7-vorab.md`` and implemented in :mod:`tally.dispatch.dispatcher`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class AufgabeStatus(StrEnum):
    SUCHT = "sucht"  # no person is asked at the moment
    GEFRAGT = "gefragt"  # offered to one person, no answer yet
    ARBEITET = "arbeitet"  # that person accepted
    ERLEDIGT = "erledigt"
    AUFGEGEBEN = "aufgegeben"  # nobody takes it, or it is overdue: reported to the control room


@dataclass
class Angebot:
    """One offer of the task to one person, and what became of it."""

    mensch: str
    t: float
    entfernung_m: float
    log_seq: int
    ergebnis: str = "offen"  # "offen", "angenommen", "geht nicht", "nicht reagiert"
    ergebnis_t: float | None = None
    grund: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "mensch": self.mensch,
            "t": self.t,
            "entfernungM": round(self.entfernung_m, 3),
            "logSeq": self.log_seq,
            "ergebnis": self.ergebnis,
            "ergebnisT": self.ergebnis_t,
            "grund": self.grund,
        }


@dataclass
class MenschAufgabe:
    """A recovery: a crate lies on a broken-down robot and a person is to carry it to its destination."""

    task: str
    ursache: str  # cause key of the intervention (docs/kennzahl-eingriffe.md)
    kiste: str
    roboter: str  # serial number of the broken-down robot
    ort: str  # node the robot lies at (or last passed)
    x: float  # where the dispatcher believes the robot lies
    y: float
    zugang: str  # footpath node closest to the robot
    ziel: str  # bay the crate is to be put down in
    ziel_zone: str
    angelegt_t: float
    status: AufgabeStatus = AufgabeStatus.SUCHT
    mensch: str | None = None  # who is asked or working right now
    anleitung: str = ""  # the sentence for that person
    angebote: list[Angebot] = field(default_factory=list)
    angenommen_t: float | None = None
    erledigt_t: float | None = None
    abgestellt_in: str | None = None

    @property
    def offen(self) -> bool:
        return self.status in (AufgabeStatus.SUCHT, AufgabeStatus.GEFRAGT, AufgabeStatus.ARBEITET)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task": self.task,
            "ursache": self.ursache,
            "kiste": self.kiste,
            "roboter": self.roboter,
            "ort": self.ort,
            "x": self.x,
            "y": self.y,
            "zugang": self.zugang,
            "ziel": self.ziel,
            "zielZone": self.ziel_zone,
            "status": self.status.value,
            "mensch": self.mensch,
            "anleitung": self.anleitung,
            "angelegtT": self.angelegt_t,
            "angenommenT": self.angenommen_t,
            "erledigtT": self.erledigt_t,
            "abgestelltIn": self.abgestellt_in,
            "angebote": [angebot.to_dict() for angebot in self.angebote],
        }
