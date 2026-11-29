"""Shared test helpers."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import Any

import jsonschema
import pytest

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
