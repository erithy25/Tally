"""Phase 4 (H4.1, H4.2), phase 7 (H7.7) and phase 8 (H8.1 to H8.4): the screen in a real (headless) browser.

Needs Node with Playwright and a browser. Where they are missing the test is skipped, not passed.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "ui" / "e2e" / "leitstand.cjs"


def _playwright_available() -> bool:
    node = shutil.which("node")
    if node is None:
        return False
    probe = subprocess.run(
        [node, "-e", "require('playwright'); require('playwright').chromium.executablePath()"],
        capture_output=True,
        text=True,
    )
    return probe.returncode == 0


@pytest.mark.timeout(300)
@pytest.mark.skipif(not _playwright_available(), reason="Node with Playwright and a browser is not installed")
def test_h4_1_and_h4_2_the_screen_shows_everything_and_calls_no_other_address():
    done = subprocess.run(["node", str(SCRIPT), sys.executable], capture_output=True, text=True, timeout=290)
    assert done.stdout.strip(), done.stderr
    result = json.loads(done.stdout.strip().splitlines()[-1])
    assert result.get("ok"), result
    assert (result["robots"], result["humans"], result["tasks"]) == (5, 2, 9)
    assert result["steps"] == [
        "map shows 5 robots and 2 people",
        "every person carries a name; hovering a robot shows its full name and what it does",
        "the legend is at least 15 px and explains every sign on the map",
        "goal typed in plain language became 9 tasks, logged with a reason",
        "triggered breakdown appears in the logbook with a reason and on the map",
        "permission request appeared and disappeared after 'Erlauben'",
        "a crate on a broken-down robot became a guided task for a named person",
        "'Geht nicht' passed the task on to the other person",
        "'Angenommen' and 'Erledigt' finished the task; the reason is in the logbook",
        "the basic view shows no technical words; 'Alles' shows every entry",
        "the model was loaded at start with a loading bar; the first goal did not wait",
        "no request left the machine",
    ]
    assert result["foreignRequests"] == []
    assert "Atlas 2 gilt als ausgefallen, weil" in result["ausfall"]
    assert "Ausschleusen nicht umkehrbar ist" in result["anfrage"]
    # phase 7, H7.7: the three buttons for a person's task, in a real browser
    assert ", nimm K" in result["anleitung"]
    assert result["tempoNachAngebot"] == "1×"
    assert "der einzige freie Mensch ist, der noch nicht gefragt wurde" in result["logbuchMensch"]
    # phase 8, H8.1 to H8.4
    assert result["namen"] == ["Mira", "Jonas"]
    assert [tipp.split(" | ")[0] for tipp in result["tipps"]] == [
        "Atlas 1",
        "Atlas 2",
        "Mule 1",
        "Mule 2",
        "Scout 1",
    ]
    assert result["legende"]["px"] >= 15.0
    assert len(result["legende"]["eintraege"]) == 12
    assert result["fachwoerterMitAufgabe"] == []
    assert result["fachwoerterAmEnde"] == []
    assert result["logbuch"]["wichtig"] < result["logbuch"]["alles"]
    assert "(geschätzt)" in result["ladetext"]
    assert result["ersteAntwortMs"] <= 3000
    assert result["ollama"] == {"laden": 1, "fragen": 1, "ladenVorFrage": True}
