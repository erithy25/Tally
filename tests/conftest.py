"""Shared test helpers."""

from __future__ import annotations

import socket
from collections.abc import Callable, Iterable, Iterator, Mapping
from typing import Any

import jsonschema
import pytest

from tally.experiments.phase2 import measure
from tally.experiments.phase2b import VARIANTS
from tally.experiments.phase5 import ABNAHME
from tally.experiments.phase7 import AUFBAUTEN
from tally.experiments.phase9 import AUFBAUTEN as AUFBAUTEN_PHASE9
from tally.experiments.phase9b import AUFBAUTEN as AUFBAUTEN_PHASE9B
from tally.vda5050.schemas import SCHEMA_NAMES, load_schema


@pytest.fixture(scope="session")
def schema_errors() -> Callable[[Iterable[Mapping[str, Any]]], list[str]]:
    """Checks message events against the official VDA 5050 3.0.0 schemas; returns the problems found."""
    validators = {name: jsonschema.Draft202012Validator(load_schema(name)) for name in SCHEMA_NAMES}

    def check(events: Iterable[Mapping[str, Any]]) -> list[str]:
        problems: list[str] = []
        for event in events:
            if event["kind"] != "message" or not event["topic"].startswith("vda5050/"):
                continue
            name = event["topic"].rsplit("/", 1)[1]
            for error in validators[name].iter_errors(event["payload"]):
                problems.append(f"{event['topic']} @ {event['t']}: {error.message}")
        return problems

    return check


NETZ_VERSUCHE: list[str] = []  # every connection a test tried to open (all of them are refused)
NETZ_VERSUCHE_BEI_MESSUNG: dict[str, int] = {}  # variant -> connection attempts made while measuring it


@pytest.fixture(scope="session")
def measured_runs() -> Callable[[str], list[dict[str, Any]]]:
    """The 100 measured missions (seeds 0 to 99) of a variant.

    "A", "B", "C" are the variants of ``tally.experiments.phase2b.VARIANTS`` ("C" is the default of phase
    2b, "A" the state of phase 2). "ABNAHME" is the MVP acceptance of phase 5: two inspectors and the goal
    given as a sentence. "P7-C" and "P7-ABNAHME" are the same two set-ups with guided tasks for people
    (phase 7); "P9-C" and "P9-ABNAHME" add the relocation of crates out of blocked pick-up bays (phase 9).
    "P9B-C" and "P9B-ABNAHME" give relocated crates priority (phase 9b).
    Each variant is measured once per test session, however many tests ask for it.
    """
    cache: dict[str, list[dict[str, Any]]] = {}

    def get(variant: str) -> list[dict[str, Any]]:
        if variant not in cache:
            if variant.startswith("P9B-"):
                options = AUFBAUTEN_PHASE9B[variant.removeprefix("P9B-")]
            elif variant.startswith("P9-"):
                options = AUFBAUTEN_PHASE9[variant.removeprefix("P9-")]
            elif variant.startswith("P7-"):
                options = AUFBAUTEN[variant.removeprefix("P7-")]
            else:
                options = ABNAHME if variant == "ABNAHME" else VARIANTS[variant]
            before = len(NETZ_VERSUCHE)
            cache[variant] = [measure(seed, **options) for seed in range(100)]
            NETZ_VERSUCHE_BEI_MESSUNG[variant] = len(NETZ_VERSUCHE) - before
        return cache[variant]

    return get


@pytest.fixture(scope="session")
def netz_versuche_bei_messung() -> dict[str, int]:
    return NETZ_VERSUCHE_BEI_MESSUNG


class NetzGesperrt(OSError):
    """Raised when a test tries to open a network connection."""


@pytest.fixture(scope="session", autouse=True)
def kein_netz() -> Iterator[None]:
    """No test may open a network connection, not even to this machine (criterion H3.5).

    Tally must work offline, and the tests must work without a running Ollama. Every ``connect`` in the test
    process fails loudly. Tests that need a server or a browser start them as separate processes.
    """

    def refuse(self: socket.socket, address: object, *args: object) -> None:
        NETZ_VERSUCHE.append(repr(address))
        raise NetzGesperrt(f"Netzwerkverbindung in Tests gesperrt: {address!r}")

    original = (socket.socket.connect, socket.socket.connect_ex)
    socket.socket.connect = refuse  # type: ignore[method-assign, assignment]
    socket.socket.connect_ex = refuse  # type: ignore[method-assign, assignment]
    try:
        yield
    finally:
        socket.socket.connect, socket.socket.connect_ex = original  # type: ignore[method-assign]
