"""VDA 5050 messages: wire format, topic names and the shipped official schemas."""

from __future__ import annotations

import json

import jsonschema
import pytest

from tally import timebase
from tally.vda5050.messages import (
    Action,
    ActionParameter,
    Connection,
    InstantActions,
    Order,
    OrderEdge,
    OrderNode,
    PowerSupply,
    State,
)
from tally.vda5050.schemas import SCHEMA_NAMES, load_schema
from tally.vda5050.topics import Topic, all_robots, human_topic, parse_robot_topic, robot_topic


def _header(**extra):
    return {
        "header_id": 3,
        "timestamp": timebase.timestamp(1.5),
        "manufacturer": "Nordbot",
        "serial_number": "atlas-1",
        **extra,
    }


def test_wire_format_uses_the_standards_camel_case_names_and_survives_a_round_trip():
    order = Order(
        **_header(),
        order_id="o-1",
        order_update_id=0,
        nodes=[
            OrderNode(node_id="P1", sequence_id=0),
            OrderNode(
                node_id="H2-A",
                sequence_id=2,
                actions=[
                    Action(
                        action_type="pick",
                        action_id="a",
                        action_parameters=[ActionParameter(key="loadId", value="K1")],
                    )
                ],
            ),
        ],
        edges=[OrderEdge(edge_id="P1>H2-A", sequence_id=1)],
    )
    wire = order.to_wire()
    assert wire["headerId"] == 3
    assert wire["timestamp"] == "2040-01-01T06:00:01.500Z"
    assert wire["version"] == "3.0.0"
    assert wire["serialNumber"] == "atlas-1"
    assert wire["nodes"][1]["actions"][0] == {
        "actionType": "pick",
        "actionId": "a",
        "blockingType": "HARD",
        "actionParameters": [{"key": "loadId", "value": "K1"}],
    }
    assert "orderDescription" not in wire  # absent optional fields are left out
    assert Order.from_wire(json.loads(json.dumps(wire))) == order
    assert order.nodes[1].actions[0].parameter("loadId") == "K1"
    assert order.nodes[1].actions[0].parameter("missing") is None


def test_messages_pass_the_official_schemas_and_broken_ones_do_not():
    connection = Connection(**_header(), connection_state="ONLINE").to_wire()
    jsonschema.Draft202012Validator(load_schema("connection")).validate(connection)
    instant = InstantActions(
        **_header(), actions=[Action(action_type="cancelOrder", action_id="c", blocking_type="NONE")]
    ).to_wire()
    jsonschema.Draft202012Validator(load_schema("instantActions")).validate(instant)
    state = State(
        **_header(),
        order_id="",
        order_update_id=0,
        last_node_id="P1",
        last_node_sequence_id=0,
        node_states=[],
        edge_states=[],
        driving=False,
        action_states=[],
        instant_action_states=[],
        power_supply=PowerSupply(state_of_charge=80.0),
        errors=[],
    ).to_wire()
    validator = jsonschema.Draft202012Validator(load_schema("state"))
    validator.validate(state)
    del state["powerSupply"]
    assert [e.message for e in validator.iter_errors(state)] == ["'powerSupply' is a required property"]
    connection["connectionState"] = "CONNECTIONBROKEN"  # the spelling of VDA 5050 2.x
    assert list(jsonschema.Draft202012Validator(load_schema("connection")).iter_errors(connection))


def test_all_shipped_schemas_load_and_are_valid_schemas():
    for name in SCHEMA_NAMES:
        schema = load_schema(name)
        jsonschema.Draft202012Validator.check_schema(schema)
        assert "headerId" in schema["required"]
    with pytest.raises(KeyError, match="unknown VDA 5050 schema"):
        load_schema("factsheet")


def test_topic_names_follow_the_standard():
    assert robot_topic("Nordbot", "atlas-1", Topic.ORDER) == "vda5050/v3/Nordbot/atlas-1/order"
    assert all_robots(Topic.STATE) == "vda5050/v3/+/+/state"
    assert parse_robot_topic("vda5050/v3/Nordbot/atlas-1/instantActions") == (
        "Nordbot",
        "atlas-1",
        Topic.INSTANT_ACTIONS,
    )
    assert parse_robot_topic("vda5050/v2/Nordbot/atlas-1/state") is None
    assert parse_robot_topic("vda5050/v3/Nordbot/atlas-1/factsheet") is None
    assert parse_robot_topic(human_topic("m1")) is None
    assert human_topic("m1") == "tally/v1/human/m1/state"


def test_timestamps_are_derived_from_simulation_time_only():
    assert timebase.timestamp(0.0) == "2040-01-01T06:00:00.000Z"
    assert timebase.timestamp(3661.0004) == "2040-01-01T07:01:01.000Z"
    assert timebase.timestamp(0.0296) == "2040-01-01T06:00:00.030Z"
    assert timebase.clock_text(3661.9) == "07:01:01"
