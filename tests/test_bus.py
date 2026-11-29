"""The broker: topic filters, delivery delay, retained messages and the last will."""

from __future__ import annotations

import pytest

from simclock import Priority, Simulation
from tally.bus import MessageBus, topic_matches
from tally.trace import Trace


def _bus(**kwargs):
    sim = Simulation()
    trace = Trace(sim)
    return sim, trace, MessageBus(sim, trace, **kwargs)


@pytest.mark.parametrize(
    ("pattern", "topic", "expected"),
    [
        ("vda5050/v3/Nordbot/atlas-1/state", "vda5050/v3/Nordbot/atlas-1/state", True),
        ("vda5050/v3/+/+/state", "vda5050/v3/Nordbot/atlas-1/state", True),
        ("vda5050/v3/+/+/state", "vda5050/v3/Nordbot/atlas-1/order", False),
        ("vda5050/v3/+/state", "vda5050/v3/Nordbot/atlas-1/state", False),
        ("vda5050/#", "vda5050/v3/Nordbot/atlas-1/state", True),
        ("#", "anything/at/all", True),
        ("tally/v1/human/+/state", "tally/v1/human/m1/state", True),
        ("a/+", "a", False),
        ("a/#/b", "a/x/b", False),
    ],
)
def test_topic_filters(pattern, topic, expected):
    assert topic_matches(pattern, topic) is expected


def test_messages_arrive_after_the_latency_in_publish_order():
    sim, trace, bus = _bus(latency_s=0.5)
    got: list[tuple[float, str, dict]] = []
    bus.subscribe("a/+", lambda topic, payload: got.append((sim.now, topic, payload)))
    bus.publish("a/x", {"n": 1}, sender="s")
    bus.publish("a/y", {"n": 2}, sender="s")
    bus.publish("b/x", {"n": 3}, sender="s")
    sim.run()
    assert got == [(0.5, "a/x", {"n": 1}), (0.5, "a/y", {"n": 2})]
    assert [e["topic"] for e in trace.of_kind("message")] == ["a/x", "a/y", "b/x"]
    assert bus.published == 3


def test_payloads_are_copied_so_nobody_shares_mutable_state():
    sim, _, bus = _bus()
    original = {"list": [1, 2]}
    received: list[dict] = []
    bus.subscribe("t", lambda _topic, payload: received.append(payload))
    bus.subscribe("t", lambda _topic, payload: payload["list"].append(99))
    bus.publish("t", original, sender="s")
    original["list"].append(3)
    sim.run()
    assert received == [{"list": [1, 2]}]
    with pytest.raises(TypeError):
        bus.publish("t", {"bad": object()}, sender="s")


def test_retained_messages_reach_late_subscribers():
    sim, _, bus = _bus()
    bus.publish("r/connection", {"state": "ONLINE"}, sender="r", retain=True)
    bus.publish("r/state", {"n": 1}, sender="r")
    sim.run()
    got: list[str] = []
    bus.subscribe("r/+", lambda topic, _payload: got.append(topic))
    sim.run()
    assert got == ["r/connection"]


def test_last_will_is_published_after_one_and_a_half_keep_alive_intervals_of_silence():
    sim, trace, bus = _bus(latency_s=0.0)
    got: list[tuple[float, dict]] = []
    bus.subscribe("r/connection", lambda _topic, payload: got.append((sim.now, payload)))
    bus.connect("r", will_topic="r/connection", will_payload={"state": "BROKEN"}, keep_alive_s=4.0)
    for t in (3.0, 6.0, 9.0):  # alive until t = 9
        sim.at(t, Priority.TICK, lambda: bus.keep_alive("r"))
    sim.run(until=14.9)
    assert got == []
    sim.run(until=30.0)
    assert got == [(15.0, {"state": "BROKEN"})]
    assert [e["client"] for e in trace.of_kind("client_lost")] == ["r"]
    bus.keep_alive("r")  # a lost client stays lost
    sim.run(until=60.0)
    assert len(got) == 1


def test_publishing_counts_as_a_sign_of_life_and_the_will_can_be_switched_off():
    sim, trace, bus = _bus(latency_s=0.0, last_will=False)
    got: list[dict] = []
    bus.subscribe("r/connection", lambda _topic, payload: got.append(payload))
    bus.connect("r", will_topic="r/connection", will_payload={"state": "BROKEN"}, keep_alive_s=2.0)
    sim.at(2.5, Priority.TICK, lambda: bus.publish("r/state", {}, sender="r"))
    sim.run(until=5.0)
    assert trace.of_kind("client_lost") == []
    sim.run(until=10.0)
    assert [e["t"] for e in trace.of_kind("client_lost")] == [5.5]
    assert got == []  # without last will the loss stays invisible on the bus


def test_invalid_settings_are_rejected():
    sim, trace, bus = _bus()
    with pytest.raises(ValueError, match="latency_s"):
        MessageBus(sim, trace, latency_s=-1.0)
    with pytest.raises(ValueError, match="keep_alive_s"):
        bus.connect("r", will_topic="t", will_payload={}, keep_alive_s=0.0)
