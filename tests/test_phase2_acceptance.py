"""Phase 2 acceptance: the criteria H2.1 to H2.6 of docs/phasen/phase-2-vorab.md, measured over 100 seeds.

The numbers come from ``tally.experiments.phase2.measure``, the same function the report uses. Since phase 2b
the default map has a second access per bay and orphaned tasks are allocated first; the criteria are the
unchanged ones of phase 2 (the phase-2 state itself is re-measured in test_phase2b_acceptance.py).
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from tally.experiments.phase2 import REASSIGN_WITHIN_S, measure, summarize

_DIGEST_CODE = (
    "from tally.experiments.phase2 import fingerprint\n"
    "from tally.mission import build_mission\n"
    "mission = build_mission({seed})\n"
    "mission.run_until_done()\n"
    "print(len(mission.dispatcher.logbook), fingerprint(mission))"
)


@pytest.fixture(scope="module")
def runs(measured_runs):
    return measured_runs("C")  # the current default: second access per bay, orphaned tasks first


@pytest.fixture(scope="module")
def summary(runs):
    return summarize(runs)


@pytest.mark.timeout(900)
def test_h2_1_every_breakdown_is_detected_in_time(runs, summary):
    assert summary["h2_1"]["failures"] == 100
    assert summary["h2_1"]["detected"] == 100
    for run in runs:
        failure = run["failure"]
        assert failure["happened"]
        delay = failure["detected_at_s"] - failure["at_s"]
        limit = 8.0 if failure["kind"] == "silent" else 1.0
        assert 0.0 <= delay <= limit, (run["seed"], failure)
        assert failure["detected_by"] == ("connection" if failure["kind"] == "silent" else "fatal")
        assert run["false_alarms"] == []
    assert summary["h2_1"]["silent_delay_s"]["n"] > 50
    assert summary["h2_1"]["fatal_delay_s"]["n"] > 10


@pytest.mark.timeout(300)
def test_h2_1_no_false_alarm_in_twenty_runs_without_breakdown():
    for seed in range(20):
        run = measure(seed, with_failure=False)
        assert run["false_alarms"] == []
        assert run["entries"].get("Ausfall", 0) == 0
        assert run["tasks"] == {"erledigt": 9}
        assert run["crates_in_store"] == 8
        assert run["meldungen"] == []


def test_h2_2_no_task_is_left_hanging(runs, summary):
    for run in runs:
        assert run["open_tasks"] == [], run["seed"]
        assert run["idle"], run["seed"]
        assert run["end_s"] < 3600.0
        assert set(run["tasks"]) <= {"erledigt", "blockiert"}
        assert run["tasks"].get("blockiert", 0) <= len(run["meldungen"])  # every blocked task was reported
    h2_2 = summary["h2_2"]
    assert h2_2["reopened_never_ended"] == 0
    assert h2_2["task_reopened"] == h2_2["reopened_then_reassigned"] + h2_2["reopened_then_blocked"]
    assert h2_2["failed_robot_had_a_task"] == h2_2["task_blocked_at_once"] + h2_2["task_reopened"]
    assert h2_2["reopened_then_reassigned"] >= 10  # reassignment really happened in the sample


@pytest.mark.xfail(
    strict=True,
    reason="H2.2, second half, fails as pre-registered: a reopened task is reassigned when a robot becomes "
    "free, which can take longer than 2 s while all capable robots are busy (see phase-2-ergebnis.md; "
    "since phase 2b it is 21 of 22 instead of 10 of 17, still not all)",
)
def test_h2_2_every_reassignment_happens_within_two_seconds(summary):
    h2_2 = summary["h2_2"]
    assert h2_2["reassigned_within_limit"] == h2_2["reopened_then_reassigned"]
    assert h2_2["reassign_delay_s"]["max"] <= REASSIGN_WITHIN_S


def test_h2_3_every_decision_is_in_the_logbook(runs, summary):
    for run in runs:
        assert run["unexplained_messages"] == [], run["seed"]
        assert run["unexplained_task_changes"] == [], run["seed"]
        assert run["decisions_without_reason"] == [], run["seed"]
    assert summary["h2_3"]["dispatcher_messages"] > 1000
    assert summary["h2_3"]["entries"]["Ausfall"] == 100


def test_h2_4_the_reasons_in_the_logbook_are_true(runs, summary):
    h2_4 = summary["h2_4"]
    assert h2_4["allocations"] > 800
    assert h2_4["mismatch_share"] <= 0.01
    # every deviation happened while a breakdown had occurred but could not be known yet
    assert h2_4["mismatches_without_undetected_failure"] == 0
    for run in runs:
        for mismatch in run["allocation_mismatches"]:
            assert mismatch["t"] - run["failure"]["at_s"] <= 8.0
            assert mismatch["t"] <= run["failure"]["detected_at_s"]


@pytest.mark.timeout(300)
def test_h2_5_same_seed_gives_the_same_logbook_and_event_log_in_separate_processes(runs):
    results = set()
    for hash_seed in ("0", "1", "424242"):
        completed = subprocess.run(
            [sys.executable, "-c", _DIGEST_CODE.format(seed=7)],
            check=True,
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONHASHSEED": hash_seed},
        )
        results.add(completed.stdout.strip())
    assert len(results) == 1, results
    assert next(iter(results)).split()[1] == runs[7]["digest"]
    assert len({run["digest"] for run in runs}) > 90  # different seeds give different runs


def test_h2_6_nobody_ever_shares_an_exclusive_node(runs, summary):
    assert summary["h2_6"]["occupancy_violations"] == 0
    assert all(run["occupancy_violations"] == [] for run in runs)
