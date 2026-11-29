"""Shared test helpers."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import Any

import jsonschema
import pytest

from tally.experiments.phase2 import measure
from tally.experiments.phase2b import VARIANTS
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


@pytest.fixture(scope="session")
def measured_runs() -> Callable[[str], list[dict[str, Any]]]:
    """The 100 measured missions (seeds 0 to 99) of a variant of ``tally.experiments.phase2b.VARIANTS``.

    "C" is the current default (second access per bay, orphaned tasks first), "A" the state of phase 2.
    Each variant is measured once per test session, however many tests ask for it.
    """
    cache: dict[str, list[dict[str, Any]]] = {}

    def get(variant: str) -> list[dict[str, Any]]:
        if variant not in cache:
            cache[variant] = [measure(seed, **VARIANTS[variant]) for seed in range(100)]
        return cache[variant]

    return get
