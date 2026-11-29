"""Which steps need a person's permission before a robot may start on them.

The rule is a table in plain code. The language model can add a request (by marking a step as risky) but can
never remove one.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from tally.planner.plan import Schritt

# Destination zone -> why bringing something there needs permission.
RISIKO_ZIELORTE: dict[str, str] = {
    "Schleuse": "Ausschleusen nicht umkehrbar ist: was in der Schleuse abgestellt wird, verlässt die Basis",
}


def risiko(schritt: Schritt) -> str | None:
    """Why ``schritt`` needs permission, or ``None`` if it does not."""
    if schritt.aktion in ("raeumen", "bringen") and schritt.nach in RISIKO_ZIELORTE:
        return RISIKO_ZIELORTE[schritt.nach]
    if schritt.riskant_laut_modell:
        reason = schritt.risiko_grund or "ohne Angabe eines Grundes"
        return f"das Sprachmodell den Schritt als riskant einstuft ({reason})"
    return None


@dataclass
class Freigabe:
    """One request for permission and its answer."""

    id: str
    goal: str
    text: str  # the step, in words
    grund: str  # why permission is needed
    tasks: tuple[str, ...]
    angefragt_t: float
    status: str = "offen"  # "offen", "erteilt", "verweigert"
    von: str | None = None  # who answered
    beantwortet_t: float | None = None
    history: list[int] = field(default_factory=list)  # logbook entries about it

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "goal": self.goal,
            "text": self.text,
            "grund": self.grund,
            "tasks": list(self.tasks),
            "status": self.status,
            "von": self.von,
            "angefragtT": self.angefragt_t,
            "beantwortetT": self.beantwortet_t,
        }
