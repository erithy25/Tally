"""The ``tally demo`` command and the text map."""

from __future__ import annotations

import pytest

from tally.cli import main
from tally.mission import build_mission
from tally.render import render_map, robot_marks
from tally.sim.failures import Failure
from tally.sim.robot import FailureKind


def test_demo_prints_map_logbook_and_summary_and_is_repeatable(capsys):
    assert main(["demo", "--seed", "7"]) == 0
    first = capsys.readouterr().out
    assert (
        "Geplanter Ausfall (der Einsatzleiter weiß davon nichts): atlas-2 bei 145.1 s, mit Fehlermeldung"
        in first
    )
    assert first.count("Karte Basis Alpha") == 3
    assert "Ausfall:     Atlas 2 gilt als ausgefallen, weil er einen schweren Fehler meldet" in first
    assert "Neuvergabe:  T2 (K2 von H2-A nach Lager) neu vergeben an Mule 1, vorher Atlas 2, weil" in first
    assert "Aufgaben: 9 erledigt, 0 blockiert, 0 offen (von 9)" in first
    assert "Kisten im Lager (tatsächlich, laut Simulation): 8 von 8" in first
    assert "Neuvergaben: 1, Umleitungen: 2, Meldungen an den Menschen: 0" in first
    assert main(["demo", "--seed", "7"]) == 0
    assert capsys.readouterr().out == first


def test_demo_with_a_chosen_breakdown_and_without_any(capsys):
    assert main(["demo", "--ausfall", "atlas-2@60:fatal"]) == 0
    out = capsys.readouterr().out
    assert (
        "Geplanter Ausfall (der Einsatzleiter weiß davon nichts): atlas-2 bei 60.0 s, mit Fehlermeldung"
        in out
    )
    # since phase 7 the crate on the dead robot is a guided task for a person, not a bare report
    assert (
        "Aufgabe an Mensch: T4 (K4 von H2-B nach Lager) geht an Mira: „Mira: Geh zum Fahrweg bei H1-A," in out
    )
    assert (
        "nimm K4 von Atlas 2, bring sie nach L-A (Lager).“, weil K4 auf dem ausgefallenen Atlas 2 liegt"
        in out
    )
    assert "Aufgaben: 9 erledigt, 0 blockiert, 0 offen (von 9)" in out
    assert "Kisten im Lager (tatsächlich, laut Simulation): 8 von 8" in out
    assert "Aufgabe für einen Menschen: T4, erledigt durch Mira nach 170 s" in out
    assert main(["demo", "--kein-ausfall", "--dauer", "100"]) == 0
    out = capsys.readouterr().out
    assert "Geplanter Ausfall" not in out
    assert "Ende nach 100 simulierten Sekunden" in out
    assert "offen (von 9)" in out


@pytest.mark.parametrize("value", ["atlas-2", "atlas-2@bald", "atlas-2@60:kaputt", "r2d2@60"])
def test_demo_rejects_a_malformed_breakdown(value, capsys):
    with pytest.raises(SystemExit):
        main(["demo", "--ausfall", value])
    assert "--ausfall" in capsys.readouterr().err


def test_text_map_shows_everyone_where_the_dispatcher_believes_them_to_be():
    mission = build_mission(7, failures=[Failure("atlas-2", 10.0, FailureKind.SILENT)])
    mission.run(30.0)
    snapshot = mission.dispatcher.snapshot()
    assert robot_marks(snapshot) == {
        "atlas-1": "A1",
        "atlas-2": "A2",
        "mule-1": "M1",
        "mule-2": "M2",
        "scout-1": "S1",
    }
    text = render_map(mission.scene.site, snapshot)
    lines = text.splitlines()
    assert lines[0] == "Karte Basis Alpha, 06:00:30 Uhr"
    assert "!!" in text  # the broken-down robot
    assert "A2" not in "\n".join(lines[1:22])  # ... is no longer drawn with its own mark
    assert text.count("x") >= 2  # its two closed nodes
    assert "[P5]S1" in text  # the scout waits on its parking spot
    for label in ("[H2-A]", "[L-C]", "[W-A]", "[S-A]", "[P1]"):
        assert label in text
    assert "  A2 Atlas 2  ausgefallen bei O14" in text
    assert "  m1 Mira" in text
