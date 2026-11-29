"""Phase 1 acceptance: the criteria H1.1 to H1.6 of docs/phasen/phase-1-vorab.md, measured."""

from __future__ import annotations

import os
import subprocess
import sys
import time

import pytest

from tally import audit
from tally.scenario import DEFAULT_FLEET, DEFAULT_PEOPLE
from tally.sim.failures import random_failure
from tally.sim.patrol import run_patrol_scene

SEEDS = range(100)
RUN_S = 600.0
_DIGEST_CODE = (
    "from tally.sim.patrol import run_patrol_scene\n"
    "scene = run_patrol_scene({seed})\n"
    "print(len(scene.trace), scene.trace.digest())"
)


@pytest.fixture(scope="module")
def hundred_runs():
    """Per seed: occupancy violations and how the breakdown became visible (traces are not kept)."""
    results = []
    for seed in SEEDS:
        scene = run_patrol_scene(seed, until_s=RUN_S)
        site = scene.site.to_dict()
        results.append(
            {
                "seed": seed,
                "violations": audit.occupancy_violations(scene.trace, site),
                "visibility": audit.failure_visibility(scene.trace),
                "planned": random_failure(seed, [spec.serial_number for spec in DEFAULT_FLEET]),
                "moves": len(scene.trace.of_kind("arrive")),
            }
        )
    return results


def _digest_in_new_process(seed: int, hash_seed: str) -> str:
    completed = subprocess.run(
        [sys.executable, "-c", _DIGEST_CODE.format(seed=seed)],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONHASHSEED": hash_seed},
    )
    return completed.stdout.strip()


@pytest.mark.timeout(300)
def test_h1_1_same_seed_gives_the_same_event_log_in_separate_processes():
    results = {_digest_in_new_process(7, hash_seed) for hash_seed in ("0", "1", "987654")}
    assert len(results) == 1, results
    in_process = run_patrol_scene(7)
    assert f"{len(in_process.trace)} {in_process.trace.digest()}" == next(iter(results))
    assert run_patrol_scene(8).trace.digest() != in_process.trace.digest()
    assert len(in_process.trace) > 3000  # the log is not trivially short


@pytest.mark.timeout(600)
def test_h1_2_nobody_ever_shares_an_exclusive_node(hundred_runs):
    offenders = {run["seed"]: run["violations"][:3] for run in hundred_runs if run["violations"]}
    assert offenders == {}
    assert len(hundred_runs) == 100
    # Every run really had traffic. Without a dispatcher robots queue behind a broken-down one, so runs with
    # an early breakdown see far fewer moves than the roughly 400 of an undisturbed run.
    assert min(run["moves"] for run in hundred_runs) > 50
    assert sum(run["moves"] for run in hundred_runs) > 10000


def test_h1_2_the_checker_itself_detects_a_double_occupancy():
    site = {"nodes": [{"id": "A", "kind": "ring"}, {"id": "B", "kind": "bay"}, {"id": "W", "kind": "walk"}]}
    events = [
        {"kind": "placed", "t": 0.0, "entity": "r1", "node": "A"},
        {"kind": "placed", "t": 0.0, "entity": "r2", "node": "B"},
        {"kind": "placed", "t": 0.0, "entity": "m1", "node": "W"},
        {"kind": "placed", "t": 0.0, "entity": "m2", "node": "W"},  # footpaths are not exclusive
        {"kind": "depart", "t": 1.0, "entity": "r1", "start": "A", "end": "B"},  # r2 is still in B
    ]
    assert audit.occupancy_violations(events, site) == ["t=1.000s: r1 enters B while r2 is there"]
    events[-1] = {"kind": "depart", "t": 1.0, "entity": "m1", "start": "W", "end": "B"}
    assert audit.occupancy_violations(events, site) == ["t=1.000s: m1 enters B while r2 is there"]
    ok = [
        {"kind": "placed", "t": 0.0, "entity": "r1", "node": "A"},
        {"kind": "placed", "t": 0.0, "entity": "r2", "node": "B"},
        {"kind": "depart", "t": 1.0, "entity": "r2", "start": "B", "end": "W"},
        {"kind": "arrive", "t": 2.0, "entity": "r2", "start": "B", "node": "W"},
        {"kind": "depart", "t": 2.0, "entity": "r1", "start": "A", "end": "B"},
    ]
    assert audit.occupancy_violations(ok, site) == []


@pytest.mark.timeout(300)
def test_h1_3_every_message_passes_the_official_vda_5050_schemas(schema_errors):
    counts: dict[str, int] = {}
    for seed in (0, 1, 2):
        scene = run_patrol_scene(seed, until_s=RUN_S)
        assert schema_errors(scene.trace) == []
        for event in audit.messages(scene.trace):
            if event["topic"].startswith("vda5050/"):
                name = event["topic"].rsplit("/", 1)[1]
                counts[name] = counts.get(name, 0) + 1
    assert set(counts) == {"order", "state", "connection", "visualization"}
    assert counts["state"] > 1000
    assert counts["order"] >= 30


def test_h1_4_every_breakdown_becomes_visible_in_time(hundred_runs):
    kinds = {"CONNECTION_BROKEN": 0, "FATAL": 0}
    for run in hundred_runs:
        (seen,) = run["visibility"]
        planned = run["planned"]
        assert seen["robot"] == planned.robot
        assert seen["t_failed"] == planned.at_s
        assert seen["delay_s"] is not None, run["seed"]
        if planned.kind == "silent":
            assert seen["how"] == "CONNECTION_BROKEN"
            assert 0.0 < seen["delay_s"] <= 8.0, (run["seed"], seen["delay_s"])
        else:
            assert seen["how"] == "FATAL"
            assert seen["delay_s"] <= 1.0
        kinds[seen["how"]] += 1
    assert kinds["CONNECTION_BROKEN"] > 50  # both kinds really occurred
    assert kinds["FATAL"] > 10


def test_h1_5_all_five_robots_and_both_people_really_move():
    scene = run_patrol_scene(0, with_failure=False, until_s=RUN_S)
    travelled = audit.distances_m(scene.trace, scene.site.to_dict())
    assert set(travelled) == {spec.serial_number for spec in DEFAULT_FLEET} | {
        spec.id for spec in DEFAULT_PEOPLE
    }
    assert len(travelled) == 7
    assert min(travelled.values()) >= 50.0, travelled
    for entity, metres in travelled.items():
        assert metres == pytest.approx(scene.world.entities[entity].distance_m)


def test_h1_6_ten_simulated_minutes_take_less_than_five_real_seconds():
    started = time.perf_counter()
    scene = run_patrol_scene(0, until_s=RUN_S)
    elapsed = time.perf_counter() - started
    assert scene.sim.now == RUN_S
    assert elapsed < 5.0, elapsed
