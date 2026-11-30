"""Phase 9b acceptance: the criteria H9b.0 to H9b.4 of docs/phasen/phase-9b-vorab.md, over 100 seeds.

Phase 9 missed one limit: in the acceptance set-up a relocated crate stood in the store after a median of
468 s, the limit was 420 s. Phase 9b gives relocated crates priority when a robot becomes free. The criterion
of phase 9 stays as it was (and stays failed, see test_phase9_acceptance.py); this is a new one for the new
rule, with the same limits.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tally.dispatch.logbook import EntryKind
from tally.experiments.phase2 import summarize
from tally.experiments.phase9 import figures
from tally.mission import build_mission
from tally.scenario import ACCEPTANCE_FLEET

AUFBAU = ("C", "ABNAHME")
NACH_PHASE_9 = json.loads(
    (Path(__file__).parent / "data" / "phase10_stand_phase9_fingerabdruecke.json").read_text(encoding="utf-8")
)


@pytest.fixture(scope="module")
def vorher(measured_runs):
    return {name: measured_runs(f"P9-{name}") for name in AUFBAU}


@pytest.fixture(scope="module")
def runs(measured_runs):
    return {name: measured_runs(f"P9B-{name}") for name in AUFBAU}


@pytest.fixture(scope="module")
def zahlen(runs):
    return {name: figures(runs[name]) for name in AUFBAU}


@pytest.mark.timeout(900)
@pytest.mark.parametrize("aufbau", AUFBAU)
def test_h9b_0_without_the_priority_every_run_is_bit_for_bit_the_run_after_phase_9(vorher, aufbau):
    assert [run["digest"] for run in vorher[aufbau]] == NACH_PHASE_9[aufbau]


@pytest.mark.timeout(900)
@pytest.mark.parametrize("aufbau", AUFBAU)
def test_h9b_1_with_priority_a_relocated_crate_is_in_the_store_within_the_limits_of_h9_3(zahlen, aufbau):
    lager = zahlen[aufbau]["time_to_store_s"]
    assert lager["n"] == 15
    assert lager["median"] <= 420.0  # in the acceptance set-up phase 9 measured 468 s
    assert lager["max"] <= 900.0


def test_h9b_1_what_was_measured(vorher, zahlen):
    """Not a criterion: pins the measured medians, so that a change does not go unnoticed."""
    before = figures(vorher["ABNAHME"])["time_to_store_s"]["median"]
    assert before == pytest.approx(467.9, abs=0.1)
    assert zahlen["ABNAHME"]["time_to_store_s"]["median"] == pytest.approx(352.5, abs=0.1)
    assert zahlen["C"]["time_to_store_s"]["median"] == pytest.approx(370.7, abs=0.1)


@pytest.mark.parametrize("aufbau", AUFBAU)
def test_h9b_2_nothing_is_lost(zahlen, aufbau):
    figures_now = zahlen[aufbau]
    assert figures_now["runs_with_all_8_crates"] == 100
    assert figures_now["crates_in_store_sum"] == 800
    assert figures_now["arrived_in_store"] == 15
    assert figures_now["occupancy_violations"] == 0
    assert figures_now["runs_with_all_tasks_ended"] == 100
    assert figures_now["runs_idle_at_end"] == 100
    assert figures_now["unexplained"] == 0
    assert (figures_now["recoveries"], figures_now["recoveries_solved"]) == (29, 29)
    assert figures_now["allocation_mismatches"] == []
    nachbar = figures_now["time_to_neighbour_bay_s"]
    assert nachbar["median"] <= 180.0
    assert nachbar["max"] <= 360.0


@pytest.mark.parametrize("aufbau", AUFBAU)
def test_h9b_3_priority_moves_work_it_does_not_create_any(vorher, runs, zahlen, aufbau):
    before = figures(vorher[aufbau])["end_s_of_runs_with_relocation"]["median"]
    after = zahlen[aufbau]["end_s_of_runs_with_relocation"]["median"]
    assert after <= before + 30.0
    changed = sorted(
        a["seed"] for a, b in zip(runs[aufbau], vorher[aufbau], strict=True) if a["digest"] != b["digest"]
    )
    assert changed == zahlen[aufbau]["seeds_with_relocation"]  # only the runs with a blocked bay differ
    assert len(changed) == 7


@pytest.mark.parametrize("aufbau", AUFBAU)
def test_h9b_4_the_reasons_in_the_logbook_are_still_true(runs, aufbau):
    assert summarize(runs[aufbau])["h2_4"]["mismatch_share"] <= 0.01
    for run in runs[aufbau]:
        assert run["decisions_without_reason"] == [], run["seed"]


def test_h9b_4_every_allocation_of_a_relocated_crate_names_the_priority_as_its_reason():
    mission = build_mission(25, fleet=ACCEPTANCE_FLEET)  # Atlas 2 dies in H2-A; K1, K2, K3 are carried out
    mission.run_until_done()
    dispatcher = mission.dispatcher
    relocated = {"T1", "T2", "T3"}
    allocations = [
        entry
        for entry in dispatcher.logbook.of_kind(EntryKind.ZUTEILUNG, EntryKind.NEUVERGABE)
        if entry.task in relocated and entry.t > 60.0  # after the breakdown at 27 s and the relocation
    ]
    assert {entry.task for entry in allocations} == relocated
    for entry in allocations:
        assert entry.grund.startswith("umgelagerte Kisten Vorrang haben und "), entry.satz
    others = [
        entry
        for entry in dispatcher.logbook.of_kind(EntryKind.ZUTEILUNG)
        if entry.task not in relocated and entry.task is not None
    ]
    assert others
    assert not any("umgelagerte Kisten" in entry.grund for entry in others)
    # with the rule switched off nobody is given priority for it (the behaviour of phase 9)
    ohne = build_mission(25, fleet=ACCEPTANCE_FLEET, prefer_relocated=False)
    ohne.run_until_done()
    assert not any("umgelagerte Kisten" in entry.satz for entry in ohne.dispatcher.logbook)
