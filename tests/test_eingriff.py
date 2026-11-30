"""The rule of docs/kennzahl-eingriffe.md: necessary or avoidable, per report and per run."""

from __future__ import annotations

from tally.dispatch.eingriff import (
    REGEL,
    Einstufung,
    Ursache,
    Vermeidbar,
    auswertung,
    bewerte,
    lauf_einstufung,
)


def test_every_cause_key_is_classified_and_only_load_on_a_dead_robot_is_necessary():
    assert set(REGEL) == set(Ursache)
    necessary = [key for key, rating in REGEL.items() if rating.einstufung is Einstufung.NOETIG]
    # the two keys added with phase 7 (addendum of docs/kennzahl-eingriffe.md) describe the same physical
    # state: the load still lies on the dead robot, and no person has fetched it
    assert necessary == [
        Ursache.LADUNG_AUF_AUSGEFALLENEM_ROBOTER,
        Ursache.KEIN_MENSCH_UEBERNIMMT,
        Ursache.BERGUNG_UEBERFAELLIG,
    ]
    for key, rating in REGEL.items():
        assert (rating.wodurch is None) == (rating.einstufung is Einstufung.NOETIG), key
    assert bewerte("keine_faehigkeit").wodurch is Vermeidbar.TESTAUFBAU
    assert bewerte("abholort_gesperrt").wodurch is Vermeidbar.ANLAGE
    assert bewerte("kein_weg").wodurch is Vermeidbar.ANLAGE
    assert bewerte("aktion_fehlgeschlagen").wodurch is Vermeidbar.EINSATZLEITER


def test_unknown_or_missing_cause_keys_are_unclassified_not_silently_avoidable():
    assert bewerte("etwas_neues").einstufung is Einstufung.UNGEKLAERT
    assert bewerte(None).einstufung is Einstufung.UNGEKLAERT
    assert lauf_einstufung(["kein_weg", "etwas_neues"]) == "ungeklärt"
    assert lauf_einstufung(["ladung_auf_ausgefallenem_roboter", "etwas_neues"]) == "nötig"


def test_a_run_counts_as_necessary_as_soon_as_one_report_is():
    assert lauf_einstufung([]) == "kein Eingriff"
    assert lauf_einstufung(["keine_faehigkeit"]) == "vermeidbar"
    assert lauf_einstufung(["abholort_gesperrt", "kein_weg"]) == "vermeidbar"
    assert lauf_einstufung(["abholort_gesperrt", "ladung_auf_ausgefallenem_roboter"]) == "nötig"


def test_summary_over_runs_counts_runs_and_reports_separately():
    summary = auswertung(
        [
            [],
            ["ladung_auf_ausgefallenem_roboter"],
            ["ladung_auf_ausgefallenem_roboter", "abholort_gesperrt"],
            ["keine_faehigkeit"],
            ["abholort_gesperrt", "abholort_gesperrt", "kein_weg"],
        ]
    )
    assert summary["laeufe"] == {"kein Eingriff": 1, "nötig": 2, "vermeidbar": 2}
    assert summary["meldungen"] == {"nötig": 2, "vermeidbar": 5}
    assert summary["meldungen_nach_ursache"]["abholort_gesperrt"] == 3
    assert summary["vermeidbare_meldungen_wodurch"] == {"Anlage": 4, "Testaufbau": 1}
    assert summary["vermeidbare_laeufe_wodurch"] == {"Testaufbau": 1, "Anlage": 1}
