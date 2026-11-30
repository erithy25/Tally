"""The control room without a browser: requests, wrong input, recording and replay."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from importlib import resources

import pytest

from tally import audit
from tally.planner.modell import ModellFehler
from tally.planner.plan import Schritt
from tally.planner.planer import Planer
from tally.web.leitstand import EingabeFehler, Leitstand, spiele_nach
from tally.web.server import handle


def _plan(*schritte, verstanden=True, rueckfrage="", frist=""):
    full = [
        {
            "aktion": "",
            "von": "",
            "nach": "",
            "kiste": "",
            "zone": "",
            "riskant": False,
            "risiko_grund": "",
            **s,
        }
        for s in schritte
    ]
    return json.dumps({"verstanden": verstanden, "rueckfrage": rueckfrage, "frist": frist, "schritte": full})


RAEUMEN = _plan({"aktion": "raeumen", "von": "Halle 2", "nach": "Lager"}, frist="bis heute Abend")
SCHLEUSE = _plan({"aktion": "bringen", "kiste": "K8", "nach": "Schleuse"})
UNSINN = _plan(verstanden=False, rueckfrage="Das kann ich nicht.")


class Skript:
    """A stand-in model that answers by the goal text in the request."""

    def __init__(self, antworten: dict[str, str], delay_s: float = 0.0):
        self.antworten = antworten
        self.delay_s = delay_s

    def chat(self, request):
        time.sleep(self.delay_s)
        text = request["messages"][1]["content"]
        for key, antwort in self.antworten.items():
            if key in text:
                return antwort
        raise ModellFehler("Ollama unter http://127.0.0.1:11434 ist nicht erreichbar: test")


ANTWORTEN = {"Halle 2": RAEUMEN, "K8": SCHLEUSE, "Kaffee": UNSINN}


def _leitstand(delay_s: float = 0.0) -> Leitstand:
    return Leitstand(0, planer=Planer(Skript(ANTWORTEN, delay_s), "qwen3:8b"))


def _get(leitstand, path):
    status, content_type, body = handle(leitstand, "GET", path)
    return status, content_type, body


def _post(leitstand, path, data):
    raw = data if isinstance(data, bytes) else json.dumps(data).encode()
    status, _, body = handle(leitstand, "POST", path, raw)
    return status, json.loads(body)


def _wait_for_planner(leitstand):
    for thread in leitstand._planer_threads:
        thread.join(timeout=10.0)


def _scripted_session() -> Leitstand:
    """A session driven step by step (no real-time thread): a goal, a breakdown, a risky goal, a yes."""
    leitstand = _leitstand()
    leitstand.vor(3.0)
    assert _post(leitstand, "/api/ziel", {"text": "Halle 2 bis heute Abend leer räumen"}) == (
        202,
        {"anfrage": 1},
    )
    _wait_for_planner(leitstand)
    leitstand.vor(70.0)
    assert _post(leitstand, "/api/ausfall", {"robot": "atlas-2", "art": "silent"})[0] == 200
    leitstand.vor(600.0)
    return leitstand


def test_the_screen_gets_the_map_and_the_dispatchers_view():
    leitstand = _leitstand()
    leitstand.vor(2.0)
    status, content_type, body = _get(leitstand, "/api/karte")
    karte = json.loads(body)
    assert (status, content_type) == (200, "application/json; charset=utf-8")
    assert karte["name"] == "Basis Alpha"
    assert karte["zoneInfo"]["Schleuse"].startswith("Ausgang nach draußen")
    zustand = json.loads(_get(leitstand, "/api/zustand")[2])
    assert [r["name"] for r in zustand["robots"]] == ["Atlas 1", "Atlas 2", "Mule 1", "Mule 2", "Scout 1"]
    assert [h["name"] for h in zustand["humans"]] == ["Mira", "Jonas"]
    assert zustand["tasks"] == []
    assert (zustand["zeit"], zustand["tempo"], zustand["pausiert"]) == ("06:00:02", 1.0, False)
    assert zustand["planung"] == {"status": "bereit", "text": "", "meldung": ""}
    assert zustand["modell"] == "qwen3:8b"


def test_a_goal_typed_on_the_screen_becomes_tasks_and_the_logbook_says_how_it_was_understood():
    leitstand = _scripted_session()
    zustand = leitstand.zustand()
    assert len(zustand["tasks"]) == 9
    first = zustand["logbook"][0]
    assert first["kind"] == "Ziel"
    assert first["satz"].startswith(
        "Ziel Z1 angenommen: „Halle 2 bis heute Abend leer räumen“, verstanden als: Halle 2 räumen, alles nach Lager"
    )
    assert "weil das Sprachmodell qwen3:8b den Satz so übersetzt hat" in first["satz"]
    assert "die Frist „bis heute Abend“ ist notiert" in first["satz"]
    kinds = [entry["kind"] for entry in zustand["logbook"]]
    assert "Ausfall" in kinds
    assert zustand["logbookTotal"] == len(zustand["logbook"])
    by_id = {robot["id"]: robot for robot in zustand["robots"]}
    assert by_id["atlas-2"]["status"] == "ausgefallen"
    assert zustand["planung"]["meldung"] == "Angenommen als Ziel Z1."


def test_a_risky_goal_waits_for_the_buttons_and_nonsense_is_asked_back():
    leitstand = _leitstand()
    leitstand.vor(1.0)
    _post(leitstand, "/api/ziel", {"text": "K8 ausschleusen."})
    _wait_for_planner(leitstand)
    (freigabe,) = leitstand.zustand()["freigaben"]
    assert (freigabe["id"], freigabe["status"], freigabe["tasks"]) == ("E1", "offen", ["T1"])
    leitstand.vor(100.0)
    assert leitstand.zustand()["tasks"][0]["status"] == "wartet auf Erlaubnis"
    assert _post(leitstand, "/api/erlaubnis", {"id": "E1", "erteilt": True, "wer": "Mira"}) == (
        200,
        {"ok": True},
    )
    leitstand.vor(600.0)
    zustand = leitstand.zustand()
    assert zustand["tasks"][0]["status"] == "erledigt"
    assert zustand["inventory"]["K8"] == "S-A"
    assert (
        audit.orders_without_permission(
            leitstand.mission.scene.trace, leitstand.mission.dispatcher.logbook.to_dicts(), ("S-A",)
        )
        == []
    )
    _post(leitstand, "/api/ziel", {"text": "Koch mir einen Kaffee."})
    _wait_for_planner(leitstand)
    zustand = leitstand.zustand()
    assert zustand["planung"] == {
        "status": "rueckfrage",
        "text": "Koch mir einen Kaffee.",
        "meldung": "Das kann ich nicht.",
    }
    assert zustand["logbook"][-1]["kind"] == "Rückfrage"
    assert len(zustand["tasks"]) == 1


def test_a_model_that_cannot_be_reached_is_reported_and_nothing_happens():
    leitstand = _leitstand()
    _post(
        leitstand, "/api/ziel", {"text": "Bring K1 ins Lager."}
    )  # the stand-in model does not know this one
    _wait_for_planner(leitstand)
    zustand = leitstand.zustand()
    assert zustand["planung"]["status"] == "fehler"
    assert "nicht erreichbar" in zustand["planung"]["meldung"]
    assert zustand["tasks"] == []
    assert zustand["logbook"][-1]["satz"].startswith(
        "Ziel nicht angenommen: „Bring K1 ins Lager.“; es wird nichts ausgeführt, weil das Sprachmodell nicht antworten konnte"
    )
    without = Leitstand(0)
    assert _post(without, "/api/ziel", {"text": "Räum Halle 2."}) == (
        400,
        {"fehler": "Es ist kein Sprachmodell eingerichtet."},
    )


@pytest.mark.parametrize(
    ("method", "path", "body", "status", "fehler"),
    [
        ("GET", "/api/gibtsnicht", b"", 404, "Die Adresse /api/gibtsnicht gibt es nicht."),
        ("POST", "/api/gibtsnicht", b"{}", 404, "Die Adresse /api/gibtsnicht gibt es nicht."),
        ("DELETE", "/api/zustand", b"", 405, "Die Methode DELETE wird nicht unterstützt."),
        ("POST", "/api/ziel", b"{kaputt", 400, "Die Anfrage ist kein gültiges JSON."),
        ("POST", "/api/ziel", b"[1, 2]", 400, "Die Anfrage muss ein JSON-Objekt sein."),
        ("POST", "/api/ziel", b'{"text": "   "}', 400, "Das Feld 'text' fehlt."),
        (
            "POST",
            "/api/ziel",
            json.dumps({"text": "x" * 501}).encode(),
            400,
            "Das Ziel ist zu lang (höchstens 500 Zeichen).",
        ),
        (
            "POST",
            "/api/erlaubnis",
            b'{"id": "E9", "erteilt": true}',
            400,
            "Die Erlaubnis-Anfrage E9 gibt es nicht.",
        ),
        (
            "POST",
            "/api/erlaubnis",
            b'{"id": "E1", "erteilt": "ja"}',
            400,
            "Das Feld 'erteilt' muss true oder false sein.",
        ),
        ("POST", "/api/ausfall", b'{"robot": "r2d2"}', 400, "Den Roboter r2d2 gibt es nicht."),
        (
            "POST",
            "/api/ausfall",
            b'{"robot": "atlas-1", "art": "explosion"}',
            400,
            "Die Art des Ausfalls muss 'silent' oder 'fatal' sein.",
        ),
        ("POST", "/api/tempo", b'{"faktor": 1000}', 400, "Das Tempo muss zwischen 0,1 und 100 liegen."),
        ("POST", "/api/tempo", b'{"faktor": "schnell"}', 400, "Das Feld 'faktor' muss eine Zahl sein."),
        ("GET", "/../../pyproject.toml", b"", 404, "Die Datei gibt es nicht."),
        ("GET", "/gibtsnicht.js", b"", 404, "Die Datei gibt es nicht."),
    ],
)
def test_h4_5_wrong_input_gets_an_explanation_and_changes_nothing(method, path, body, status, fehler):
    leitstand = _leitstand()
    leitstand.vor(5.0)
    before = (leitstand.fingerabdruck(), leitstand.eingaben[:], leitstand.tempo)
    got_status, _, raw = handle(leitstand, method, path, body)
    assert (got_status, json.loads(raw)) == (status, {"fehler": fehler})
    assert (leitstand.fingerabdruck(), leitstand.eingaben, leitstand.tempo) == before
    assert _get(leitstand, "/api/zustand")[0] == 200  # still answering


def test_answering_a_permission_twice_and_failing_a_robot_twice_are_refused():
    leitstand = _leitstand()
    _post(leitstand, "/api/ziel", {"text": "K8 ausschleusen."})
    _wait_for_planner(leitstand)
    assert _post(leitstand, "/api/erlaubnis", {"id": "E1", "erteilt": False})[0] == 200
    assert _post(leitstand, "/api/erlaubnis", {"id": "E1", "erteilt": True}) == (
        400,
        {"fehler": "Erlaubnis E1 ist bereits verweigert"},
    )
    assert _post(leitstand, "/api/ausfall", {"robot": "mule-1", "art": "fatal"})[0] == 200
    assert _post(leitstand, "/api/ausfall", {"robot": "mule-1"}) == (
        400,
        {"fehler": "mule-1 ist bereits ausgefallen."},
    )
    assert [e["art"] for e in leitstand.eingaben] == ["ziel_anfrage", "ziel_antwort", "erlaubnis", "ausfall"]


def test_tempo_and_pause():
    leitstand = _leitstand()
    assert _post(leitstand, "/api/tempo", {"faktor": 20}) == (200, {"tempo": 20.0, "pausiert": False})
    assert _post(leitstand, "/api/tempo", {"pausiert": True}) == (200, {"tempo": 20.0, "pausiert": True})
    with pytest.raises(EingabeFehler):
        leitstand.setze_tempo(0.0)


def test_the_built_screen_is_served_and_h4_2_holds_no_address_it_could_call():
    leitstand = _leitstand()
    status, content_type, body = _get(leitstand, "/")
    assert (status, content_type) == (200, "text/html; charset=utf-8")
    html = body.decode()
    assert '<div id="root"></div>' in html
    assets = re.findall(r'(?:src|href)="\./(assets/[^"]+)"', html)
    assert len(assets) == 2
    for asset in assets:
        status, content_type, _ = _get(leitstand, f"/{asset}")
        assert status == 200
        assert content_type.split(";")[0] in ("text/javascript", "application/javascript", "text/css")
    # Addresses in the built files. None of them is ever requested: they are XML namespace names and the
    # text of a link in React's error messages. Anything else appearing here must fail this test.
    allowed = {
        "http://www.w3.org/2000/svg",
        "http://www.w3.org/1999/xlink",
        "http://www.w3.org/1999/xhtml",
        "http://www.w3.org/1998/Math/MathML",
        "http://www.w3.org/XML/1998/namespace",
        "https://react.dev/errors/",
    }
    found: set[str] = set()
    static = resources.files("tally.web").joinpath("static")
    for file in [static.joinpath("index.html"), *static.joinpath("assets").iterdir()]:
        found.update(re.findall(r"https?://[A-Za-z0-9._~:/?#@!$&*+,;=%-]+", file.read_text(encoding="utf-8")))
    assert found <= allowed, found - allowed
    assert not re.search(r"<(?:script|link|img)[^>]+(?:src|href)=[\"']https?:", html)


def test_h4_4_the_state_for_the_screen_is_computed_quickly():
    """A long session: nine tasks, a breakdown, then check after check until the logbook is past 200 entries."""
    leitstand = _scripted_session()
    dispatcher = leitstand.mission.dispatcher
    while len(dispatcher.logbook) < 220:
        dispatcher.submit_plan("Halle 1 prüfen", [Schritt("pruefen", zone="Halle 1")], quelle="ein Test")
        leitstand.vor(leitstand.jetzt + 150.0)
    zustand = leitstand.zustand()
    assert len(zustand["logbook"]) == 200  # the screen gets the newest 200 ...
    assert zustand["logbookTotal"] >= 220  # ... and is told how many there are
    assert len(zustand["robots"]) == 5
    assert len(zustand["humans"]) == 2
    assert len(zustand["tasks"]) > 40
    started = time.perf_counter()
    for _ in range(50):
        handle(leitstand, "GET", "/api/zustand")
    mean_ms = (time.perf_counter() - started) / 50 * 1000.0
    assert mean_ms < 20.0, mean_ms


def test_h4_3_a_recorded_session_replays_to_the_same_logbook_and_event_log(tmp_path):
    leitstand = _leitstand()
    leitstand.vor(3.0)
    _post(leitstand, "/api/ziel", {"text": "Halle 2 bis heute Abend leer räumen"})
    _wait_for_planner(leitstand)
    leitstand.vor(61.5)
    _post(leitstand, "/api/ausfall", {"robot": "atlas-2", "art": "silent"})
    leitstand.vor(90.25)
    _post(leitstand, "/api/ziel", {"text": "Koch mir einen Kaffee."})
    _wait_for_planner(leitstand)
    leitstand.vor(400.0)
    _post(leitstand, "/api/ziel", {"text": "Bring K1 ins Lager."})  # the model cannot be reached for this one
    _wait_for_planner(leitstand)
    leitstand.vor(900.0)
    sitzung = json.loads(_get(leitstand, "/api/sitzung")[2])
    assert sitzung["fingerabdruck"] == leitstand.fingerabdruck()
    assert [e["art"] for e in sitzung["eingaben"]] == [
        "ziel_anfrage", "ziel_antwort", "ausfall", "ziel_anfrage", "ziel_antwort", "ziel_anfrage", "ziel_antwort",
    ]  # fmt: skip
    again = spiele_nach(sitzung)
    assert again.fingerabdruck() == sitzung["fingerabdruck"]
    assert again.mission.dispatcher.logbook.text() == leitstand.mission.dispatcher.logbook.text()
    assert again.sitzung()["eingaben"] == sitzung["eingaben"]
    # ... and in three separate processes, through the command line
    path = tmp_path / "sitzung.json"
    path.write_text(json.dumps(sitzung), encoding="utf-8")
    for _ in range(3):
        done = subprocess.run(
            [sys.executable, "-m", "tally.cli", "replay", str(path)], capture_output=True, text=True
        )
        assert done.returncode == 0, done.stderr
        assert f"Fingerabdruck nachgespielt:     {sitzung['fingerabdruck']}" in done.stdout
        assert "Ergebnis: identisch." in done.stdout
    # a tampered recording is noticed
    sitzung["eingaben"][2]["t"] = 62.0
    path.write_text(json.dumps(sitzung), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-m", "tally.cli", "replay", str(path)], capture_output=True, text=True
    )
    assert done.returncode == 1
    assert "WEICHT AB" in done.stdout


def test_h4_3_a_truly_live_session_with_a_slow_model_replays_exactly():
    """Real threads and real waiting: the simulation runs at 100x while the model takes its time."""
    leitstand = _leitstand(delay_s=0.15)
    leitstand.setze_tempo(100.0)
    leitstand.starte(takt_s=0.01)
    try:
        time.sleep(0.05)
        _post(leitstand, "/api/ziel", {"text": "Halle 2 bis heute Abend leer räumen"})
        time.sleep(0.6)
        _post(leitstand, "/api/ausfall", {"robot": "mule-2", "art": "fatal"})
        _post(leitstand, "/api/ziel", {"text": "K8 ausschleusen."})
        time.sleep(0.5)
        offen = [f for f in leitstand.zustand()["freigaben"] if f["status"] == "offen"]
        if offen:
            _post(leitstand, "/api/erlaubnis", {"id": offen[0]["id"], "erteilt": True, "wer": "Mira"})
        time.sleep(0.5)
    finally:
        leitstand.stoppe()
    sitzung = leitstand.sitzung()
    assert sitzung["ende_t"] > 100.0  # simulated minutes passed in under two real seconds
    assert len(sitzung["eingaben"]) >= 5
    request, answer = sitzung["eingaben"][0], sitzung["eingaben"][1]
    assert answer["t"] > request["t"]  # the world moved on while the model was thinking
    again = spiele_nach(json.loads(json.dumps(sitzung)))
    assert again.fingerabdruck() == sitzung["fingerabdruck"]
    assert audit.occupancy_violations(again.mission.scene.trace, again.mission.scene.site.to_dict()) == []


def test_replay_rejects_recordings_it_does_not_understand():
    with pytest.raises(EingabeFehler, match="unbekannte Sitzungs-Version"):
        spiele_nach({"version": 99})
    with pytest.raises(EingabeFehler, match="unbekannte Eingabe"):
        spiele_nach({"version": 1, "seed": 0, "ende_t": 1.0, "eingaben": [{"art": "zauber", "t": 0.5}]})


def test_a_goal_that_no_longer_fits_the_situation_is_asked_back_not_half_executed():
    leitstand = _leitstand()
    _post(leitstand, "/api/ziel", {"text": "K8 ausschleusen."})
    _wait_for_planner(leitstand)
    _post(leitstand, "/api/ziel", {"text": "K8 ausschleusen."})  # the same crate again
    _wait_for_planner(leitstand)
    zustand = leitstand.zustand()
    assert len(zustand["tasks"]) == 1
    assert zustand["planung"]["status"] == "rueckfrage"
    assert zustand["logbook"][-1]["satz"] == (
        "Ziel nicht angenommen: „K8 ausschleusen.“; es wird nichts ausgeführt, weil K8 bereits von Aufgabe T1 "
        "bewegt wird."
    )
    assert spiele_nach(leitstand.sitzung()).fingerabdruck() == leitstand.fingerabdruck()
