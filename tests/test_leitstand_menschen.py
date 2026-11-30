"""Phase 7, criterion H7.7: a person answers a task through the control room (no browser needed).

The buttons on the screen call ``POST /api/aufgabe``. The answer goes through the simulated person, as if
pressed on their own device, so "erledigt" is refused until the crate really stands in a bay.
"""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from tally import audit
from tally.planner.planer import Planer
from tally.web.leitstand import EingabeFehler, Leitstand, spiele_nach
from tally.web.server import handle

RAEUMEN = json.dumps(
    {
        "verstanden": True,
        "rueckfrage": "",
        "frist": "",
        "schritte": [
            {
                "aktion": "raeumen",
                "von": "Halle 2",
                "nach": "Lager",
                "kiste": "",
                "zone": "",
                "riskant": False,
                "risiko_grund": "",
            }
        ],
    }
)


class Skript:
    def chat(self, request):
        return RAEUMEN


def _post(leitstand, path, data):
    status, _, body = handle(leitstand, "POST", path, json.dumps(data).encode())
    return status, json.loads(body)


def _zustand(leitstand):
    return json.loads(handle(leitstand, "GET", "/api/zustand")[2])


def _until(leitstand, condition, limit_s: float = 900.0, step_s: float = 0.5):
    """Advance the simulation until ``condition(zustand)`` holds; returns that state."""
    while leitstand.jetzt < limit_s:
        zustand = _zustand(leitstand)
        if condition(zustand):
            return zustand
        leitstand.vor(leitstand.jetzt + step_s)
    raise AssertionError(f"condition not reached within {limit_s} simulated seconds")


def _session_with_a_load_on_a_dead_robot(**kwargs) -> tuple[Leitstand, dict]:
    """A goal is typed, a robot picks up its crate and drives off, and that robot is then made to break
    down."""
    leitstand = Leitstand(0, planer=Planer(Skript(), "qwen3:8b"), **kwargs)
    leitstand.vor(3.0)
    assert _post(leitstand, "/api/ziel", {"text": "Halle 2 räumen"})[0] == 202
    for thread in leitstand._planer_threads:
        thread.join(timeout=10.0)

    def under_way(robot) -> bool:  # loaded and out of the pick-up bay (a robot dead in the bay blocks it)
        return bool(robot["loads"]) and robot["node"][0] in "OI"

    zustand = _until(leitstand, lambda z: any(under_way(robot) for robot in z["robots"]))
    loaded = next(robot for robot in zustand["robots"] if under_way(robot))
    assert _post(leitstand, "/api/ausfall", {"robot": loaded["id"], "art": "fatal"})[0] == 200
    zustand = _until(leitstand, lambda z: any(a["status"] == "gefragt" for a in z["menschAufgaben"]))
    return leitstand, zustand


