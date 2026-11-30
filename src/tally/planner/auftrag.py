"""Giving the dispatcher a goal as a sentence: plan it, then accept it or ask back."""

from __future__ import annotations

from tally.dispatch.dispatcher import Dispatcher, PlanKonflikt
from tally.planner.planer import Planer, PlanErgebnis


def gib_ziel(dispatcher: Dispatcher, planer: Planer, text: str) -> PlanErgebnis:
    """Translate ``text`` with ``planer`` and hand the result to ``dispatcher``.

    An accepted plan becomes a goal with tasks; anything else becomes a "Rückfrage" entry in the logbook and
    nothing is executed.
    """
    ergebnis = planer.plane(text, dispatcher.weltwissen())
    if not ergebnis.verstanden:
        dispatcher.reject_goal(text, ergebnis.grund, ergebnis.rueckfrage)
        return ergebnis
    try:
        dispatcher.submit_plan(
            text, ergebnis.schritte, quelle=f"das Sprachmodell {ergebnis.modell}", frist=ergebnis.frist
        )
    except PlanKonflikt as exc:
        ergebnis.verstanden = False
        ergebnis.grund = str(exc)
        ergebnis.rueckfrage = "Das passt nicht zur aktuellen Lage. Bitte das Ziel anpassen."
        dispatcher.reject_goal(text, ergebnis.grund, ergebnis.rueckfrage)
    return ergebnis
