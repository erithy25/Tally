"""Phase 6: the measurement of seconds per goal on a graphics card (docs/phasen/phase-6-vorab.md).

No language model runs here and no connection is opened. A stand-in server answers from the recorded answers
of phase 3 and a stand-in clock makes every question take a chosen time, so the tests check the bookkeeping:
what counts, how the percentile is taken, and when H6.1 and H6.2 are decided at all.
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from typing import Any

import pytest

from tally.experiments import phase6
from tally.experiments.phase3 import kassette_fuer, lade_ziele, standard_welt
from tally.experiments.phase6 import (
    DURCHLAEUFE,
    fasse_zusammen,
    fremde_herkunft,
    gpu_anteil,
    messe,
    perzentil,
)
from tally.planner.modell import ModellFehler, OllamaBackend
from tally.planner.planer import HAUPTMODELL

ZIELE = lade_ziele("test")
WELT = standard_welt()


class Uhr:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


class Server:
    """Answers from the recorded answers; every question advances the clock by ``dauer(question number)``."""

    def __init__(self, uhr: Uhr, *, dauer=lambda n: 2.0, vram: int = 100, stirbt_bei: int | None = None):
        self.uhr = uhr
        self.dauer = dauer
        self.vram = vram
        self.stirbt_bei = stirbt_bei
        self.kassette = kassette_fuer(HAUPTMODELL)
        self.fragen = 0
        self.entladen: list[str] = []
        self.last_stats: dict[str, Any] = {}

    def chat(self, request):
        self.fragen += 1
        if self.fragen == self.stirbt_bei:
            raise ModellFehler("Ollama unter http://127.0.0.1:11434 ist nicht erreichbar: test")
        self.uhr.t += self.dauer(self.fragen)
        self.last_stats = {"eval_count": 80, "eval_duration": 1_600_000_000, "load_duration": 4_000_000_000}
        antwort = self.kassette.get(request)
        assert antwort is not None
        return antwort

    def version(self) -> str:
        return "0.0-test"

    def geladen(self):
        return [
            {"name": HAUPTMODELL, "model": HAUPTMODELL, "digest": "abc", "size": 100, "size_vram": self.vram}
        ]

    def zeige(self, modell: str):
        return {"details": {"quantization_level": "Q4_K_M"}, "capabilities": ["completion", "thinking"]}

    def entlade(self, modell: str) -> None:
        self.entladen.append(modell)


def _rows(sekunden: list[float], ziele: int = 30) -> list[dict[str, Any]]:
    return [
        {
            "durchlauf": index // ziele + 1,
            "nr": index % ziele + 1,
            "sekunden": wert,
            "richtig": True,
            "verstanden": True,
            "versuche": 1,
            "ausgabe_tokens": 80,
            "tokens_pro_s": 50.0,
            "wie_kassette": True,
            "denktext_zeichen": 0,
            "antwort": "{}",
        }
        for index, wert in enumerate(sekunden)
    ]


def test_the_percentile_is_the_nearest_rank():
    assert perzentil([float(n) for n in range(1, 601)], 95) == 570.0  # the 570th of 600, as pre-registered
    assert perzentil([3.0, 1.0, 2.0], 50) == 2.0
    assert perzentil([7.0], 95) == 7.0
    assert perzentil([1.0, 2.0], 100) == 2.0
    with pytest.raises(ValueError, match="at least one"):
        perzentil([], 95)
    with pytest.raises(ValueError, match="prozent"):
        perzentil([1.0], 0)


def test_the_share_in_video_memory_is_read_for_the_asked_model_only():
    geladen = [
        {"name": "anderes:1b", "size": 10, "size_vram": 10},
        {"name": "qwen3:8b", "size": 200, "size_vram": 150},
    ]
    assert gpu_anteil(geladen, "qwen3:8b") == 0.75
    assert gpu_anteil(geladen, "anderes:1b") == 1.0
    assert gpu_anteil(geladen, "qwen3:4b") is None
    assert gpu_anteil([{"name": "qwen3:8b", "size": 0, "size_vram": 0}], "qwen3:8b") is None
    assert gpu_anteil([{"name": "qwen3:8b"}], "qwen3:8b") is None


def test_the_pre_registered_run_asks_600_questions_after_one_cold_start_and_decides_both_hypotheses():
    uhr = Uhr()
    server = Server(uhr, dauer=lambda n: 9.0 if n == 1 else 2.0)
    kassette = kassette_fuer(HAUPTMODELL)
    vorher = kassette.path.read_bytes()
    ergebnis = messe(server, HAUPTMODELL, ZIELE, WELT, kassette=kassette, zeit=uhr)
    summary = ergebnis["summary"]
    assert server.entladen == [HAUPTMODELL]  # unloaded once, before the cold start
    assert server.fragen == 1 + DURCHLAEUFE * 30
    assert ergebnis["kaltstart"] == {"sekunden": 9.0, "davon_laden_s": 4.0}  # reported, not among the 600
    assert summary["messungen"] == len(ergebnis["rows"]) == 600
    assert (summary["sekunden_median"], summary["sekunden_p95"], summary["sekunden_max"]) == (2.0, 2.0, 2.0)
    assert summary["h6_1_median_unter_schwelle"] == summary["h6_2_p95_unter_schwelle"] == "bestätigt"
    assert summary["gueltig_als_gpu_messung"]
    assert summary["vollstaendig_wie_festgelegt"]
    assert summary["richtig_je_durchlauf"] == [30] * DURCHLAEUFE
    assert summary["falsch"] == []
    assert summary["ziele_mit_immer_gleicher_antwort"] == 30
    assert summary["wie_kassette_in_durchlauf_1"] == 30
    assert (
        summary["anfragen_wie_phase_3_in_durchlauf_1"] == 30
    )  # byte-identical requests, think=false included
    assert summary["antworten_mit_denktext"] == 0
    assert ergebnis["umgebung"]["denkmodus"]["think_in_der_anfrage"] is False
    assert ergebnis["umgebung"]["denkmodus"]["denktext_im_kaltstart_zeichen"] == 0
    assert ergebnis["umgebung"]["herkunft"]["lokal"] is True
    assert summary["tokens_pro_s_median"] == 50.0
    assert summary["faktor_gegen_cpu_median"] == 9.1
    assert ergebnis["abgebrochen"] is None
    assert ergebnis["umgebung"]["seed"] == 42
    assert ergebnis["umgebung"]["ollama"] == "0.0-test"
    assert kassette.path.read_bytes() == vorher  # recorded answers are compared, never rewritten
    json.dumps(ergebnis, ensure_ascii=False)  # the whole result is plain data


def test_a_slow_card_refutes_both_hypotheses():
    uhr = Uhr()
    ergebnis = messe(Server(uhr, dauer=lambda n: 5.0), HAUPTMODELL, ZIELE, WELT, zeit=uhr)
    summary = ergebnis["summary"]
    assert summary["sekunden_median"] == 5.0  # exactly the threshold is not below it
    assert summary["h6_1_median_unter_schwelle"] == summary["h6_2_p95_unter_schwelle"] == "widerlegt"
    assert summary["unter_schwelle"] == 0
    assert summary["wie_kassette_in_durchlauf_1"] == 0  # no cassette given, nothing to compare with


def test_h6_2_turns_on_the_570th_value():
    schnell, langsam = 2.0, 6.0
    summary = fasse_zusammen(_rows([schnell] * 570 + [langsam] * 30), ziele=30, durchlaeufe=20, gueltig=True)
    assert (summary["h6_1_median_unter_schwelle"], summary["h6_2_p95_unter_schwelle"]) == (
        "bestätigt",
        "bestätigt",
    )
    summary = fasse_zusammen(_rows([schnell] * 569 + [langsam] * 31), ziele=30, durchlaeufe=20, gueltig=True)
    assert (summary["h6_1_median_unter_schwelle"], summary["h6_2_p95_unter_schwelle"]) == (
        "bestätigt",
        "widerlegt",
    )
    assert summary["unter_schwelle"] == 569
    assert summary["langsamste_ziele"][0]["sekunden_median"] == 2.0  # per goal, the slow ones are a minority


def test_only_the_complete_valid_run_decides():
    sekunden = [2.0] * 600
    assert (
        fasse_zusammen(_rows(sekunden), ziele=30, durchlaeufe=20, gueltig=False)["h6_1_median_unter_schwelle"]
        == "nicht entschieden"
    )
    kurz = fasse_zusammen(_rows(sekunden[:60]), ziele=30, durchlaeufe=2, gueltig=True)
    assert kurz["h6_1_median_unter_schwelle"] == kurz["h6_2_p95_unter_schwelle"] == "nicht entschieden"
    assert not kurz["vollstaendig_wie_festgelegt"]
    with pytest.raises(ValueError, match="no measurements"):
        fasse_zusammen([], ziele=30, durchlaeufe=20, gueltig=True)


def test_a_model_that_is_not_fully_in_video_memory_is_not_measured_as_gpu():
    uhr = Uhr()
    server = Server(uhr, vram=60)
    with pytest.raises(ModellFehler, match="nicht vollständig im Grafikspeicher \\(60%\\)"):
        messe(server, HAUPTMODELL, ZIELE, WELT, zeit=uhr)
    assert server.fragen == 1  # only the cold start was asked
    erzwungen = messe(server, HAUPTMODELL, ZIELE, WELT, durchlaeufe=1, auch_ohne_gpu=True, zeit=uhr)
    assert erzwungen["summary"]["messungen"] == 30
    assert not erzwungen["summary"]["gueltig_als_gpu_messung"]
    assert erzwungen["summary"]["h6_1_median_unter_schwelle"] == "nicht entschieden"
    assert erzwungen["umgebung"]["gpu_anteil_nach_laden"] == 0.6


def test_a_cloud_model_is_refused_before_anything_is_asked():
    uhr = Uhr()
    server = Server(uhr)
    server.zeige = lambda modell: {"remote_host": "https://ollama.com:443", "remote_model": "qwen3:8b"}  # type: ignore[method-assign]
    with pytest.raises(ModellFehler, match="nicht auf diesem Rechner gerechnet \\(remote_host="):
        messe(server, HAUPTMODELL, ZIELE, WELT, zeit=uhr)
    assert (server.fragen, server.entladen) == (0, [])
    assert fremde_herkunft("qwen3:8b", {"details": {}, "remote_host": ""}) == []
    assert fremde_herkunft("qwen3-coder:480b-cloud", {}) == [
        "Name 'qwen3-coder:480b-cloud' bezeichnet ein Cloud-Modell"
    ]


def test_thinking_text_despite_think_false_stops_the_run_or_makes_it_invalid():
    class Denker(Server):
        def __init__(self, uhr: Uhr, denkt_bei: int) -> None:
            super().__init__(uhr)
            self.denkt_bei = denkt_bei

        def chat(self, request):
            antwort = super().chat(request)
            self.last_stats["denktext_zeichen"] = 120 if self.fragen == self.denkt_bei else 0
            return antwort

    uhr = Uhr()
    server = Denker(uhr, denkt_bei=1)
    with pytest.raises(ModellFehler, match="trotz think=false Denktext geliefert \\(120 Zeichen\\)"):
        messe(server, HAUPTMODELL, ZIELE, WELT, zeit=uhr)
    assert server.fragen == 1  # stopped after the cold start
    uhr = Uhr()
    summary = messe(Denker(uhr, denkt_bei=40), HAUPTMODELL, ZIELE, WELT, zeit=uhr)["summary"]
    assert summary["antworten_mit_denktext"] == 1
    assert not summary["gueltig_als_gpu_messung"]
    assert summary["h6_1_median_unter_schwelle"] == "nicht entschieden"


def test_a_server_that_dies_midway_keeps_what_was_measured_and_decides_nothing():
    uhr = Uhr()
    server = Server(uhr, stirbt_bei=1 + 30 + 5)  # cold start, pass 1, then the fifth goal of pass 2
    ergebnis = messe(server, HAUPTMODELL, ZIELE, WELT, zeit=uhr)
    assert ergebnis["abgebrochen"].startswith("in Durchlauf 2: Ollama unter")
    assert ergebnis["summary"]["messungen"] == 30  # the broken pass is dropped whole
    assert ergebnis["summary"]["h6_1_median_unter_schwelle"] == "nicht entschieden"
    assert not ergebnis["summary"]["gueltig_als_gpu_messung"]


def test_a_second_try_counts_into_the_time_of_its_goal():
    class Skript(Server):
        """The first answer to the measured goal is not JSON; the second try gets the recorded answer."""

        def chat(self, request):
            self.fragen += 1
            self.uhr.t += 2.0
            self.last_stats = {"eval_count": 40, "eval_duration": 1_000_000_000}
            if self.fragen == 2:
                return "kein JSON"
            return self.kassette.get({**request, "messages": request["messages"][:2]})

    uhr = Uhr()
    ergebnis = messe(
        Skript(uhr),
        HAUPTMODELL,
        [ZIELE[0]],
        WELT,
        durchlaeufe=1,
        kassette=kassette_fuer(HAUPTMODELL),
        zeit=uhr,
    )
    (row,) = ergebnis["rows"]
    assert (row["versuche"], row["sekunden"], row["ausgabe_tokens"], row["tokens_pro_s"]) == (
        2,
        4.0,
        80,
        40.0,
    )
    assert row["richtig"]
    assert row["wie_kassette"] is False
    assert ergebnis["summary"]["zweiter_versuch_noetig"] == 1


def test_without_ollama_the_command_fails_clearly_and_writes_nothing(tmp_path, capsys):
    ausgabe = tmp_path / "phase6.json"
    assert phase6.main(["--ausgabe", str(ausgabe), "--durchlaeufe", "1"]) == 1
    assert not ausgabe.exists()
    assert "nicht erreichbar" in capsys.readouterr().err


def test_the_command_writes_utf8_json_and_reports_the_verdict(tmp_path, capsys, monkeypatch):
    uhr = Uhr()
    monkeypatch.setattr(phase6, "OllamaBackend", lambda host: Server(uhr))
    monkeypatch.setattr(phase6.time, "perf_counter", uhr)
    ausgabe = tmp_path / "daten" / "phase6.json"
    assert phase6.main(["--ausgabe", str(ausgabe)]) == 0
    ergebnis = json.loads(ausgabe.read_bytes().decode("utf-8"))
    assert ergebnis["summary"]["messungen"] == 600
    assert ergebnis["summary"]["h6_2_p95_unter_schwelle"] == "bestätigt"
    assert b"\r\n" not in ausgabe.read_bytes()
    assert "H6.1 bestätigt, H6.2 bestätigt" in capsys.readouterr().err


class _Antwort(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_the_ollama_back_end_reads_load_state_timings_and_error_texts(monkeypatch):
    gesehen: list[tuple[str, str, Any]] = []
    antworten = {
        "/api/chat": {
            "message": {"content": "{}"},
            "total_duration": 9,
            "load_duration": 1,
            "prompt_eval_count": 600,
            "prompt_eval_duration": 2,
            "eval_count": 80,
            "eval_duration": 5,
            "done": True,
        },
        "/api/ps": {"models": [{"name": "qwen3:8b", "size": 6, "size_vram": 6}, "kaputt"]},
        "/api/generate": {"done": True},
        "/api/show": {"details": {"quantization_level": "Q4_K_M"}, "capabilities": ["completion"]},
        "/api/version": {"version": "1.2.3"},
    }

    def urlopen(request, timeout):
        pfad = request.full_url.removeprefix("http://127.0.0.1:11434")
        gesehen.append(
            (request.get_method(), pfad, None if request.data is None else json.loads(request.data))
        )
        if pfad == "/api/generate" and json.loads(request.data)["model"] == "fehlt":
            raise urllib.error.HTTPError(
                request.full_url, 404, "Not Found", {}, io.BytesIO(b'{"error": "model \'fehlt\' not found"}')
            )
        return _Antwort(json.dumps(antworten[pfad]).encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    backend = OllamaBackend()
    assert backend.chat({"model": "qwen3:8b", "messages": []}) == "{}"
    assert backend.last_stats == {
        "total_duration": 9,
        "load_duration": 1,
        "prompt_eval_count": 600,
        "prompt_eval_duration": 2,
        "eval_count": 80,
        "eval_duration": 5,
        "denktext_zeichen": 0,
    }
    antworten["/api/chat"]["message"]["thinking"] = "Hm, Halle 2"
    backend.chat({"model": "qwen3:8b", "messages": []})
    assert backend.last_stats["denktext_zeichen"] == 11
    assert backend.zeige("qwen3:8b")["details"] == {"quantization_level": "Q4_K_M"}
    assert backend.geladen() == [{"name": "qwen3:8b", "size": 6, "size_vram": 6}]
    assert backend.version() == "1.2.3"
    backend.entlade("qwen3:8b")
    assert gesehen[-1] == ("POST", "/api/generate", {"model": "qwen3:8b", "keep_alive": 0, "stream": False})
    assert gesehen[0][:2] == ("POST", "/api/chat")
    assert gesehen[0][2]["stream"] is False
    assert gesehen[2] == ("POST", "/api/show", {"model": "qwen3:8b"})
    assert gesehen[3] == ("GET", "/api/ps", None)
    with pytest.raises(ModellFehler, match="Ollama meldet: model 'fehlt' not found"):
        backend.entlade("fehlt")
