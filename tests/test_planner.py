"""The planner without any model: the fixed checks, recorded answers, and the second try."""

from __future__ import annotations

import json
import re

import pytest

from tally.planner.modell import (
    Aufnahme,
    Kassette,
    KassetteFehlt,
    ModellFehler,
    OllamaBackend,
    Wiedergabe,
    request_key,
)
from tally.planner.plan import ANTWORT_SCHEMA, PlanFehler, Weltwissen, gleicher_plan, lies_antwort, pruefe
from tally.planner.planer import Planer

WELT = Weltwissen(
    zonen={
        "Halle 1": "Halle",
        "Halle 2": "Halle",
        "Lager": "Lager",
        "Schleuse": "Ausgang",
        "Werkstatt": "Werkstatt",
    },
    kisten={"K1": "Halle 2", "K2": "Halle 2", "K3": "Lager", "K4": ""},
)


def _antwort(*schritte, verstanden=True, rueckfrage="", frist=""):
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


class Skript:
    """A stand-in model that answers from a list and remembers what it was asked."""

    def __init__(self, *antworten):
        self.antworten = list(antworten)
        self.requests = []

    def chat(self, request):
        self.requests.append(request)
        return self.antworten.pop(0)


def test_a_valid_plan_passes_the_checks_and_is_reduced_to_what_defines_it():
    roh = lies_antwort(
        _antwort(
            {"aktion": "raeumen", "von": "Halle 2", "nach": "Lager"},
            {"aktion": "bringen", "kiste": "K3", "nach": " Werkstatt "},
            {"aktion": "pruefen", "zone": "Halle 1", "riskant": True, "risiko_grund": "eng"},
        )
    )
    schritte = pruefe(roh, WELT)
    assert [s.kurz() for s in schritte] == [
        {"aktion": "raeumen", "von": "Halle 2", "nach": "Lager"},
        {"aktion": "bringen", "kiste": "K3", "nach": "Werkstatt"},
        {"aktion": "pruefen", "zone": "Halle 1"},
    ]
    assert [s.text() for s in schritte] == [
        "Halle 2 räumen, alles nach Lager",
        "K3 nach Werkstatt bringen",
        "Halle 1 kontrollieren",
    ]
    assert (schritte[2].riskant_laut_modell, schritte[2].risiko_grund) == (True, "eng")
    assert gleicher_plan(
        schritte, [schritte[2].kurz(), schritte[0].kurz(), schritte[1].kurz()]
    )  # order is free
    assert not gleicher_plan(schritte, [schritte[0].kurz()])


@pytest.mark.parametrize(
    ("schritte", "meldung"),
    [
        ([{"aktion": "raeumen", "von": "Halle 7", "nach": "Lager"}], "den unbekannten Ort Halle 7"),
        ([{"aktion": "raeumen", "von": "Halle 2", "nach": ""}], "den unbekannten Ort (leer)"),
        ([{"aktion": "raeumen", "von": "Lager", "nach": "Lager"}], "in sich selbst räumen"),
        ([{"aktion": "raeumen", "von": "Halle 2", "nach": "Parkplatz"}], "den unbekannten Ort Parkplatz"),
        ([{"aktion": "bringen", "kiste": "K99", "nach": "Lager"}], "die unbekannte Kiste K99"),
        ([{"aktion": "bringen", "kiste": "K3", "nach": "Lager"}], "wo sie schon liegt"),
        ([{"aktion": "bringen", "kiste": "K4", "nach": "Lager"}], "gerade auf einem Roboter liegt"),
        (
            [
                {"aktion": "bringen", "kiste": "K1", "nach": "Lager"},
                {"aktion": "bringen", "kiste": "K1", "nach": "Halle 1"},
            ],
            "K1 in Schritt 1 und 2 bewegt",
        ),
        (
            [
                {"aktion": "raeumen", "von": "Halle 2", "nach": "Lager"},
                {"aktion": "bringen", "kiste": "K1", "nach": "Halle 1"},
            ],
            "zugleich ihre Zone räumt",
        ),
        (
            [
                {"aktion": "raeumen", "von": "Halle 2", "nach": "Lager"},
                {"aktion": "raeumen", "von": "Halle 2", "nach": "Halle 1"},
            ],
            "zweimal räumt",
        ),
        ([{"aktion": "pruefen", "zone": "Mars"}], "den unbekannten Ort Mars"),
        ([], "keinen Schritt enthält"),
    ],
)
def test_plans_that_name_things_that_do_not_exist_or_contradict_themselves_are_refused(schritte, meldung):
    with pytest.raises(PlanFehler, match=re.escape(meldung)):
        pruefe(lies_antwort(_antwort(*schritte)), WELT)


def test_answers_in_the_wrong_form_are_refused():
    for text in (
        "kein JSON",
        '{"verstanden": "vielleicht"}',
        '{"verstanden": true, "schritte": [{"aktion": "fliegen"}]}',
    ):
        with pytest.raises(PlanFehler, match="nicht die verlangte Form"):
            lies_antwort(text)
    with pytest.raises(PlanFehler, match="nicht verstanden markiert"):
        pruefe(lies_antwort(_antwort(verstanden=False)), WELT)
    required = ANTWORT_SCHEMA["properties"]["schritte"]["items"]["required"]
    assert set(required) == set(ANTWORT_SCHEMA["properties"]["schritte"]["items"]["properties"])