def test_h7_7_the_task_appears_with_person_and_sentence_and_the_three_answers_work():
    leitstand, zustand = _session_with_a_load_on_a_dead_robot()
    (aufgabe,) = zustand["menschAufgaben"]
    mensch, task, name = aufgabe["mensch"], aufgabe["task"], aufgabe["menschName"]
    assert name in ("Mira", "Jonas")
    assert aufgabe["anleitung"].startswith(f"{name}: Geh ")
    assert f"nimm {aufgabe['kiste']} von " in aufgabe["anleitung"]
    assert f"bring sie nach {aufgabe['ziel']} (Lager)." in aufgabe["anleitung"]
    row = next(row for row in zustand["tasks"] if row["id"] == task)
    assert (row["status"], row["mensch"]) == ("Mensch gefragt", mensch)
    assert zustand["menschen"] == "bildschirm"
    assert zustand["meldungen"] == []
    # wrong answers get an explanation and change nothing
    before = leitstand.fingerabdruck()
    assert _post(leitstand, "/api/aufgabe", {"task": task, "mensch": mensch, "antwort": "erledigt"}) == (
        400,
        {"fehler": f"{name} hat die Aufgabe {task} nicht angenommen."},
    )
    assert _post(leitstand, "/api/aufgabe", {"task": task, "mensch": "m9", "antwort": "angenommen"}) == (
        400,
        {"fehler": "Den Menschen m9 gibt es nicht."},
    )
    assert _post(leitstand, "/api/aufgabe", {"task": task, "mensch": mensch, "antwort": "ja"})[0] == 400
    assert _post(leitstand, "/api/aufgabe", {"task": task, "mensch": mensch})[0] == 400
    assert (
        _post(leitstand, "/api/aufgabe", {"task": "T99", "mensch": mensch, "antwort": "angenommen"})[0] == 400
    )
    assert leitstand.fingerabdruck() == before
    # "angenommen" sets the state
    assert _post(leitstand, "/api/aufgabe", {"task": task, "mensch": mensch, "antwort": "angenommen"}) == (
        200,
        {"ok": True},
    )
    zustand = _until(leitstand, lambda z: z["menschAufgaben"][0]["status"] == "arbeitet")
    assert next(row for row in zustand["tasks"] if row["id"] == task)["status"] == "Mensch arbeitet"
    assert zustand["logbook"][-1]["satz"] == f"{name} hat {task} angenommen."
    # "erledigt" is refused while the crate is still on its way ...
    status, answer = _post(leitstand, "/api/aufgabe", {"task": task, "mensch": mensch, "antwort": "erledigt"})
    assert (status, answer["fehler"]) == (400, f"{name} hat {aufgabe['kiste']} noch nicht abgestellt.")
    # ... and accepted once the simulated person has put it down
    zustand = _until(
        leitstand,
        lambda z: next(h for h in z["humans"] if h["id"] == mensch)["aufgabe"]["phase"] == "abgestellt",
    )
    assert next(row for row in zustand["tasks"] if row["id"] == task)["status"] == "Mensch arbeitet"
    assert _post(leitstand, "/api/aufgabe", {"task": task, "mensch": mensch, "antwort": "erledigt"})[0] == 200
    zustand = _until(leitstand, lambda z: z["menschAufgaben"][0]["status"] == "erledigt")
    row = next(row for row in zustand["tasks"] if row["id"] == task)
    assert (row["status"], row["mensch"]) == ("erledigt", mensch)
    assert zustand["inventory"][aufgabe["kiste"]].startswith("L-")
    assert next(h for h in zustand["humans"] if h["id"] == mensch)["aufgabe"] is None
    leitstand.vor(1500.0)
    assert {row["status"] for row in _zustand(leitstand)["tasks"]} == {"erledigt"}
    trace, site = leitstand.mission.scene.trace, leitstand.mission.scene.site.to_dict()
    assert audit.occupancy_violations(trace, site) == []
    assert audit.unexplained_messages(trace, leitstand.mission.dispatcher.logbook.to_dicts()) == []


def test_h7_7_geht_nicht_on_the_screen_passes_the_task_on():
    leitstand, zustand = _session_with_a_load_on_a_dead_robot()
    (aufgabe,) = zustand["menschAufgaben"]
    first, task = aufgabe["mensch"], aufgabe["task"]
    assert _post(
        leitstand, "/api/aufgabe", {"task": task, "mensch": first, "antwort": "geht_nicht", "grund": "Pause"}
    ) == (200, {"ok": True})
    zustand = _until(leitstand, lambda z: z["menschAufgaben"][0]["mensch"] not in (None, first))
    (aufgabe,) = zustand["menschAufgaben"]
    assert aufgabe["status"] == "gefragt"
    assert [offer["ergebnis"] for offer in aufgabe["angebote"]] == ["geht nicht", "offen"]
    assert aufgabe["anleitung"].startswith(f"{aufgabe['menschName']}: Geh ")
    assert any("geht nicht (Pause)" in entry["satz"] for entry in zustand["logbook"])
    assert any("„geht nicht“ gemeldet hat (Pause)" in entry["satz"] for entry in zustand["logbook"])


