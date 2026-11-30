"""Phase 8: a screen for strangers. Criteria H8.4 (e), H8.5 and H8.6 of docs/phasen/phase-8-vorab.md, and
the parts of H8.4 that need no browser.

H8.1 to H8.4 in a real browser (names on the map, hover box, legend, no technical words, loading bar with a
stand-in Ollama) are tested in test_bildschirm.py. H8.8 is decided by a person, not by a test.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest

from tally import cli
from tally.experiments.phase3 import kassette_fuer
from tally.planner.modell import ModellFehler, OllamaBackend, Wiedergabe, request_key
from tally.planner.planer import HAUPTMODELL, Planer
from tally.web.leitstand import EingabeFehler, Leitstand
from tally.web.server import handle

ROOT = Path(__file__).resolve().parent.parent
BAT = ROOT / "Tally starten.bat"
PLAN = json.dumps(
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
    def __init__(self) -> None:
        self.requests: list[dict] = []

    def chat(self, request):
        self.requests.append(request)
        return PLAN


class Uhr:
    """A clock the test moves by hand."""

    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


def _zustand(leitstand) -> dict:
    return json.loads(handle(leitstand, "GET", "/api/zustand")[2])


def _aufzeichner(monkeypatch) -> tuple[OllamaBackend, list[tuple[str, dict | None]]]:
    """An Ollama back end whose calls are written down instead of sent."""
    backend = OllamaBackend(keep_alive=-1)
    calls: list[tuple[str, dict | None]] = []

    def hole(pfad, body=None, *, timeout_s=None):
        calls.append((pfad, body))
        return {"message": {"content": PLAN}, "done": True}

    monkeypatch.setattr(backend, "_hole", hole)
    return backend, calls


# --------------------------------------------------------------------------------------------- H8.4
def test_h8_4_loading_asks_ollama_for_the_model_without_a_question_and_keeps_it_loaded(monkeypatch):
    backend, calls = _aufzeichner(monkeypatch)
    backend.lade("qwen3:8b")
    assert calls == [("/api/generate", {"model": "qwen3:8b", "stream": False, "keep_alive": -1})]


def test_h8_4_keep_alive_travels_with_every_question_but_is_not_part_of_the_recorded_request(monkeypatch):
    backend, calls = _aufzeichner(monkeypatch)
    planer = Planer(backend, HAUPTMODELL)
    leitstand = Leitstand(0, planer=planer)
    welt = leitstand.mission.dispatcher.weltwissen()
    ergebnis = planer.plane("Halle 2 bis heute Abend leer räumen", welt)
    assert ergebnis.verstanden
    (pfad, gesendet), *_ = calls
    assert pfad == "/api/chat"
    assert gesendet["keep_alive"] == -1  # the model stays in memory after the answer
    assert gesendet["think"] is False  # as in phase 3, unchanged
    assert gesendet["model"] == "qwen3:8b"
    request = ergebnis.versuche[0].request
    assert "keep_alive" not in request
    assert "stream" not in request
    # ... so the request is, character for character, the one whose answer was recorded in phase 3
    assert kassette_fuer(HAUPTMODELL).get(request) is not None
    assert request_key(request) == request_key(
        {k: v for k, v in gesendet.items() if k not in ("keep_alive", "stream")}
    )


def test_h8_4e_all_thirty_test_goals_still_find_their_recorded_answer():
    ziele = json.loads(
        (ROOT / "src" / "tally" / "planner" / "data" / "testziele.json").read_text(encoding="utf-8")
    )
    ziele = ziele["ziele"] if isinstance(ziele, dict) else ziele
    assert len(ziele) == 30
    planer = Planer(Wiedergabe(kassette_fuer(HAUPTMODELL)), HAUPTMODELL)
    welt = Leitstand(0).mission.dispatcher.weltwissen()
    for ziel in ziele:
        planer.plane(ziel["text"] if isinstance(ziel, dict) else ziel, welt)  # raises KassetteFehlt if not


def test_h8_4_while_the_model_loads_the_screen_shows_progress_and_takes_no_goal():
    skript, uhr = Skript(), Uhr()
    leitstand = Leitstand(0, planer=Planer(skript, "qwen3:8b"))
    assert _zustand(leitstand)["modellLaden"]["status"] == "bereit"  # nobody asked for loading: no bar
    gesehen: dict = {}

    def lader() -> None:
        gesehen["start"] = _zustand(leitstand)["modellLaden"]
        uhr.t += 30.0
        gesehen["mitte"] = _zustand(leitstand)["modellLaden"]
        with pytest.raises(EingabeFehler, match="Das Sprachmodell wird noch geladen"):
            leitstand.ziel("Halle 2 räumen")
        uhr.t += 300.0  # much longer than expected: the bar must not claim it is done
        gesehen["spaet"] = _zustand(leitstand)["modellLaden"]

    assert leitstand.lade_modell_einmal(lader, erwartet_s=90.0, clock=uhr) is True
    assert gesehen["start"] == {
        "status": "laedt",
        "meldung": "",
        "erwartet_s": 90.0,
        "seit_s": 0.0,
        "anteil": 0.0,
    }
    assert (gesehen["mitte"]["seit_s"], gesehen["mitte"]["anteil"]) == (30.0, 0.333)
    assert (gesehen["spaet"]["seit_s"], gesehen["spaet"]["anteil"]) == (330.0, 0.95)
    fertig = _zustand(leitstand)["modellLaden"]
    assert (fertig["status"], fertig["anteil"], fertig["meldung"]) == ("bereit", 1.0, "")
    assert skript.requests == []  # nothing was asked while loading
    assert leitstand.ziel("Halle 2 räumen") == 1  # and now goals are taken
    for thread in leitstand._planer_threads:
        thread.join(timeout=10.0)
    assert len(_zustand(leitstand)["tasks"]) == 9


# --------------------------------------------------------------------------------------------- H8.5
@pytest.mark.parametrize(
    ("fehler", "satz"),
    [
        (
            "Ollama unter http://127.0.0.1:11434 ist nicht erreichbar: [Errno 111] Connection refused",
            "Das Sprachmodell ist nicht erreichbar: Ollama läuft nicht. Bitte Ollama starten; "
            "Tally versucht es alle paar Sekunden erneut.",
        ),
        (
            "Ollama meldet: model 'qwen3:8b' not found",
            "Das Sprachmodell qwen3:8b ist auf diesem Rechner noch nicht vorhanden. Bitte einmal mit Internet "
            "„ollama pull qwen3:8b“ ausführen; Tally versucht es alle paar Sekunden erneut.",
        ),
    ],
)
def test_h8_5_a_missing_model_is_explained_in_one_sentence_with_what_to_do(fehler, satz):
    leitstand = Leitstand(0, planer=Planer(Skript(), "qwen3:8b"))

    def lader() -> None:
        raise ModellFehler(fehler)

    assert leitstand.lade_modell_einmal(lader) is False
    laden = _zustand(leitstand)["modellLaden"]
    assert (laden["status"], laden["meldung"]) == ("fehler", satz)
    status, _, body = handle(leitstand, "POST", "/api/ziel", json.dumps({"text": "Halle 2 räumen"}).encode())
    assert (status, json.loads(body)) == (400, {"fehler": satz})
    assert _zustand(leitstand)["tasks"] == []


@pytest.mark.timeout(30)
def test_h8_5_tally_recovers_without_a_restart_once_ollama_is_there():
    leitstand = Leitstand(0, planer=Planer(Skript(), "qwen3:8b"))
    versuche: list[float] = []
    da = threading.Event()

    def lader() -> None:
        versuche.append(time.monotonic())
        if not da.is_set():
            raise ModellFehler("Ollama unter http://127.0.0.1:11434 ist nicht erreichbar: test")

    leitstand.lade_modell(lader, erwartet_s=1.0, pause_s=0.02)
    try:
        while len(versuche) < 3:
            time.sleep(0.01)
        assert _zustand(leitstand)["modellLaden"]["status"] in ("fehler", "laedt")
        assert "Ollama läuft nicht" in leitstand._laden["meldung"]
        da.set()  # somebody started Ollama
        while _zustand(leitstand)["modellLaden"]["status"] != "bereit":
            time.sleep(0.01)
    finally:
        leitstand.stoppe()
    assert _zustand(leitstand)["modellLaden"]["meldung"] == ""
    assert leitstand.ziel("Halle 2 räumen") == 1


def test_h8_5_with_recorded_answers_nothing_is_loaded_and_no_bar_is_shown(monkeypatch):
    gestartet: dict = {}

    def serve(leitstand, port, host, *, on_ready=None):
        gestartet.update(leitstand=leitstand, port=port, on_ready=on_ready)

    monkeypatch.setattr("tally.web.server.serve", serve)
    assert cli.main(["serve", "--wiedergabe", "--port", "8799"]) == 0
    leitstand = gestartet["leitstand"]
    assert leitstand._lade_thread is None
    assert _zustand(leitstand)["modellLaden"]["status"] == "bereit"
    assert gestartet["on_ready"] is None  # without --oeffnen no browser is opened


# --------------------------------------------------------------------------------------------- H8.6
def test_h8_6_the_start_file_for_windows_is_there_with_windows_line_ends_and_plain_characters():
    raw = BAT.read_bytes()
    assert raw.isascii()  # every Windows console shows it correctly, whatever its code page
    lines = raw.split(b"\r\n")
    assert len(lines) > 20
    assert b"\n" not in b"".join(lines)  # no bare line feed anywhere
    text = raw.decode("ascii")
    assert text.startswith("@echo off")
    assert 'cd /d "%~dp0"' in text  # works from wherever it is double-clicked
    assert "where uv" in text  # says what to do if uv is missing
    assert "where ollama" in text
    assert "tally serve --oeffnen %TALLY_MODUS%" in text
    assert 'set "TALLY_MODUS=--wiedergabe"' in text  # without Ollama: recorded answers, and it says so
    assert "pause" in text  # the window stays open, so an error can be read
    assert "*.bat text eol=crlf" in (ROOT / ".gitattributes").read_text(encoding="utf-8")


def test_h8_6_oeffnen_opens_the_address_of_the_control_room_in_the_browser(monkeypatch):
    geoeffnet: list[str] = []
    gestartet: dict = {}

    def serve(leitstand, port, host, *, on_ready=None):
        gestartet.update(port=port, host=host)
        assert on_ready is not None
        on_ready()  # the server calls this once it listens

    monkeypatch.setattr("tally.web.server.serve", serve)
    monkeypatch.setattr("webbrowser.open", lambda adresse: geoeffnet.append(adresse) or True)
    assert cli.main(["serve", "--wiedergabe", "--oeffnen", "--port", "8798"]) == 0
    assert geoeffnet == ["http://127.0.0.1:8798"]
    assert (gestartet["host"], gestartet["port"]) == ("127.0.0.1", 8798)


def test_h8_6_the_server_calls_on_ready_only_when_it_is_listening(monkeypatch):
    from tally.web import server

    order: list[str] = []

    class Fake:
        def serve_forever(self) -> None:
            order.append("serve")

        def server_close(self) -> None:
            order.append("close")

    monkeypatch.setattr(server, "make_server", lambda leitstand, port, host: order.append("bound") or Fake())
    leitstand = Leitstand(0)
    server.serve(leitstand, 8797, on_ready=lambda: order.append("ready"))
    assert order == ["bound", "ready", "serve", "close"]


# --------------------------------------------------------------------------------------------- H8.3
def test_h8_3_the_stored_logbook_keeps_its_own_words_only_the_screen_chooses():
    """The screen shows everyday words and a shorter view; the logbook itself must not change, or every
    recorded fingerprint would break."""
    source = (ROOT / "ui" / "src" / "App.tsx").read_text(encoding="utf-8")
    from tally.dispatch.logbook import EntryKind

    for kind in EntryKind:
        assert f'"{kind.value}"' in source or f"  {kind.value}:" in source, kind  # every kind has a word
    assert {kind.value for kind in EntryKind} >= {"Zuteilung", "Neuvergabe", "Sperrung", "Umleitung"}
