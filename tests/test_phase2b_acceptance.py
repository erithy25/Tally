"""Phase 2b acceptance: the criteria H2b.0 to H2b.5 of docs/phasen/phase-2b-vorab.md.

Three variants over the same 100 seeds: A (single access per bay, allocation by travel time only: the state
of phase 2), B (single access, orphaned tasks first), C (second access, orphaned tasks first: the default).
"""

from __future__ import annotations

import pytest

from tally.experiments.phase2 import summarize
from tally.experiments.phase2b import cause


def _figures(runs):
    summary = summarize(runs)
    causes: dict[str, int] = {}
    for run in runs:
        for grund in run["meldungen"]:
            causes[cause(grund)] = causes.get(cause(grund), 0) + 1
    delays = sorted(
        run["orphan"]["reassign_delay_s"]
        for run in runs
        if run["orphan"] is not None and run["orphan"]["reassign_delay_s"] is not None
    )
    return {
        "runs_with_meldung": sum(1 for run in runs if run["meldungen"]),
        "meldungen": sum(len(run["meldungen"]) for run in runs),
        "no_way": sum(count for kind, count in causes.items() if kind.startswith("kein freier Weg")),
        "causes": causes,
        "neuvergaben": summary["h2_3"]["entries"].get("Neuvergabe", 0),
        "crates_mean": summary["descriptive"]["crates_in_store_mean"],
        "delays": delays,
        "summary": summary,
    }


@pytest.fixture(scope="module")
def a(measured_runs):
    return _figures(measured_runs("A"))


@pytest.fixture(scope="module")
def b(measured_runs):
    return _figures(measured_runs("B"))


@pytest.fixture(scope="module")
def c(measured_runs):
    return _figures(measured_runs("C"))


@pytest.mark.timeout(900)
def test_h2b_0_variant_a_reproduces_the_phase_2_report_exactly(a):
    assert a["runs_with_meldung"] == 62
    assert a["meldungen"] == 109
    assert a["neuvergaben"] == 17
    assert a["crates_mean"] == pytest.approx(7.18)
    assert a["no_way"] == 41
    assert max(a["delays"]) == pytest.approx(188.812, abs=0.001)
    assert sum(1 for delay in a["delays"] if delay <= 2.0) == 10


@pytest.mark.timeout(900)
def test_h2b_1_second_access_lowers_the_runs_needing_a_person_only_a_little(a, c):
    assert 52 <= c["runs_with_meldung"] <= 58
    assert c["runs_with_meldung"] < a["runs_with_meldung"]


def test_h2b_2_reports_to_people_drop_and_no_free_way_all_but_disappears(a, c):
    assert c["meldungen"] <= 75
    assert c["no_way"] <= 8
    # what is left are the causes a map cannot remove
    assert set(c["causes"]) <= {
        "Ladung liegt auf dem ausgefallenen Roboter",
        "einziger Kontroll-Roboter ausgefallen",
        "Abholort durch den ausgefallenen Roboter selbst gesperrt",
    }
    for kind in ("Ladung liegt auf dem ausgefallenen Roboter", "einziger Kontroll-Roboter ausgefallen"):
        assert c["causes"][kind] == a["causes"][kind]  # untouched by the map, as analysed beforehand


def test_h2b_3_more_crates_arrive(a, c):
    assert c["crates_mean"] >= 7.50
    assert c["crates_mean"] > a["crates_mean"]


@pytest.mark.timeout(900)
def test_h2b_4_orphans_first_shortens_the_longest_wait_but_does_not_make_every_reassignment_instant(a, b):
    assert max(b["delays"]) < 150.0
    assert max(b["delays"]) < max(a["delays"])
    assert len(b["delays"]) == len(a["delays"])  # the same tasks were reassigned, only sooner
    assert sum(1 for delay in b["delays"] if delay <= 2.0) < len(b["delays"])
    assert (
        b["runs_with_meldung"] == a["runs_with_meldung"]
    )  # the allocation rule does not change who needs help


def test_h2b_5_safety_and_reliability_hold_on_the_new_map(c, measured_runs):
    summary = c["summary"]
    assert summary["h2_6"]["occupancy_violations"] == 0
    assert summary["h2_2"]["runs_with_all_tasks_ended"] == 100
    assert summary["h2_2"]["runs_idle_at_end"] == 100
    assert summary["h2_2"]["reopened_never_ended"] == 0
    assert summary["h2_1"]["detected"] == 100
    assert summary["h2_1"]["false_alarms"] == 0
    assert summary["h2_3"]["unexplained_messages"] == 0
    assert summary["h2_4"]["mismatch_share"] <= 0.01
    assert max(run["end_s"] for run in measured_runs("C")) < 3600.0
