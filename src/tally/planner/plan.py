"""The plan a goal is translated into, and the fixed checks a plan must pass before anything happens.

A plan is a short list of steps of three kinds:

* ``raeumen``: bring every crate from zone ``von`` to zone ``nach`` (the dispatcher adds a final check),
* ``bringen``: bring one crate ``kiste`` to zone ``nach``,
* ``pruefen``: look what lies in zone ``zone``.

The language model only fills in this form. Whether the places and crates exist is decided here, by plain
code: the model cannot talk a non-existent hall into existence.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

Aktion = Literal["raeumen", "bringen", "pruefen"]

# What the model must produce (enforced by constrained decoding). Every field is required so that the form
# is always complete; fields that do not belong to an action stay empty ("").
ANTWORT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "verstanden": {"type": "boolean"},
        "rueckfrage": {"type": "string"},
        "frist": {"type": "string"},
        "schritte": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "aktion": {"type": "string", "enum": ["raeumen", "bringen", "pruefen"]},
                    "von": {"type": "string"},
                    "nach": {"type": "string"},
                    "kiste": {"type": "string"},
                    "zone": {"type": "string"},
                    "riskant": {"type": "boolean"},
                    "risiko_grund": {"type": "string"},
                },
                "required": ["aktion", "von", "nach", "kiste", "zone", "riskant", "risiko_grund"],
            },
        },
    },
    "required": ["verstanden", "rueckfrage", "frist", "schritte"],
}


class RohSchritt(BaseModel):
    aktion: Aktion
    von: str = ""
    nach: str = ""
    kiste: str = ""
    zone: str = ""
    riskant: bool = False
    risiko_grund: str = ""


class RohAntwort(BaseModel):
    """The model's answer exactly as the schema shapes it (not yet checked against the world)."""

    verstanden: bool
    rueckfrage: str = ""
    frist: str = ""
    schritte: list[RohSchritt] = []


@dataclass(frozen=True)
class Schritt:
    """One checked step: every name in it exists."""

    aktion: Aktion
    von: str | None = None  # raeumen
    nach: str | None = None  # raeumen, bringen
    kiste: str | None = None  # bringen
    zone: str | None = None  # pruefen
    riskant_laut_modell: bool = False
    risiko_grund: str | None = None

    def kurz(self) -> dict[str, str]:
        """The step reduced to what defines it (for comparing with an expected plan)."""
        if self.aktion == "raeumen":
            return {"aktion": "raeumen", "von": self.von or "", "nach": self.nach or ""}
        if self.aktion == "bringen":
            return {"aktion": "bringen", "kiste": self.kiste or "", "nach": self.nach or ""}
        return {"aktion": "pruefen", "zone": self.zone or ""}

    def text(self) -> str:
        if self.aktion == "raeumen":
            return f"{self.von} räumen, alles nach {self.nach}"
        if self.aktion == "bringen":
            return f"{self.kiste} nach {self.nach} bringen"
        return f"{self.zone} kontrollieren"


@dataclass(frozen=True)
class Weltwissen:
    """What the planner may refer to: the zones with a word on what they are, and where each crate lies."""

    zonen: Mapping[str, str]  # name -> short description
    kisten: Mapping[str, str]  # crate -> zone it lies in ("" if it is on a robot)

    def als_text(self) -> str:
        zones = "\n".join(f"- {name}: {text}" for name, text in self.zonen.items())
        by_zone: dict[str, list[str]] = {}
        for crate, zone in self.kisten.items():
            by_zone.setdefault(zone or "unterwegs", []).append(crate)
        crates = "\n".join(f"- {zone}: {', '.join(names)}" for zone, names in by_zone.items()) or "- keine"
        return f"Zonen:\n{zones}\n\nKisten und wo sie liegen:\n{crates}"


class PlanFehler(ValueError):
    """The plan cannot be accepted; the message says why, in German, for the logbook."""


def lies_antwort(text: str) -> RohAntwort:
    """Parse the model's raw text; :class:`PlanFehler` if it is not the required form."""
    try:
        return RohAntwort.model_validate_json(text)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"]) or "Antwort"
        raise PlanFehler(f"die Antwort nicht die verlangte Form hat ({where}: {first['msg']})") from exc


def pruefe(antwort: RohAntwort, welt: Weltwissen) -> list[Schritt]:
    """Check an understood plan against the world; returns the steps or raises :class:`PlanFehler`."""
    if not antwort.verstanden:
        raise PlanFehler("das Ziel als nicht verstanden markiert ist")
    if not antwort.schritte:
        raise PlanFehler("der Plan keinen Schritt enthält")
    steps: list[Schritt] = []
    moved: dict[str, int] = {}
    cleared: set[str] = set()
    for number, raw in enumerate(antwort.schritte, start=1):
        reason = raw.risiko_grund.strip() or None
        if raw.aktion == "raeumen":
            source, target = _zone(raw.von, welt, number, "von"), _zone(raw.nach, welt, number, "nach")
            if source == target:
                raise PlanFehler(f"Schritt {number} die Zone {source} in sich selbst räumen will")
            if source in cleared:
                raise PlanFehler(f"der Plan die Zone {source} zweimal räumt")
            cleared.add(source)
            steps.append(
                Schritt(
                    "raeumen", von=source, nach=target, riskant_laut_modell=raw.riskant, risiko_grund=reason
                )
            )
        elif raw.aktion == "bringen":
            crate = raw.kiste.strip()
            if crate not in welt.kisten:
                raise PlanFehler(f"Schritt {number} die unbekannte Kiste {crate or '(leer)'} nennt")
            target = _zone(raw.nach, welt, number, "nach")
            if welt.kisten[crate] == target:
                raise PlanFehler(f"Schritt {number} {crate} nach {target} bringen will, wo sie schon liegt")
            if not welt.kisten[crate]:
                raise PlanFehler(f"Schritt {number} {crate} bringen will, die gerade auf einem Roboter liegt")
            if crate in moved:
                raise PlanFehler(f"der Plan {crate} in Schritt {moved[crate]} und {number} bewegt")
            moved[crate] = number
            steps.append(
                Schritt(
                    "bringen", kiste=crate, nach=target, riskant_laut_modell=raw.riskant, risiko_grund=reason
                )
            )
        else:
            zone = _zone(raw.zone, welt, number, "zone")
            steps.append(Schritt("pruefen", zone=zone, riskant_laut_modell=raw.riskant, risiko_grund=reason))
    for crate, number in moved.items():
        if welt.kisten[crate] in cleared:
            raise PlanFehler(
                f"der Plan {crate} in Schritt {number} einzeln bewegt und zugleich ihre Zone räumt"
            )
    return steps


def _zone(name: str, welt: Weltwissen, number: int, field: str) -> str:
    name = name.strip()
    if name not in welt.zonen:
        raise PlanFehler(f"Schritt {number} im Feld {field!r} den unbekannten Ort {name or '(leer)'} nennt")
    return name


def gleicher_plan(schritte: Sequence[Schritt], erwartet: Sequence[Mapping[str, str]]) -> bool:
    """Do the steps match an expected plan? The order of the steps does not matter."""

    def key(step: Mapping[str, str]) -> tuple[tuple[str, str], ...]:
        return tuple(sorted(step.items()))

    return sorted(key(step.kurz()) for step in schritte) == sorted(key(dict(step)) for step in erwartet)
