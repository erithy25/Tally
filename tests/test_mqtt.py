"""Phase 10: the MQTT client's packets, the bridge, and the description of a foreign robot. No socket is
opened here; the real broker and a real foreign robot are in test_fremder_roboter.py.
"""

from __future__ import annotations

import json
import threading

import pytest

from tally import cli
from tally.fremd import PROFILE, FremdFehler, broker_adresse, fremder_roboter
from tally.mqtt.bruecke import Bruecke
from tally.mqtt.client import (
    CONNACK,
    DISCONNECT_PACKET,
    PINGREQ_PACKET,
    PUBLISH,
    SUBACK,
    Leser,
    MqttFehler,
    Wille,
    connect_packet,
    parse_publish,
    puback_packet,
    publish_packet,
    remaining_length,
    subscribe_packet,
)
from tally.sim.robot import INSPECT, TRANSPORT
from tally.web.leitstand import EingabeFehler, Leitstand, spiele_nach

FREMD = "Gegenstelle/agv-1"
STATE = {
    "headerId": 3, "timestamp": "2026-11-30T20:00:00.000Z", "version": "3.0.0", "manufacturer": "Gegenstelle",
    "serialNumber": "agv-1", "orderId": "", "orderUpdateId": 0, "lastNodeId": "P1", "lastNodeSequenceId": 0,
    "nodeStates": [], "edgeStates": [], "driving": False, "actionStates": [], "instantActionStates": [],
    "powerSupply": {"stateOfCharge": 100, "charging": False}, "operatingMode": "AUTOMATIC", "errors": [],
    "safetyState": {"activeEmergencyStop": "NONE", "fieldViolation": False},
    "mobileRobotPosition": {"x": 10.713, "y": 32.572, "theta": 0, "mapId": "basis-alpha", "localized": True},
}  # fmt: skip


# --------------------------------------------------------------------------------------------- packets
def test_the_remaining_length_follows_the_mqtt_rule_of_seven_bits_per_byte():
    assert remaining_length(0) == b"\x00"
    assert remaining_length(127) == b"\x7f"
    assert remaining_length(128) == b"\x80\x01"
    assert remaining_length(16_383) == b"\xff\x7f"
    assert remaining_length(16_384) == b"\x80\x80\x01"
    assert remaining_length(268_435_455) == b"\xff\xff\xff\x7f"
    with pytest.raises(MqttFehler):
        remaining_length(268_435_456)


def test_connect_publish_and_subscribe_are_the_bytes_mqtt_3_1_1_prescribes():
    # CONNECT: protocol name "MQTT", level 4, clean session, keep-alive 15 s, client id "t"
    assert connect_packet("t", 15) == b"\x10\x0d\x00\x04MQTT\x04\x02\x00\x0f\x00\x01t"
    # with a last will (quality of service 1, retained): will flag, will QoS and will retain are set
    with_will = connect_packet("t", 15, Wille("a/b", b"x"))
    assert with_will[9] == 0x02 | 0x04 | (1 << 3) | 0x20
    assert with_will.endswith(b"\x00\x01t\x00\x03a/b\x00\x01x")
    assert publish_packet("a/b", b"hi") == b"\x30\x07\x00\x03a/bhi"
    assert publish_packet("a/b", b"hi", retain=True)[0] == 0x31
    assert publish_packet("a/b", b"hi", qos=1, packet_id=7) == b"\x32\x09\x00\x03a/b\x00\x07hi"
    assert (
        subscribe_packet(1, "vda5050/v3/+/+/state", qos=1)
        == b"\x82\x19\x00\x01\x00\x14vda5050/v3/+/+/state\x01"
    )
    assert puback_packet(7) == b"\x40\x02\x00\x07"
    assert (PINGREQ_PACKET, DISCONNECT_PACKET) == (b"\xc0\x00", b"\xe0\x00")
    with pytest.raises(MqttFehler, match="wildcards"):
        publish_packet("a/+", b"")
    with pytest.raises(MqttFehler, match="packet id"):
        publish_packet("a", b"", qos=1)
    with pytest.raises(MqttFehler, match="0 and 1"):
        publish_packet("a", b"", qos=2, packet_id=1)


def test_the_reader_cuts_a_byte_stream_into_packets_however_it_is_chopped():
    big = json.dumps({"x": "y" * 300}).encode()
    stream = (
        b"\x20\x02\x00\x00"
        + publish_packet("a/b", big, qos=1, packet_id=9)
        + b"\x90\x03\x00\x01\x00"
        + b"\xd0\x00"
    )
    for size in (1, 2, 5, 64, len(stream)):
        leser = Leser()
        packets = []
        for start in range(0, len(stream), size):
            packets += leser.feed(stream[start : start + size])
        assert [kind for kind, _, _ in packets] == [CONNACK, PUBLISH, SUBACK, 13]
        nachricht = parse_publish(packets[1][1], packets[1][2])
        assert (nachricht.topic, nachricht.payload, nachricht.qos, nachricht.packet_id) == ("a/b", big, 1, 9)
        assert nachricht.retain is False
    assert parse_publish(0x01, b"\x00\x01a!").retain is True


