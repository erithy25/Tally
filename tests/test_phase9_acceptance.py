"""Phase 9 acceptance: the criteria H9.0 to H9.6 of docs/phasen/phase-9-vorab.md, over 100 seeds.

A robot that breaks down inside a pick-up bay blocks the crates still standing there. Since phase 9 a person
carries each of them into the neighbouring bay, and a robot takes it from there. Two set-ups ("C" and
"ABNAHME"), each measured without the relocation (the state after phase 8) and with it.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tally.experiments.phase9 import GESPERRT, figures, measure_phase9

AUFBAU = ("C", "ABNAHME")
VORHER_FINGERPRINTS = json.loads(
    (Path(__file__).parent / "data" / "phase9_stand_phase8_fingerabdruecke.json").read_text(encoding="utf-8")
)
SATZ = re.compile(
    r"^(?P<mensch>Mira|Jonas): Geh zu (?P<ort>H2-[ABC]), nimm (?P<kiste>K\d) aus dem Stellplatz, "
    r"bring sie nach (?P<ziel>H2-[ABC]) \(Halle 2\)\.$"
)
_DIGEST_CODE = (
    "from tally.experiments.phase9 import measure_phase9\n"
    "run = measure_phase9({seed}, 'C')\n"
    "print(run['end_s'], run['digest'])"
)


@pytest.fixture(scope="module")
def vorher(measured_runs):
    return {name: measured_runs(f"P7-{name}") for name in AUFBAU}


@pytest.fixture(scope="module")
def runs(measured_runs):
    return {name: measured_runs(f"P9-{name}") for name in AUFBAU}


@pytest.fixture(scope="module")
def zahlen(runs):
    return {name: figures(runs[name]) for name in AUFBAU}


@pytest.fixture(scope="module")
def geht_nicht(zahlen):
    seeds = zahlen["C"]["seeds_with_relocation"]
    return {
        verhalten: figures([measure_phase9(seed, "C", verhalten=verhalten) for seed in seeds])
        for verhalten in ("erster_lehnt_ab", "alle_lehnen_ab")
    }


# --------------------------------------------------------------------------------------------- H9.0
@pytest.mark.timeout(900)
@pytest.mark.parametrize("aufbau", AUFBAU)
def test_h9_0_without_the_relocation_every_run_is_bit_for_bit_the_run_after_phase_8(vorher, aufbau):
    assert VORHER_FINGERPRINTS["commit"] == "c02c570"
    assert [run["digest"] for run in vorher[aufbau]] == VORHER_FINGERPRINTS[aufbau]


# --------------------------------------------------------------------------------------------- H9.1
@pytest.mark.timeout(900)
@pytest.mark.parametrize("aufbau", AUFBAU)
def test_h9_1_every_report_of_a_blocked_pickup_bay_becomes_a_guided_task(vorher, runs, zahlen, aufbau):
    reported = {run["seed"]: run["meldung_ursachen"].count(GESPERRT) for run in vorher[aufbau]}
    reported = {seed: count for seed, count in reported.items() if count}
    assert (len(reported), sum(reported.values())) == (7, 15)
    assert zahlen[aufbau]["seeds_with_relocation"] == sorted(reported)  # exactly the same runs
    assert zahlen[aufbau]["relocations"] == 15
    assert zahlen[aufbau]["bare_reports_blocked_pickup"] == 0
    for run in runs[aufbau]:
        tasks = [a for a in run["mensch_aufgaben"] if a["art"] == "umlagern"]
        assert len(tasks) == reported.get(run["seed"], 0), run["seed"]  # one task per crate
        for aufgabe in tasks:
            match = SATZ.match(aufgabe["anleitung"])
            assert match, (run["seed"], aufgabe["anleitung"])  # person, pick-up bay, crate, target bay
            assert (match["ort"], match["kiste"], match["ziel"]) == (
                aufgabe["ort"],
                aufgabe["kiste"],
                aufgabe["ziel"],
            )
            assert aufgabe["ort"] != aufgabe["ziel"]
            assert aufgabe["ursache"] == GESPERRT


# --------------------------------------------------------------------------------------------- H9.2
@pytest.mark.parametrize("aufbau", AUFBAU)
def test_h9_2_all_eight_crates_arrive_in_every_one_of_the_hundred_runs(vorher, runs, zahlen, aufbau):
    assert sum(run["crates_in_store"] for run in vorher[aufbau]) == 785
    assert zahlen[aufbau]["crates_in_store_sum"] == 800
    assert zahlen[aufbau]["runs_with_all_8_crates"] == 100
    assert zahlen[aufbau]["crates_in_store_mean"] == pytest.approx(8.0)
    assert zahlen[aufbau]["arrived_in_store"] == 15
    assert zahlen[aufbau]["not_arrived"] == []
    for run in runs[aufbau]:
        assert run["crates_in_store"] == 8, run["seed"]
    if aufbau == "ABNAHME":
        assert zahlen[aufbau]["blocked_tasks"] == 0  # no task ends as "blockiert" any more
    else:  # set-up C has a single inspector: losing it still blocks the final check (22 runs, test set-up)
        assert zahlen[aufbau]["blocked_tasks"] == 22
        assert zahlen[aufbau]["meldungen"]["meldungen_nach_ursache"] == {"keine_faehigkeit": 22}


# --------------------------------------------------------------------------------------------- H9.3
@pytest.mark.parametrize("aufbau", AUFBAU)
def test_h9_3_a_person_has_the_crate_in_the_neighbouring_bay_within_minutes(zahlen, aufbau):
    nachbar = zahlen[aufbau]["time_to_neighbour_bay_s"]
    assert nachbar["n"] == 15
    assert nachbar["median"] <= 180.0
    assert nachbar["max"] <= 360.0


def test_h9_3_in_set_up_c_the_crate_is_in_the_store_within_the_limits(zahlen):
    lager = zahlen["C"]["time_to_store_s"]
    assert lager["n"] == 15
    assert lager["median"] <= 420.0
    assert lager["max"] <= 900.0


@pytest.mark.xfail(
    strict=True,
    reason="H9.3 fails as pre-registered in the acceptance set-up: from detection to the crate in the store "
    "the median is 468 s, the limit was 420 s (the longest, 686 s, is within its limit of 900 s). With one of "
    "three transporters dead, a relocated crate waits longer for a free robot than predicted (see "
    "phase-9-ergebnis.md)",
)
def test_h9_3_in_the_acceptance_set_up_the_crate_is_in_the_store_within_the_limits(zahlen):
    lager = zahlen["ABNAHME"]["time_to_store_s"]
    assert lager["median"] <= 420.0
    assert lager["max"] <= 900.0


def test_h9_3_what_was_measured_in_the_acceptance_set_up(zahlen):
    """Not a criterion: pins the measured values, so that a change does not go unnoticed."""
    lager = zahlen["ABNAHME"]["time_to_store_s"]
    assert lager["n"] == 15
    assert lager["median"] == pytest.approx(467.9, abs=0.1)
    assert lager["max"] == pytest.approx(685.5, abs=0.1)
    assert lager["max"] <= 900.0  # this half of the criterion holds


# --------------------------------------------------------------------------------------------- H9.4
@pytest.mark.parametrize("aufbau", AUFBAU)
def test_h9_4_each_task_goes_to_the_truly_nearest_free_person(runs, zahlen, aufbau):
    assert zahlen[aufbau]["allocations_to_people"] == 15 + 29
    assert zahlen[aufbau]["allocation_mismatches"] == []
    for run in runs[aufbau]:
        assert run["decisions_without_reason"] == [], run["seed"]


# --------------------------------------------------------------------------------------------- H9.5
@pytest.mark.parametrize("aufbau", AUFBAU)
def test_h9_5_safety_reliability_and_the_key_figure_stay_as_they_were(vorher, runs, zahlen, aufbau):
    assert zahlen[aufbau]["occupancy_violations"] == 0
    assert zahlen[aufbau]["runs_with_all_tasks_ended"] == 100
    assert zahlen[aufbau]["runs_idle_at_end"] == 100
    assert zahlen[aufbau]["unexplained"] == 0
    assert (zahlen[aufbau]["detected"], zahlen[aufbau]["false_alarms"]) == (100, 0)
    assert max(run["end_s"] for run in runs[aufbau]) < 3600.0
    # carrying a crate out of a blocked bay stays an intervention: the key figure per run does not move
    expected = {
        "C": {"nötig": 29, "vermeidbar": 26, "kein Eingriff": 45},
        "ABNAHME": {"nötig": 29, "vermeidbar": 4, "kein Eingriff": 67},
    }[aufbau]
    assert zahlen[aufbau]["eingriffe"]["laeufe"] == expected
    for before, after in zip(vorher[aufbau], runs[aufbau], strict=True):
        assert before["eingriff"] == after["eingriff"], before["seed"]
        assert before["failure"] == after["failure"], before["seed"]
    assert "ungeklärt" not in zahlen[aufbau]["eingriffe"]["meldungen"]
    # the 29 recoveries of phase 7 are all still solved
    assert (zahlen[aufbau]["recoveries"], zahlen[aufbau]["recoveries_solved"]) == (29, 29)
    # only the runs with a blocked bay differ from the state after phase 8
    changed = sorted(
        run["seed"] for run in runs[aufbau] if run["digest"] != VORHER_FINGERPRINTS[aufbau][run["seed"]]
    )
    assert changed == zahlen[aufbau]["seeds_with_relocation"]


@pytest.mark.timeout(300)
def test_h9_5_same_seed_same_fingerprint_in_three_separate_processes(runs, zahlen):
    seed = zahlen["C"]["seeds_with_relocation"][0]
    results = set()
    for hash_seed in ("0", "7", "99999"):
        completed = subprocess.run(
            [sys.executable, "-c", _DIGEST_CODE.format(seed=seed)],
            check=True,
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONHASHSEED": hash_seed},
        )
        results.add(completed.stdout.strip())
    assert len(results) == 1, results
    assert next(iter(results)) == f"{runs['C'][seed]['end_s']} {runs['C'][seed]['digest']}"


# --------------------------------------------------------------------------------------------- H9.6
@pytest.mark.timeout(600)
def test_h9_6a_if_the_first_person_says_geht_nicht_all_crates_still_arrive(geht_nicht):
    zahlen = geht_nicht["erster_lehnt_ab"]
    assert zahlen["runs"] == 7
    assert zahlen["relocations"] == 15
    assert zahlen["offer_results"] == {"geht nicht": 15, "angenommen": 15}
    assert zahlen["arrived_in_store"] == 15
    assert zahlen["crates_in_store_sum"] == 56
    assert zahlen["bare_reports_blocked_pickup"] == 0
    assert zahlen["unexplained"] == 0


def test_h9_6b_if_both_say_geht_nicht_the_control_room_is_told_and_no_run_hangs(geht_nicht):
    zahlen = geht_nicht["alle_lehnen_ab"]
    assert zahlen["relocated"] == 0
    assert zahlen["bare_reports_blocked_pickup"] == 15  # reported to the control room, with the same cause
    assert {left["final"] for left in zahlen["not_arrived"]} == {"blockiert"}
    assert zahlen["runs_with_all_tasks_ended"] == 7
    assert zahlen["runs_idle_at_end"] == 7
    assert zahlen["unexplained"] == 0
    assert "ungeklärt" not in zahlen["eingriffe"]["meldungen"]
