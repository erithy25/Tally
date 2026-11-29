"""The workspace is wired up: Tally is importable and uses the shared clock package."""

from __future__ import annotations

from importlib import metadata

import simclock
import tally


def test_tally_depends_on_the_shared_clock_package():
    requirements = metadata.requires("tally") or []
    assert any(requirement.split()[0] == "simclock" for requirement in requirements)
    assert tally.__version__ == metadata.version("tally")
    assert simclock.Simulation().now == 0.0
