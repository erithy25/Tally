"""Named random streams: reproducible "randomness" that does not depend on call order.

A stream is identified by a key such as ``(seed, "robot-3", "failure")``. Its random numbers depend only on
that key, never on what else drew random numbers before, so adding a robot or a new random quantity does not
shift anyone else's numbers, and conditions that share a seed share their random numbers.

Provenance: taken verbatim from Kortyn (``kortyn/virtual_time.py``, commit ``a35cf7d7``), verified by
``simclock.provenance``.
"""

from __future__ import annotations

import hashlib
import random


def stream_seed(*key: int | str) -> int:
    """64-bit seed of an independent random stream, stable across processes and Python versions."""
    digest = hashlib.sha256(repr(key).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "little")


def stream_rng(*key: int | str) -> random.Random:
    return random.Random(stream_seed(*key))
