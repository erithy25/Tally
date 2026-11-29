"""The simulated robot: executes VDA 5050 orders, reports its state, keeps its distance, breaks down."""

from __future__ import annotations

import itertools

import pytest

from tally import audit
from tally.scenario import DEFAULT_FLEET, build_scenario
from tally.sim.failures import Failure
from tally.sim.patrol import order_for_route
from tally.sim.robot import FailureKind
from tally.vda5050.messages import Action, ActionParameter, InstantActions, State
from tally.vda5050.topics import Topic, robot_topic
from tally.world.sitemap import Route, User

ATLAS = DEFAULT_FLEET[0]  # Nordbot atlas-1, transport, home P1
SCOUT = DEFAULT_FLEET[4]  # Lumen scout-1, inspect, home P5


def _scene(**kwargs):
    return build_scenario(0, people=(), **kwargs)


def _send(scene, spec, stops, actions=None, order_id="o1"):
    """Order along the shortest route through ``stops``; ``actions`` maps a stop to its actions."""
    site = scene.site
    nodes: list[str] = [stops[0]]
    edges: list[str] = []
    for start, goal in itertools.pairwise(stops):
        leg = site.route(start, goal, User.ROBOT)
        nodes.extend(leg.nodes[1:])
        edges.extend(leg.edges)
    order = order_for_route(
        Route(tuple(nodes), tuple(edges), 0.0),
        order_id=order_id,
        manufacturer=spec.manufacturer,
        serial_number=spec.serial_number,
        header_id=0,
        sim_time=scene.sim.now,
    )
    for node in order.nodes:
        node.actions = list((actions or {}).get(node.node_id, []))
    scene.bus.publish(
        robot_topic(spec.manufacturer, spec.serial_number, Topic.ORDER), order.to_wire(), sender="test"
    )
    return order


def _action(kind, action_id, **parameters):
    return Action(
        action_type=kind,
        action_id=action_id,
        action_parameters=[ActionParameter(key=k, value=v) for k, v in parameters.items()],
    )


def _states(scene, spec) -> list[State]:
    topic = robot_topic(spec.manufacturer, spec.serial_number, Topic.STATE)
    return [State.from_wire(e["payload"]) for e in scene.trace.of_kind("message") if e["topic"] == topic]


def test_robot_announces_itself_and_reports_an_idle_state():
    scene = _scene()
    scene.run(0.0)
    connection = [e for e in scene.trace.of_kind("message") if e["topic"].endswith("atlas-1/connection")]
    assert [e["payload"]["connectionState"] for e in connection] == ["ONLINE"]
    state = _states(scene, ATLAS)[0]
    assert (state.order_id, state.last_node_id, state.driving, state.node_states) == ("", "P1", False, [])
    assert state.version == "3.0.0"
    assert state.power_supply.state_of_charge == 100.0
    assert not state.order_finished  # no order yet


def test_transport_order_moves_the_crate_and_every_step_shows_in_the_state(schema_errors):
    scene = _scene()
    order = _send(
        scene,
        ATLAS,
        ["P1", "H2-A", "L-A"],
        {"H2-A": [_action("pick", "a-pick", loadId="K1")], "L-A": [_action("drop", "a-drop", loadId="K1")]},
    )
    scene.run(400.0)
    assert scene.world.items["K1"] == "L-A"
    assert scene.world.entities["atlas-1"].node == "L-A"
    states = _states(scene, ATLAS)
    final = states[-1]
    assert final.order_id == "o1"
    assert final.order_finished
    assert final.last_node_id == "L-A"
    assert final.last_node_sequence_id == order.nodes[-1].sequence_id
    assert [(a.action_id, a.action_status, a.action_result) for a in final.action_states] == [
        ("a-pick", "FINISHED", "picked K1"),
        ("a-drop", "FINISHED", "dropped K1"),
    ]
    # the crate is reported as load exactly between pick and drop
    loaded = [bool(s.loads) for s in states]
    assert loaded[0] is False
    assert loaded[-1] is False
    assert any(loaded)
    assert {load.load_id for s in states for load in s.loads} == {"K1"}
    # the remaining route shrinks node by node, header ids count up without gaps
    remaining = [len(s.node_states) for s in states if s.order_id == "o1"]
    assert remaining == sorted(remaining, reverse=True)
    assert remaining[0] == len(order.nodes) - 1
    assert [s.header_id for s in states] == list(range(len(states)))
    assert any(s.driving for s in states)
    assert final.power_supply.state_of_charge < 100.0
    assert schema_errors(scene.trace) == []


def test_travel_time_follows_distance_and_speed():
    scene = _scene()
    route = scene.site.route("P5", "S-A", User.ROBOT)
    _send(scene, SCOUT, ["P5", "S-A"])
    scene.run(600.0)
    arrivals = [e["t"] for e in scene.trace.of_kind("arrive") if e["entity"] == "scout-1"]
    assert arrivals[-1] == pytest.approx(scene.bus.latency_s + route.length / SCOUT.speed_mps, abs=1e-6)


