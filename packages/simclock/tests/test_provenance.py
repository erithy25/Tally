"""simclock is Kortyn's clock, unchanged: checked against a stored fingerprint and, if available, a checkout.

The fingerprint (``data/kortyn_fingerprint.json``) was computed from the Kortyn original with
``python -m simclock.provenance write``. Set ``KORTYN_PATH`` to a Kortyn checkout to compare live as well.
"""

from __future__ import annotations

import itertools
import json
import os
from pathlib import Path
from typing import Any

import pytest

from simclock import provenance

FIXTURE = Path(__file__).parent / "data" / "kortyn_fingerprint.json"


@pytest.fixture(scope="module")
def fingerprint() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return data


def test_fingerprint_covers_every_taken_over_definition(fingerprint):
    assert fingerprint["version"] == provenance.FIXTURE_VERSION
    assert fingerprint["kortyn_commit"] == "a35cf7d7916eaa5216308f89a81f34907259106a"
    assert fingerprint["kortyn_file"] == provenance.KORTYN_FILE
    assert set(fingerprint["symbols"]) == set(provenance.all_symbols())
    assert fingerprint["scenario_count"] == provenance.SCENARIO_COUNT == len(fingerprint["scenario_digests"])


@pytest.mark.parametrize("name", provenance.all_symbols())
def test_definition_is_character_identical_with_kortyn(fingerprint, name):
    assert provenance.segment_digest(provenance.package_segments()[name]) == fingerprint["symbols"][name]


def test_scenario_logs_are_bit_identical_with_kortyn(fingerprint):
    api = provenance.package_api()
    assert provenance.run_scenario(api, 0) == fingerprint["sample_log_seed_0"]
    assert provenance.scenario_digests(api) == fingerprint["scenario_digests"]


def test_scenarios_exercise_ties_processes_signals_and_slices(fingerprint):
    # Guards the comparison itself: a scenario set that never hit ties or signals would prove nothing.
    api = provenance.package_api()
    logs = [provenance.run_scenario(api, seed) for seed in range(provenance.SCENARIO_COUNT)]
    text = "\n".join(line for log in logs for line in log)
    for marker in (
        "triggers s",
        "got '",
        "woke at step",
        "slice until",
        "rejected past event",
        ".eps",
        "draws",
    ):
        assert marker in text, marker
    tied = 0
    for log in logs:
        times = [line.split(" ", 1)[0] for line in log]
        tied += sum(1 for a, b in itertools.pairwise(times) if a == b)
    assert tied > 1000
    assert len(set(fingerprint["scenario_digests"])) == provenance.SCENARIO_COUNT


def test_extract_segments_reports_missing_and_duplicate_definitions():
    source = "A = 1\n\n\n@decorator\nclass B:\n    x = 1\n\n\ndef c() -> None:\n    pass\n"
    segments = provenance.extract_segments(source, ("c", "B", "A"))
    assert list(segments) == ["c", "B", "A"]
    assert segments["B"] == "@decorator\nclass B:\n    x = 1"
    assert segments["A"] == "A = 1"
    with pytest.raises(provenance.ProvenanceError, match="not found: D"):
        provenance.extract_segments(source, ("A", "D"))
    with pytest.raises(provenance.ProvenanceError, match="more than once"):
        provenance.extract_segments("A = 1\nA = 2\n", ("A",))


def test_a_changed_definition_is_detected():
    package = provenance.package_segments()
    tampered = dict(package)
    tampered["Simulation"] = tampered["Simulation"].replace("heapq.heappop", "heapq.heappop ")
    problems = provenance.compare_text(package, tampered)
    assert len(problems) == 1
    assert "simclock:Simulation" in problems[0]


def test_a_changed_event_order_is_detected():
    # A clock that runs ties in reverse priority must fail the behavioural comparison.
    segments = provenance.package_segments()
    reordered = dict(segments)
    reordered["Simulation"] = reordered["Simulation"].replace(
        "(time, int(priority), next(self._sequence), callback)",
        "(time, -int(priority), next(self._sequence), callback)",
    )
    assert reordered["Simulation"] != segments["Simulation"]
    other = provenance.load_api_from_segments(reordered, "_simclock_reordered")
    problems = provenance.compare_behaviour(provenance.package_api(), other, count=20)
    assert problems


def test_check_command_reports_a_missing_checkout(tmp_path, capsys):
    assert provenance.main(["check", "--kortyn", str(tmp_path)]) == 2
    assert "no Kortyn source" in capsys.readouterr().err


@pytest.mark.skipif(not os.environ.get("KORTYN_PATH"), reason="KORTYN_PATH is not set (no Kortyn checkout)")
def test_live_comparison_with_a_kortyn_checkout(fingerprint):
    kortyn = Path(os.environ["KORTYN_PATH"])
    assert provenance.check(kortyn) == []
    if provenance.kortyn_commit(kortyn) == fingerprint["kortyn_commit"]:
        rebuilt = provenance.build_fixture(kortyn)
        rebuilt.pop("python")
        stored = dict(fingerprint)
        stored.pop("python")
        assert rebuilt == stored
