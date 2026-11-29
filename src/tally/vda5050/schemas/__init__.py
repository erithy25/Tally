"""The official VDA 5050 3.0.0 JSON schemas, shipped unchanged (see README.md in this directory)."""

from __future__ import annotations

import json
import re
from functools import cache
from importlib import resources
from typing import Any

SCHEMA_NAMES = ("order", "state", "connection", "instantActions", "visualization")
_TRAILING_COMMA = re.compile(r",(\s*[}\]])")


@cache
def load_schema(name: str) -> dict[str, Any]:
    """Schema ``name`` as a dict. Trailing commas of the 3.0.0 release files are removed while loading."""
    if name not in SCHEMA_NAMES:
        raise KeyError(f"unknown VDA 5050 schema {name!r}; known: {', '.join(SCHEMA_NAMES)}")
    text = resources.files(__package__).joinpath(f"{name}.schema").read_text(encoding="utf-8")
    try:
        schema: dict[str, Any] = json.loads(text)
    except json.JSONDecodeError:
        schema = json.loads(_TRAILING_COMMA.sub(r"\1", text))
    return schema