def test_inspection_reports_what_is_left_in_the_zone():
    scene = _scene()
    _send(scene, SCOUT, ["P5", "H2-B"], {"H2-B": [_action("inspect", "look", zone="Halle 2")]})
    scene.run(400.0)
    final = _states(scene, SCOUT)[-1]
    assert final.action_states[0].action_status == "FINISHED"
    assert final.action_states[0].action_result == "items=K1,K2,K3,K4,K5,K6,K7,K8"


@pytest.mark.parametrize(
    ("stops", "actions", "error_type"),
    [
        (["H2-A", "L-A"], {}, "START_NODE_OUT_OF_RANGE"),
        (["P1", "H2-A"], {"H2-A": [("inspect", {})]}, "INVALID_ORDER_ACTION"),
        (["P1", "H2-A"], {"H2-A": [("dance", {})]}, "INVALID_ORDER_ACTION"),
    ],
)
def test_orders_the_robot_cannot_carry_out_are_refused_with_a_standard_error(stops, actions, error_type):
    scene = _scene()
    prepared = {
        node: [_action(kind, f"x{i}", **p) for i, (kind, p) in enumerate(items)]
        for node, items in actions.items()
    }
    _send(scene, ATLAS, stops, prepared)
    scene.run(30.0)
    final = _states(scene, ATLAS)[-1]
    assert [e.error_type for e in final.errors] == [error_type]
    assert final.errors[0].error_level == "WARNING"
    assert final.order_id == ""
    assert scene.world.entities["atlas-1"].node == "P1"


def test_a_second_order_is_refused_while_the_first_is_running_and_accepted_afterwards():
    scene = _scene()
    _send(scene, ATLAS, ["P1", "H2-A"], order_id="first")
    scene.run(5.0)
    _send(scene, ATLAS, ["P1", "L-A"], order_id="second")
    scene.run(6.0)
    assert [e.error_type for e in _states(scene, ATLAS)[-1].errors] == ["OTHER_ORDER_ACTIVE"]
    scene.run(300.0)
    assert _states(scene, ATLAS)[-1].order_id == "first"
    assert _states(scene, ATLAS)[-1].order_finished
    _send(scene, ATLAS, ["H2-A", "L-A"], order_id="third")
    scene.run(600.0)
    final = _states(scene, ATLAS)[-1]
    assert (final.order_id, final.last_node_id, final.errors) == ("third", "L-A", [])
    # the very same order again: refused as a duplicate
    _send(scene, ATLAS, ["L-A", "H2-A"], order_id="third")
    scene.run(601.0)
    assert [e.error_type for e in _states(scene, ATLAS)[-1].errors] == ["SAME_ORDER_UPDATE_ID"]


def test_a_pick_without_the_crate_fails_and_is_reported():
    scene = _scene()
    _send(scene, ATLAS, ["P1", "H2-C"], {"H2-C": [_action("pick", "p", loadId="K1")]})  # K1 lies in H2-A
    scene.run(400.0)
    final = _states(scene, ATLAS)[-1]
    assert (final.action_states[0].action_status, final.action_states[0].action_result) == (
        "FAILED",
        "load not found",
    )
    assert [e.error_type for e in final.errors] == ["ACTION_FAILED"]
    assert final.order_finished
    assert scene.world.items["K1"] == "H2-A"


def test_robot_waits_while_the_next_node_is_occupied_and_says_so():
    scene = _scene()
    mule = DEFAULT_FLEET[2]  # home P3
    _send(scene, mule, ["P3", "H2-A"], order_id="blocker")
    scene.run(400.0)
    assert scene.world.entities["mule-1"].node == "H2-A"  # stays there: no further order
    _send(scene, ATLAS, ["P1", "H2-A"], order_id="follower")
    scene.run(800.0)
    assert scene.world.entities["atlas-1"].node == "O0"  # in front of the bay
    waiting = _states(scene, ATLAS)[-1]
    assert not waiting.driving
    assert [(i.info_type, i.info_references[0].reference_value) for i in waiting.information] == [
        ("WAITING_FOR_NODE", "H2-A")
    ]
    _send(scene, mule, ["H2-A", "P3"], order_id="leave")
    scene.run(1200.0)
    assert scene.world.entities["atlas-1"].node == "H2-A"
    assert _states(scene, ATLAS)[-1].information == []
    assert audit.occupancy_violations(scene.trace, scene.site.to_dict()) == []