# --------------------------------------------------------------------------------------------- a foreign robot
def test_a_foreign_robot_is_described_by_identity_place_and_the_profile_of_its_maker():
    spec = fremder_roboter(FREMD, name="Fremd 1", start="P3")
    assert (spec.manufacturer, spec.serial_number, spec.name, spec.home) == (
        "Gegenstelle",
        "agv-1",
        "Fremd 1",
        "P3",
    )
    assert spec.capabilities == (TRANSPORT,)
    assert (
        INSPECT not in spec.capabilities
    )  # "inspect" is Tally's own action: a foreign robot does not know it
    assert spec.positions_in_orders
    assert spec.edge_endpoints
    assert spec.action_parameters["pick"] == {"stationType": "floor", "loadType": "EPAL"}
    plain = fremder_roboter(FREMD, profil="norm")
    assert (plain.positions_in_orders, plain.edge_endpoints, dict(plain.action_parameters)) == (
        True,
        False,
        {},
    )
    assert set(PROFILE) == {"vda-5050-lib", "norm"}
    for wrong in ("agv-1", "/agv-1", "Gegenstelle/", "a/b/c"):
        with pytest.raises(FremdFehler, match="HERSTELLER/SERIENNUMMER"):
            fremder_roboter(wrong)
    with pytest.raises(FremdFehler, match="unbekanntes Profil"):
        fremder_roboter(FREMD, profil="geheim")
    assert broker_adresse("127.0.0.1:1884") == ("127.0.0.1", 1884)
    assert broker_adresse("leitrechner") == ("leitrechner", 1883)
    with pytest.raises(FremdFehler, match="HOST:PORT"):
        broker_adresse("127.0.0.1:mqtt")


def test_tallys_own_robots_get_none_of_this_so_their_runs_stay_as_they_were():
    from tally.scenario import ACCEPTANCE_FLEET, DEFAULT_FLEET

    for spec in (*DEFAULT_FLEET, *ACCEPTANCE_FLEET):
        assert (spec.positions_in_orders, spec.edge_endpoints, dict(spec.action_parameters)) == (
            False,
            False,
            {},
        )


class Attrappe:
    """Stands in for the MQTT client: remembers what the bridge does with it."""

    def __init__(self) -> None:
        self.on_message = None
        self.abonniert: list[tuple[str, int]] = []
        self.gesendet: list[tuple[str, dict]] = []
        self.kaputt = False

    def subscribe(self, topic_filter: str, *, qos: int = 0) -> None:
        self.abonniert.append((topic_filter, qos))

    def publish(self, topic: str, payload, *, qos: int = 0, retain: bool = False) -> None:
        if self.kaputt:
            raise MqttFehler("die Verbindung zum MQTT-Vermittler ist abgebrochen: test")
        self.gesendet.append((topic, json.loads(payload)))


def _leitstand_mit_bruecke() -> tuple[Leitstand, Bruecke, Attrappe]:
    leitstand = Leitstand(0, fremde=[fremder_roboter(FREMD, name="Fremd 1")])
    attrappe = Attrappe()
    bruecke = Bruecke(
        leitstand.mission.scene.bus, attrappe, leitstand.fremde, leitstand.lock, uhr=lambda: "JETZT"
    )
    bruecke.start()
    return leitstand, bruecke, attrappe


def test_the_bridge_carries_orders_out_and_states_in_and_the_dispatcher_notices_no_difference():
    leitstand, bruecke, attrappe = _leitstand_mit_bruecke()
    prefix = "vda5050/v3/Gegenstelle/agv-1/"
    assert attrappe.abonniert == [
        (prefix + "state", 0),
        (prefix + "connection", 1),
        (prefix + "visualization", 0),
    ]
    dispatcher = leitstand.mission.dispatcher
    assert [view.name for view in dispatcher.robots.values()] == [
        "Fremd 1"
    ]  # no simulated robot in this mode
    assert leitstand.mission.scene.robots == {}
    assert leitstand.mission.scene.humans == {}
    # the robot reports over MQTT: the dispatcher sees it as it sees any robot
    attrappe.on_message(prefix + "state", json.dumps(STATE).encode())
    leitstand.vor(1.0)
    view = dispatcher.robots["agv-1"]
    assert (view.state.last_node_id, view.x, view.y) == ("P1", 10.713, 32.572)
    # a goal: the order goes out over MQTT, with what a foreign robot needs
    from tally.planner.plan import Schritt

    dispatcher.submit_plan(
        "K1 ins Lager", [Schritt(aktion="bringen", kiste="K1", nach="Lager")], quelle="der Test"
    )
    leitstand.vor(2.0)
    ((topic, order),) = attrappe.gesendet
    assert topic == prefix + "order"
    assert order["timestamp"] == "JETZT"  # wall-clock time, not the simulation's calendar
    assert order["orderDescription"].startswith("Logbuch #")
    assert order["nodes"][0] == {
        "nodeId": "P1",
        "sequenceId": 0,
        "released": True,
        "nodePosition": {"x": 10.713, "y": 32.572, "mapId": "basis-alpha"},
        "actions": [],
    }
    for index, edge in enumerate(order["edges"]):
        assert edge["startNodeId"] == order["nodes"][index]["nodeId"]
        assert edge["endNodeId"] == order["nodes"][index + 1]["nodeId"]
    pick = next(a for node in order["nodes"] for a in node["actions"] if a["actionType"] == "pick")
    assert pick["actionParameters"] == [
        {"key": "loadId", "value": "K1"},
        {"key": "stationType", "value": "floor"},
        {"key": "loadType", "value": "EPAL"},
    ]
    assert bruecke.zahlen() == {
        "hinaus": {"order": 1},
        "herein": {"state": 1},
        "unlesbar": [],
        "sende_fehler": [],
    }


