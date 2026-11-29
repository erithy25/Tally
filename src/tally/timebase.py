"""Simulation seconds <-> wall-clock timestamps.

The simulation counts seconds from zero. Messages need real-looking timestamps (VDA 5050: ISO 8601, UTC,
milliseconds), so simulation time is mapped onto a fixed epoch. Nothing here reads the computer's clock, which
keeps every run reproducible.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

EPOCH = datetime(2040, 1, 1, 6, 0, 0, tzinfo=UTC)


def timestamp(sim_seconds: float) -> str:
    """VDA 5050 timestamp (``YYYY-MM-DDTHH:mm:ss.fffZ``) of simulation time ``sim_seconds``."""
    moment = EPOCH + timedelta(milliseconds=round(sim_seconds * 1000.0))
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"


def clock_text(sim_seconds: float) -> str:
    """Time of day for people (``HH:MM:SS``)."""
    return (EPOCH + timedelta(seconds=int(sim_seconds))).strftime("%H:%M:%S")