def test_cancel_order_stops_the_robot_at_the_next_node(schema_errors):
    scene = _scene()
    _send(scene, ATLAS, ["P1", "H2-A", "L-A"], {"H2-A": [_action("pick", "p", loadId="K1")]})
    scene.run(10.0)
    cancel = InstantActions(
        header_id=0,
        timestamp="2040-01-01T06:00:10.000Z",
        manufacturer=ATLAS.manufacturer,
        serial_number=ATLAS.serial_number,
        actions=[Action(action_type="cancelOrder", action_id="c1", blocking_type="NONE")],
    )
    topic = robot_topic(ATLAS.manufacturer, ATLAS.serial_number, Topic.INSTANT_ACTIONS)
    scene.bus.publish(topic, cancel.to_wire(), sender="test")
    scene.run(200.0)
    final = _states(scene, ATLAS)[-1]
    assert final.order_finished
    assert not final.node_states
    assert final.last_node_id not in ("P1", "H2-A", "L-A")  # stopped on the way
    assert [(a.action_id, a.action_status) for a in final.instant_action_states] == [("c1", "FINISHED")]
    assert [(a.action_id, a.action_status) for a in final.action_states] == [("p", "FAILED")]
    assert scene.world.items["K1"] == "H2-A"
    # it accepts a new order from where it stands
    _send(scene, ATLAS, [final.last_node_id, "P1"], order_id="home")
    scene.run(600.0)
    assert scene.world.entities["atlas-1"].node == "P1"
    assert [e["topic"] for e in audit.messages(scene.trace, "instantActions")] == [topic]
    assert schema_errors(scene.trace) == []


def test_cancel_without_an_order_and_unknown_instant_actions_are_refused():
    scene = _scene()
    topic = robot_topic(ATLAS.manufacturer, ATLAS.serial_number, Topic.INSTANT_ACTIONS)
    for index, kind in enumerate(("cancelOrder", "selfDestruct")):
        message = InstantActions(
            header_id=index,
            timestamp="2040-01-01T06:00:00.000Z",
            manufacturer=ATLAS.manufacturer,
            serial_number=ATLAS.serial_number,
            actions=[Action(action_type=kind, action_id=f"i{index}", blocking_type="NONE")],
        )
        scene.bus.publish(topic, message.to_wire(), sender="test")
    scene.run(1.0)
    final = _states(scene, ATLAS)[-1]
    assert [a.action_status for a in final.instant_action_states] == ["FAILED", "FAILED"]
    assert [e.error_type for e in final.errors] == ["NO_ORDER_TO_CANCEL", "INVALID_INSTANT_ACTION"]


def test_silent_failure_stops_all_messages_and_the_broker_reports_the_broken_connection():
    scene = _scene(failures=[Failure("atlas-1", 12.3, FailureKind.SILENT)])
    _send(scene, ATLAS, ["P1", "L-A"])
    scene.run(120.0)
    assert scene.robots["atlas-1"].failed is FailureKind.SILENT
    assert audit.last_message_time(scene.trace, ATLAS.client_id) <= 12.3
    (seen,) = audit.failure_visibility(scene.trace)
    assert seen["how"] == "CONNECTION_BROKEN"
    assert 0.0 < seen["delay_s"] <= 7.5 + 1e-9
    assert scene.world.entities["atlas-1"].node != "L-A"
    moved_after = [
        e for e in scene.trace.of_kind("arrive", "depart") if e["entity"] == "atlas-1" and e["t"] > 12.3
    ]
    assert moved_after == []


def test_reported_failure_shows_a_fatal_error_at_once_and_keeps_reporting():
    scene = _scene(failures=[Failure("atlas-1", 12.3, FailureKind.FATAL)])
    _send(scene, ATLAS, ["P1", "L-A"])
    scene.run(120.0)
    (seen,) = audit.failure_visibility(scene.trace)
    assert (seen["how"], seen["delay_s"]) == ("FATAL", 0.0)
    final = _states(scene, ATLAS)[-1]
    assert final.fatal_error().error_type == "DRIVE_FAILURE"
    assert not final.driving
    assert audit.last_message_time(scene.trace, ATLAS.client_id) > 110.0
    assert scene.trace.of_kind("client_lost") == []  # still connected, so no last will


def test_a_robot_that_fails_while_driving_blocks_both_nodes_for_good():
    scene = _scene()
    _send(scene, ATLAS, ["P1", "L-A"])
    scene.run(3.0)
    assert scene.world.entities["atlas-1"].motion is not None
    scene.robots["atlas-1"].fail(FailureKind.SILENT)
    (failure,) = scene.trace.of_kind("robot_failed")
    assert failure["moving"] is True
    assert len(failure["blocks"]) == 2
    position = scene.world.xy("atlas-1")
    scene.run(500.0)
    assert scene.world.xy("atlas-1") == position
    for node in failure["blocks"]:
        assert scene.world.occupant(node) == "atlas-1"