def test_the_bridge_counts_what_tally_cannot_read_and_ignores_what_is_not_for_it():
    leitstand, bruecke, attrappe = _leitstand_mit_bruecke()
    prefix = "vda5050/v3/Gegenstelle/agv-1/"
    attrappe.on_message(prefix + "state", b"kein json")
    attrappe.on_message(prefix + "state", json.dumps({**STATE, "lastNodeId": None}).encode())
    attrappe.on_message(
        prefix + "connection", json.dumps({**STATE, "connectionState": "CONNECTIONBROKEN"}).encode()
    )
    attrappe.on_message("vda5050/v3/Anderer/agv-9/state", json.dumps(STATE).encode())  # not our robot
    attrappe.on_message(prefix + "factsheet", json.dumps(STATE).encode())  # a topic Tally does not read yet
    zahlen = bruecke.zahlen()
    assert zahlen["herein"] == {}
    assert [u["topic"] for u in zahlen["unlesbar"]] == [
        prefix + "state",
        prefix + "state",
        prefix + "connection",
    ]
    assert leitstand.mission.dispatcher.robots["agv-1"].state is None


def test_a_broken_connection_to_the_broker_is_counted_not_raised_into_the_dispatcher():
    leitstand, bruecke, attrappe = _leitstand_mit_bruecke()
    attrappe.on_message("vda5050/v3/Gegenstelle/agv-1/state", json.dumps(STATE).encode())
    leitstand.vor(1.0)
    attrappe.kaputt = True
    from tally.planner.plan import Schritt

    leitstand.mission.dispatcher.submit_plan(
        "K1 ins Lager", [Schritt(aktion="bringen", kiste="K1", nach="Lager")], quelle="der Test"
    )
    leitstand.vor(3.0)  # must not raise
    assert bruecke.zahlen()["sende_fehler"] == [
        "order: die Verbindung zum MQTT-Vermittler ist abgebrochen: test"
    ]


def test_with_a_foreign_robot_tally_runs_in_real_time_only_and_cannot_be_replayed():
    leitstand, _, _ = _leitstand_mit_bruecke()
    with pytest.raises(EingabeFehler, match="nur in echter Zeit"):
        leitstand.setze_tempo(5.0)
    with pytest.raises(EingabeFehler, match="nur in echter Zeit"):
        leitstand.setze_tempo(pausiert=True)
    leitstand.setze_tempo(1.0)
    assert leitstand.zustand()["fremde"] == ["agv-1"]
    assert leitstand.mission.dispatcher.state_timeout_s == 45.0  # a foreign robot may report only every 30 s
    assert leitstand.mission.dispatcher.human_tasks is False
    sitzung = leitstand.sitzung()
    assert sitzung["fremde"] == ["agv-1"]
    with pytest.raises(EingabeFehler, match="lässt sich nicht nachspielen"):
        spiele_nach(sitzung)
    with pytest.raises(EingabeFehler, match="keine fremden Roboter"):
        Leitstand(0).verbinde(Attrappe())
    assert Leitstand(0).mission.dispatcher.state_timeout_s == 12.0  # unchanged for Tally's own robots


def test_the_command_line_says_what_is_wrong_before_it_opens_any_connection(capsys):
    assert cli.main(["fremd", "--roboter", "ohne-schraegstrich"]) == 2
    assert "erwartet HERSTELLER/SERIENNUMMER" in capsys.readouterr().err
    assert cli.main(["fremd", "--roboter", FREMD, "--profil", "geheim"]) == 2
    assert "unbekanntes Profil" in capsys.readouterr().err
    assert cli.main(["fremd", "--roboter", FREMD, "--broker", "127.0.0.1:mqtt"]) == 2
    assert "HOST:PORT" in capsys.readouterr().err


def test_threads_are_not_left_behind_by_a_session_that_never_connected():
    before = threading.active_count()
    leitstand, _, _ = _leitstand_mit_bruecke()
    leitstand.stoppe()
    assert threading.active_count() == before