def test_the_request_is_fixed_temperature_zero_seeded_schema_bound_and_stable():
    planer = Planer(Skript(), "qwen3:8b")
    request = planer.request("Räum Halle 2 leer.", WELT)
    assert request["options"]["temperature"] == 0
    assert request["options"]["seed"] == 42
    assert request["think"] is False
    assert request["format"] == ANTWORT_SCHEMA
    assert request["messages"][-1] == {"role": "user", "content": 'Ziel: "Räum Halle 2 leer."'}
    assert "Halle 2: K1, K2" in request["messages"][0]["content"]
    assert request_key(request) == request_key(planer.request("  Räum Halle 2 leer.  ", WELT))
    assert request_key(request) != request_key(planer.request("Räum Halle 1 leer.", WELT))
    assert request_key(request) != request_key(
        Planer(Skript(), "qwen3:4b").request("Räum Halle 2 leer.", WELT)
    )
    assert request_key(request) != request_key(
        Planer(Skript(), "qwen3:8b", seed=7).request("Räum Halle 2 leer.", WELT)
    )


def test_an_accepted_plan_needs_one_question_and_keeps_the_deadline():
    model = Skript(
        _antwort({"aktion": "raeumen", "von": "Halle 2", "nach": "Lager"}, frist="bis heute Abend")
    )
    ergebnis = Planer(model).plane("Halle 2 bis heute Abend leer räumen", WELT)
    assert ergebnis.verstanden
    assert (ergebnis.frist, ergebnis.grund, len(ergebnis.versuche)) == ("bis heute Abend", "", 1)
    assert ergebnis.erste_antwort_gueltig
    assert len(model.requests) == 1


def test_a_refused_plan_gets_one_second_try_with_the_reason_as_a_hint():
    model = Skript(
        _antwort({"aktion": "raeumen", "von": "Halle 7", "nach": "Lager"}),
        _antwort({"aktion": "raeumen", "von": "Halle 2", "nach": "Lager"}),
    )
    ergebnis = Planer(model).plane("Räum die Halle.", WELT)
    assert ergebnis.verstanden
    assert [v.fehler for v in ergebnis.versuche] == [
        "Schritt 1 im Feld 'von' den unbekannten Ort Halle 7 nennt",
        None,
    ]
    hint = model.requests[1]["messages"][-1]["content"]
    assert (
        "Das wurde nicht angenommen, weil Schritt 1 im Feld 'von' den unbekannten Ort Halle 7 nennt" in hint
    )
    assert model.requests[1]["messages"][-2]["role"] == "assistant"


def test_two_refused_plans_mean_not_understood_and_nothing_to_execute():
    bad = _antwort({"aktion": "bringen", "kiste": "K99", "nach": "Lager"})
    model = Skript(bad, bad)
    ergebnis = Planer(model).plane("Bring K99 ins Lager.", WELT)
    assert not ergebnis.verstanden
    assert ergebnis.schritte == []
    assert ergebnis.grund == "Schritt 1 die unbekannte Kiste K99 nennt"
    assert (
        ergebnis.rueckfrage
        == "Der Plan wurde nicht angenommen, weil Schritt 1 die unbekannte Kiste K99 nennt."
    )
    assert len(model.requests) == 2


def test_the_models_own_not_understood_is_final_and_an_empty_goal_never_reaches_the_model():
    model = Skript(_antwort(verstanden=False, rueckfrage="Welche Halle?"))
    ergebnis = Planer(model).plane("Räum auf.", WELT)
    assert (ergebnis.verstanden, ergebnis.rueckfrage, len(model.requests)) == (False, "Welche Halle?", 1)
    assert ergebnis.grund == "das Sprachmodell es nicht in Schritte übersetzen konnte (Welche Halle?)"
    silent = Skript()
    assert Planer(silent).plane("   ", WELT).grund == "kein Ziel eingegeben wurde"
    assert silent.requests == []


def test_recorded_answers_are_replayed_and_a_missing_one_is_an_error_not_a_network_call(tmp_path):
    path = tmp_path / "kassette.json"
    answer = _antwort({"aktion": "pruefen", "zone": "Lager"})
    recorder = Aufnahme(Skript(answer), Kassette(path))
    planer = Planer(recorder)
    first = planer.plane("Prüf das Lager.", WELT)
    recorder.kassette.save()
    assert first.verstanden
    assert len(Kassette(path)) == 1
    replay = Planer(Wiedergabe(Kassette(path)))
    again = replay.plane("Prüf das Lager.", WELT)
    assert [s.kurz() for s in again.schritte] == [s.kurz() for s in first.schritte]
    assert again.versuche[0].antwort == first.versuche[0].antwort
    with pytest.raises(KassetteFehlt, match=r"keine gespeicherte Antwort in kassette\.json"):
        replay.plane("Prüf die Werkstatt.", WELT)
    with pytest.raises(KassetteFehlt):
        Planer(Wiedergabe(Kassette(path)), "qwen3:4b").plane(
            "Prüf das Lager.", WELT
        )  # other model, other key
    # recording reuses what is on the cassette instead of asking again
    reuse = Aufnahme(Skript(), Kassette(path))
    assert Planer(reuse).plane("Prüf das Lager.", WELT).verstanden


def test_an_unreachable_ollama_is_reported_clearly():
    backend = OllamaBackend("http://127.0.0.1:9", timeout_s=2.0)
    with pytest.raises(ModellFehler, match="nicht erreichbar"):
        backend.chat({"model": "x", "messages": []})
    with pytest.raises(ModellFehler, match="nicht erreichbar"):
        backend.version()
