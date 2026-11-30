"""Reports to a person ("Meldungen"): fixed cause keys and whether the intervention was necessary.

The rule is laid down in ``docs/kennzahl-eingriffe.md``. It is a table, not a judgement call: every report the
dispatcher writes carries one of the cause keys below, and each key is classified once.

* **nötig** (necessary): a physical state only a person can fix, whatever the fleet, the site or the
  dispatcher look like.
* **vermeidbar** (avoidable): everything else, with what would avoid it: another test setup (fleet
  composition), another site layout, or a better decision of the dispatcher.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum


class Ursache(StrEnum):
    """Why the dispatcher asked a person to step in."""

    LADUNG_AUF_AUSGEFALLENEM_ROBOTER = "ladung_auf_ausgefallenem_roboter"
    KEINE_FAEHIGKEIT = "keine_faehigkeit"
    ABHOLORT_GESPERRT = "abholort_gesperrt"
    KEIN_WEG = "kein_weg"
    KEIN_PARKPLATZ = "kein_parkplatz"
    AKTION_FEHLGESCHLAGEN = "aktion_fehlgeschlagen"
    AUFTRAG_ABGELEHNT = "auftrag_abgelehnt"
    KEIN_MENSCH_UEBERNIMMT = "kein_mensch_uebernimmt"
    BERGUNG_UEBERFAELLIG = "bergung_ueberfaellig"


class Einstufung(StrEnum):
    NOETIG = "nötig"
    VERMEIDBAR = "vermeidbar"
    UNGEKLAERT = "ungeklärt"


class Vermeidbar(StrEnum):
    """What would have avoided an avoidable report."""

    TESTAUFBAU = "Testaufbau"
    ANLAGE = "Anlage"
    EINSATZLEITER = "Einsatzleiter"


@dataclass(frozen=True)
class Bewertung:
    einstufung: Einstufung
    wodurch: Vermeidbar | None
    bedeutung: str


REGEL: dict[Ursache, Bewertung] = {
    Ursache.LADUNG_AUF_AUSGEFALLENEM_ROBOTER: Bewertung(
        Einstufung.NOETIG, None, "Die Ladung liegt auf einem ausgefallenen Roboter"
    ),
    Ursache.KEINE_FAEHIGKEIT: Bewertung(
        Einstufung.VERMEIDBAR,
        Vermeidbar.TESTAUFBAU,
        "Kein einsatzfähiger Roboter mit der nötigen Fähigkeit mehr da",
    ),
    Ursache.ABHOLORT_GESPERRT: Bewertung(
        Einstufung.VERMEIDBAR, Vermeidbar.ANLAGE, "Der ausgefallene Roboter liegt im Abholort selbst"
    ),
    Ursache.KEIN_WEG: Bewertung(
        Einstufung.VERMEIDBAR,
        Vermeidbar.ANLAGE,
        "Kein freier Weg zum Abholort, zum Abstellplatz oder in die Zone",
    ),
    Ursache.KEIN_PARKPLATZ: Bewertung(
        Einstufung.VERMEIDBAR, Vermeidbar.ANLAGE, "Ein Roboter erreicht keinen Parkplatz mehr"
    ),
    Ursache.AKTION_FEHLGESCHLAGEN: Bewertung(
        Einstufung.VERMEIDBAR, Vermeidbar.EINSATZLEITER, "Ein Roboter konnte eine Aktion nicht ausführen"
    ),
    Ursache.AUFTRAG_ABGELEHNT: Bewertung(
        Einstufung.VERMEIDBAR, Vermeidbar.EINSATZLEITER, "Roboter haben den Auftrag mehrfach abgelehnt"
    ),
    # Since phase 7 (guided tasks for people): the load still lies on the dead robot, so a person is still
    # needed. Both are "nötig" by the addendum of docs/kennzahl-eingriffe.md.
    Ursache.KEIN_MENSCH_UEBERNIMMT: Bewertung(
        Einstufung.NOETIG, None, "Alle Menschen haben die Aufgabe abgelehnt oder nicht reagiert"
    ),
    Ursache.BERGUNG_UEBERFAELLIG: Bewertung(
        Einstufung.NOETIG, None, "Ein Mensch hat angenommen, aber nicht rechtzeitig „erledigt“ gemeldet"
    ),
}


def bewerte(ursache: str | None) -> Bewertung:
    """Classification of one report by its cause key; unknown keys are ``ungeklärt``."""
    try:
        return REGEL[Ursache(ursache)] if ursache is not None else _UNGEKLAERT
    except ValueError:
        return _UNGEKLAERT


_UNGEKLAERT = Bewertung(Einstufung.UNGEKLAERT, None, "Ursache ohne festgelegte Einstufung")


def lauf_einstufung(ursachen: Sequence[str | None]) -> str:
    """Classification of a whole run from the cause keys of its reports.

    ``"kein Eingriff"`` without reports, ``"nötig"`` with at least one necessary report, ``"ungeklärt"`` if
    none is necessary but one is unclassified, otherwise ``"vermeidbar"``.
    """
    if not ursachen:
        return "kein Eingriff"
    grades = {bewerte(ursache).einstufung for ursache in ursachen}
    if Einstufung.NOETIG in grades:
        return Einstufung.NOETIG.value
    if Einstufung.UNGEKLAERT in grades:
        return Einstufung.UNGEKLAERT.value
    return Einstufung.VERMEIDBAR.value


def auswertung(laeufe: Iterable[Sequence[str | None]]) -> dict[str, dict[str, int]]:
    """Both key figures over many runs: runs per classification, and reports per classification and cause."""
    runs: Counter[str] = Counter()
    reports: Counter[str] = Counter()
    by_cause: Counter[str] = Counter()
    avoidable_by: Counter[str] = Counter()
    runs_avoidable_by: Counter[str] = Counter()
    for ursachen in laeufe:
        grade = lauf_einstufung(ursachen)
        runs[grade] += 1
        for ursache in ursachen:
            rating = bewerte(ursache)
            reports[rating.einstufung.value] += 1
            by_cause[str(ursache)] += 1
            if rating.wodurch is not None:
                avoidable_by[rating.wodurch.value] += 1
        if grade == Einstufung.VERMEIDBAR.value:
            for reason in sorted({w.value for u in ursachen if (w := bewerte(u).wodurch) is not None}):
                runs_avoidable_by[reason] += 1
    return {
        "laeufe": dict(runs),
        "meldungen": dict(reports),
        "meldungen_nach_ursache": dict(by_cause.most_common()),
        "vermeidbare_meldungen_wodurch": dict(avoidable_by.most_common()),
        "vermeidbare_laeufe_wodurch": dict(runs_avoidable_by.most_common()),
    }
