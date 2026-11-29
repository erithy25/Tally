"""simclock needs nothing but the standard library and gives the same result in every process."""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent
SRC = PACKAGE / "src"


def _isolated(code: str) -> str:
    """Run ``code`` in a fresh interpreter: no site-packages (``-S``), no user settings (``-I``)."""
    completed = subprocess.run(
        [sys.executable, "-I", "-S", "-c", f"import sys; sys.path.insert(0, {str(SRC)!r})\n{code}"],
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def test_package_declares_no_dependencies():
    project = tomllib.loads((PACKAGE / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["dependencies"] == []
    assert "optional-dependencies" not in project


def test_imports_with_the_standard_library_alone():
    code = (
        "import simclock, simclock.provenance\n"
        "third_party = sorted(n for n, m in sys.modules.items()\n"
        "    if getattr(m, '__file__', None) and 'site-packages' in m.__file__)\n"
        "print(simclock.__version__, third_party)"
    )
    assert _isolated(code) == "0.1.0 []"


def test_three_separate_processes_produce_the_same_logs():
    code = (
        "import hashlib, simclock\n"
        "from simclock import provenance\n"
        "digests = provenance.scenario_digests(simclock)\n"
        "print(hashlib.sha256(''.join(digests).encode()).hexdigest())"
    )
    results = {_isolated(code) for _ in range(3)}
    assert len(results) == 1
    assert len(next(iter(results))) == 64


def test_hash_randomization_does_not_change_the_logs():
    # Python randomizes str hashes per process; nothing in the clock may depend on set/dict hash order.
    code = (
        "import hashlib, simclock\n"
        "from simclock import provenance\n"
        "print(hashlib.sha256(''.join(provenance.scenario_digests(simclock, 50)).encode()).hexdigest())"
    )
    results = set()
    for seed in ("0", "1", "4242"):
        completed = subprocess.run(
            [sys.executable, "-S", "-c", f"import sys; sys.path.insert(0, {str(SRC)!r})\n{code}"],
            check=True,
            capture_output=True,
            text=True,
            env={"PYTHONHASHSEED": seed},
        )
        results.add(completed.stdout.strip())
    assert len(results) == 1
