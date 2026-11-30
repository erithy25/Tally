"""Phase 10 acceptance: the criteria H10.0 and H10.5 of docs/phasen/phase-10-vorab.md.

H10.1 to H10.4 and H10.6 need a real broker and the foreign robot: tests/test_fremder_roboter.py.
"""

from __future__ import annotations

import ast
import json
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
VORHER = json.loads(
    (Path(__file__).parent / "data" / "phase10_stand_phase9_fingerabdruecke.json").read_text("utf-8")
)


@pytest.mark.timeout(900)
@pytest.mark.parametrize("aufbau", ["C", "ABNAHME"])
def test_h10_0_without_a_foreign_robot_every_run_is_bit_for_bit_the_run_after_phase_9(measured_runs, aufbau):
    assert VORHER["commit"] == "f14cce6"
    assert [run["digest"] for run in measured_runs(f"P9-{aufbau}")] == VORHER[aufbau]


def test_h10_5_tally_still_needs_only_pydantic_and_its_own_clock():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    names = sorted(requirement.split(">")[0].split("=")[0].strip() for requirement in project["dependencies"])
    assert names == ["pydantic", "simclock"]
    allowed = {"tally", "simclock", "pydantic"} | set(sys.stdlib_module_names)
    foreign: set[str] = set()
    for path in (ROOT / "src" / "tally").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                foreign.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                foreign.add(node.module.split(".")[0])
    assert foreign - allowed == set()  # the MQTT client is Tally's own, built on the standard library


def test_h10_5_the_broker_is_on_this_machine_unless_somebody_says_otherwise():
    from tally import cli
    from tally.mqtt.client import MqttClient

    assert (MqttClient().host, MqttClient().port) == ("127.0.0.1", 1883)
    source = (ROOT / "src" / "tally" / "cli.py").read_text(encoding="utf-8")
    assert source.count('default="127.0.0.1:1883"') == 2  # tally fremd and tally serve --fremd
    assert cli is not None
    # the foreign robot is not part of Tally: its code lives outside the package and is pinned
    package = json.loads((ROOT / "gegenstelle" / "package.json").read_text(encoding="utf-8"))
    assert package["dependencies"] == {"vda-5050-lib": "1.8.0"}
    assert not list((ROOT / "src").rglob("*.cjs"))