@pytest.mark.timeout(120)
def test_h7_7_a_recorded_session_with_answers_replays_to_the_same_fingerprint(tmp_path):
    leitstand, zustand = _session_with_a_load_on_a_dead_robot()
    (aufgabe,) = zustand["menschAufgaben"]
    first, task = aufgabe["mensch"], aufgabe["task"]
    _post(leitstand, "/api/aufgabe", {"task": task, "mensch": first, "antwort": "geht_nicht"})
    zustand = _until(leitstand, lambda z: z["menschAufgaben"][0]["mensch"] not in (None, first))
    second = zustand["menschAufgaben"][0]["mensch"]
    _post(leitstand, "/api/aufgabe", {"task": task, "mensch": second, "antwort": "angenommen"})
    _until(
        leitstand,
        lambda z: (
            (next(h for h in z["humans"] if h["id"] == second)["aufgabe"] or {}).get("phase") == "abgestellt"
        ),
    )
    _post(leitstand, "/api/aufgabe", {"task": task, "mensch": second, "antwort": "erledigt"})
    leitstand.vor(1200.0)
    sitzung = json.loads(handle(leitstand, "GET", "/api/sitzung")[2])
    assert sitzung["version"] == 2
    assert [e["art"] for e in sitzung["eingaben"]] == [
        "ziel_anfrage",
        "ziel_antwort",
        "ausfall",
        "mensch_antwort",
        "mensch_antwort",
        "mensch_antwort",
    ]
    assert [e["antwort"] for e in sitzung["eingaben"][3:]] == ["geht_nicht", "angenommen", "erledigt"]
    again = spiele_nach(json.loads(json.dumps(sitzung)))
    assert again.fingerabdruck() == sitzung["fingerabdruck"]
    assert again.mission.dispatcher.logbook.text() == leitstand.mission.dispatcher.logbook.text()
    assert again.mission.dispatcher.board.get(task).status.value == "erledigt"
    path = tmp_path / "sitzung.json"
    path.write_text(json.dumps(sitzung), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-m", "tally.cli", "replay", str(path)], capture_output=True, text=True
    )
    assert done.returncode == 0, done.stderr
    assert "Ergebnis: identisch." in done.stdout
    # a recording in which an answer is moved to a moment at which it does not fit is refused, not bent
    sitzung["eingaben"][5]["t"] = (
        sitzung["eingaben"][4]["t"] + 1.0
    )  # "erledigt" one second after "angenommen"
    with pytest.raises(EingabeFehler, match="noch nicht abgestellt"):
        spiele_nach(sitzung)


def test_a_recording_of_the_mvp_is_replayed_with_the_behaviour_of_the_mvp():
    """Version 1 recordings were made when a load on a dead robot was only reported."""
    leitstand, _ = _session_with_a_load_on_a_dead_robot()
    sitzung = leitstand.sitzung()
    alt = {
        "version": 1,
        "seed": sitzung["seed"],
        "flotte": sitzung["flotte"],
        "ende_t": 900.0,
        "eingaben": sitzung["eingaben"][:3],
    }
    again = spiele_nach(alt)
    dispatcher = again.mission.dispatcher
    assert dispatcher.aufgaben == {}
    assert [m.data["ursache"] for m in dispatcher.meldungen] == ["ladung_auf_ausgefallenem_roboter"]
    assert again.sitzung()["aufgaben_fuer_menschen"] is False


def test_people_who_answer_by_themselves_need_no_buttons():
    leitstand, zustand = _session_with_a_load_on_a_dead_robot(menschen="selbst")
    assert zustand["menschen"] == "selbst"
    zustand = _until(leitstand, lambda z: z["menschAufgaben"][0]["status"] == "erledigt")
    assert zustand["meldungen"] == []
    with pytest.raises(EingabeFehler, match="unbekanntes Verhalten der Menschen"):
        Leitstand(0, menschen="alle_gleichzeitig")


def test_the_live_screen_falls_back_to_real_time_when_a_task_waits_for_an_answer():
    """At 20x the 120 s for an answer would be over in six real seconds. Only the interactive server
    brakes (``bremse``); a session without it keeps its tempo."""
    leitstand, _ = _session_with_a_load_on_a_dead_robot(bremse=True)
    leitstand.setze_tempo(20.0)
    leitstand._neues_angebot = True  # as set by the offer that was just logged
    leitstand.bremse_bei_angebot()
    zustand = _zustand(leitstand)
    assert zustand["tempo"] == 1.0
    assert zustand["hinweis"] == "Tempo auf 1× gestellt: Eine Aufgabe wartet auf Antwort."
    leitstand.setze_tempo(5.0)  # the person at the screen decides otherwise
    assert (_zustand(leitstand)["tempo"], _zustand(leitstand)["hinweis"]) == (5.0, "")
    ohne, _ = _session_with_a_load_on_a_dead_robot()
    ohne.setze_tempo(20.0)
    ohne.bremse_bei_angebot()
    assert _zustand(ohne)["tempo"] == 20.0
