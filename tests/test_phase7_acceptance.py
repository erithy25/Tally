"""Phase 7 acceptance: the criteria H7.0 to H7.6 of docs/phasen/phase-7-vorab.md, over 100 seeds.

Two set-ups, the same 100 seeds as phases 2b and 5: "C" (phase 2b, variant C) and "ABNAHME" (phase 5). Each
is measured without tasks for people (the MVP) and with them. H7.7 (the screen) is tested in
test_leitstand_menschen.py and, in a real browser, in test_bildschirm.py.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tally.experiments.phase7 import LADUNG, figures, measure_phase7

AUFBAU = ("C", "ABNAHME")
MVP_FINGERPRINTS = json.loads(
    (Path(__file__).parent / "data" / "phase7_mvp_fingerabdruecke.json").read_text(encoding="utf-8")
)
SATZ = re.compile(
    r"^(?P<mensch>Mira|Jonas): Geh (?:zu|zum Fahrweg bei) (?P<ort>[A-Z][A-Z0-9]*-?[A-Z0-9]*), "
    r"nimm (?P<kiste>K\d) von (?P<roboter>(?:Atlas|Mule) \d), bring sie nach (?P<ziel>L-[ABC]) \(Lager\)\.$"
)
_DIGEST_CODE = (
    "from tally.experiments.phase7 import measure_phase7\n"
    "run = measure_phase7({seed}, 'C')\n"
    "print(run['end_s'], run['digest'])"
)


@pytest.fixture(scope="module")
def mvp(measured_runs):
    return {name: measured_runs(name) for name in AUFBAU}


@pytest.fixture(scope="module")
def runs(measured_runs):
    return {name: measured_runs(f"P7-{name}") for name in AUFBAU}


@pytest.fixture(scope="module")
def zahlen(runs):
    return {name: figures(runs[name]) for name in AUFBAU}


@pytest.fixture(scope="module")
def geht_nicht(zahlen):
    """Set-up C again over the seeds in which a person got a task, with people who say "geht nicht"."""
    seeds = zahlen["C"]["seeds_with_task_for_a_person"]
    return {
        verhalten: figures([measure_phase7(seed, "C", verhalten=verhalten) for seed in seeds])
        for verhalten in ("erster_lehnt_ab", "alle_lehnen_ab")
    }


# --------------------------------------------------------------------------------------------- H7.0
@pytest.mark.timeout(900)
@pytest.mark.parametrize("aufbau", AUFBAU)
def test_h7_0_without_tasks_for_people_every_run_is_bit_for_bit_the_run_of_the_mvp(mvp, aufbau):
    assert MVP_FINGERPRINTS["commit"] == "7880b28"
    assert len(MVP_FINGERPRINTS[aufbau]) == 100
    assert [run["digest"] for run in mvp[aufbau]] == MVP_FINGERPRINTS[aufbau]


# --------------------------------------------------------------------------------------------- H7.1
@pytest.mark.timeout(900)
@pytest.mark.parametrize("aufbau", AUFBAU)
def test_h7_1_every_necessary_report_becomes_one_guided_task_for_a_person(mvp, runs, zahlen, aufbau):
    reported_before = sorted(run["seed"] for run in mvp[aufbau] if LADUNG in run["meldung_ursachen"])
    assert len(reported_before) == 29
    assert zahlen[aufbau]["seeds_with_task_for_a_person"] == reported_before  # exactly the same runs
    assert zahlen[aufbau]["tasks_for_people"] == 29
    assert zahlen[aufbau]["bare_reports_load_on_dead_robot"] == 0
    for run in runs[aufbau]:
        assert len(run["mensch_aufgaben"]) <= 1
        for aufgabe in run["mensch_aufgaben"]:
            match = SATZ.match(aufgabe["anleitung"])
            assert match, (run["seed"], aufgabe["anleitung"])  # person, place, crate, robot and bay
            assert match["kiste"] == aufgabe["kiste"]
            assert match["ziel"] == aufgabe["ziel"]
            assert match["roboter"].lower().replace(" ", "-") == aufgabe["roboter"]
            assert {"Mira": "m1", "Jonas": "m2"}[match["mensch"]] == aufgabe["mensch"]
            assert aufgabe["ursache"] == LADUNG


# --------------------------------------------------------------------------------------------- H7.2
@pytest.mark.parametrize("aufbau", AUFBAU)
def test_h7_2_all_29_are_solved_and_the_crates_really_arrive(mvp, runs, zahlen, aufbau):
    assert zahlen[aufbau]["solved"] == 29
    assert zahlen[aufbau]["unsolved"] == []
    for run in runs[aufbau]:
        for aufgabe in run["mensch_aufgaben"]:
            assert aufgabe["final"] == "erledigt", run["seed"]
            assert aufgabe["zone_truth"] == "Lager", run["seed"]  # where the crate is in the simulation
    assert zahlen[aufbau]["crates_in_store_mean"] >= 7.80
    assert zahlen[aufbau]["runs_with_all_8_crates"] >= 90
    # the prediction was exact: every one of the 29 crates that stayed on a robot now arrives
    assert zahlen[aufbau]["crates_in_store_mean"] == pytest.approx(7.85)
    assert zahlen[aufbau]["runs_with_all_8_crates"] == 93
    assert sum(run["crates_in_store"] for run in mvp[aufbau]) == 756


# --------------------------------------------------------------------------------------------- H7.3
@pytest.mark.parametrize("aufbau", AUFBAU)
def test_h7_3_a_solution_takes_minutes_from_detection_to_the_crate_in_the_store(zahlen, aufbau):
    zeit = zahlen[aufbau]["time_to_solution_s"]
    assert zeit["n"] == 29
    assert zeit["median"] <= 180.0
    assert zeit["max"] <= 420.0


# --------------------------------------------------------------------------------------------- H7.4
@pytest.mark.parametrize("aufbau", AUFBAU)
def test_h7_4_the_task_goes_to_the_truly_nearest_free_person_and_the_logbook_says_why(runs, zahlen, aufbau):
    assert zahlen[aufbau]["allocations_to_people"] == 29
    assert zahlen[aufbau]["allocation_mismatches"] == []  # recomputed from the simulation's true positions
    for run in runs[aufbau]:
        assert run["decisions_without_reason"] == [], run["seed"]
        for check in run["mensch_zuteilungen"]:
            assert check["truth"][check["chosen"]] is not None
    # not a criterion, a guard: the distance written into the logbook is the true one, within what a
    # position reported once a second allows
    assert zahlen[aufbau]["logged_distance_error_m_max"] <= 3.0


# --------------------------------------------------------------------------------------------- H7.5
@pytest.mark.timeout(900)
def test_h7_5a_if_the_first_person_says_geht_nicht_the_other_one_solves_it(geht_nicht):
    zahlen = geht_nicht["erster_lehnt_ab"]
    assert zahlen["runs"] == 29
    assert zahlen["offers"] == 58
    assert zahlen["offer_results"] == {"geht nicht": 29, "angenommen": 29}
    assert zahlen["solved"] == 29
    assert zahlen["allocation_mismatches"] == []
    assert zahlen["unexplained"] == 0
    assert zahlen["meldungen"]["meldungen_nach_ursache"].get("kein_mensch_uebernimmt", 0) == 0


def test_h7_5b_if_both_say_geht_nicht_the_control_room_is_told_and_no_run_hangs(geht_nicht):
    zahlen = geht_nicht["alle_lehnen_ab"]
    assert zahlen["offer_results"] == {"geht nicht": 58}
    assert zahlen["solved"] == 0
    assert zahlen["meldungen"]["meldungen_nach_ursache"]["kein_mensch_uebernimmt"] == 29
    assert {unsolved["final"] for unsolved in zahlen["unsolved"]} == {"blockiert"}
    assert zahlen["runs_with_all_tasks_ended"] == 29
    assert zahlen["runs_idle_at_end"] == 29
    assert zahlen["unexplained"] == 0
    assert zahlen["eingriffe"]["laeufe"] == {"nötig": 29}  # still necessary, and not unclassified


# --------------------------------------------------------------------------------------------- H7.6
@pytest.mark.parametrize("aufbau", AUFBAU)
def test_h7_6_safety_reliability_and_the_key_figure_stay_as_they_were(mvp, runs, zahlen, aufbau):
    assert zahlen[aufbau]["occupancy_violations"] == 0
    assert zahlen[aufbau]["runs_with_all_tasks_ended"] == 100
    assert zahlen[aufbau]["runs_idle_at_end"] == 100
    assert zahlen[aufbau]["unexplained"] == 0  # orders, instant actions and the messages to people
    assert (zahlen[aufbau]["detected"], zahlen[aufbau]["false_alarms"]) == (100, 0)
    assert max(run["end_s"] for run in runs[aufbau]) < 3600.0
    # a guided task stays an intervention: the key figure of docs/kennzahl-eingriffe.md does not move
    expected = {
        "C": {"nötig": 29, "vermeidbar": 26, "kein Eingriff": 45},
        "ABNAHME": {"nötig": 29, "vermeidbar": 4, "kein Eingriff": 67},
    }[aufbau]
    assert zahlen[aufbau]["eingriffe"]["laeufe"] == expected
    for before, after in zip(mvp[aufbau], runs[aufbau], strict=True):
        assert before["eingriff"] == after["eingriff"], before["seed"]
        assert before["failure"] == after["failure"], before["seed"]  # the same breakdown, detected alike
    assert "ungeklärt" not in zahlen[aufbau]["eingriffe"]["meldungen"]
    # what is left as a bare report is avoidable, none of it necessary
    assert LADUNG not in zahlen[aufbau]["meldungen"]["meldungen_nach_ursache"]
    assert "nötig" not in zahlen[aufbau]["meldungen"]["meldungen"]


@pytest.mark.timeout(300)
def test_h7_6_same_seed_same_fingerprint_in_three_separate_processes(runs, zahlen):
    seed = zahlen["C"]["seeds_with_task_for_a_person"][0]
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
    # with a task for a person the run is a different one than the MVP's, without one it is the same
    changed = sum(1 for run in runs["C"] if run["digest"] != MVP_FINGERPRINTS["C"][run["seed"]])
    assert changed == 29
