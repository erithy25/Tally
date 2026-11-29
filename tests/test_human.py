"""Simulated people: they walk, work in bays, and share bays with robots one at a time."""

from __future__ import annotations

from tally import audit
from tally.scenario import DEFAULT_FLEET, DEFAULT_PEOPLE, build_scenario
from tally.sim.human import HumanSpec
from tally.sim.patrol import order_for_route
from tally.vda5050.topics import Topic, robot_topic
from tally.world.sitemap import User
from tally.world.sites import walk_node_of


def _human_states(scene, human_id):
    return [
        e["payload"]
        for e in scene.trace.of_kind("message")
        if e["topic"] == f"tally/v1/human/{human_id}/state"
    ]


def test_people_walk_between_their_work_places_and_report_what_they_do():
    scene = build_scenario(3, fleet=())
    scene.run(600.0)
    for spec in DEFAULT_PEOPLE:
        states = _human_states(scene, spec.id)
        assert len(states) > 600
        assert states[0]["lastNodeId"] == spec.start
        activities = {s["activity"].split(" ")[0] for s in states}
        assert {"geht", "arbeitet"} <= activities
        worked_in = {s["lastNodeId"] for s in states if s["activity"].startswith("arbeitet")}
        assert worked_in <= set(spec.places)
        assert len(worked_in) >= 2
        assert [s["headerId"] for s in states] == list(range(len(states)))
        assert scene.world.entities[spec.id].distance_m > 50.0


def test_position_is_interpolated_while_walking():
    scene = build_scenario(3, fleet=())
    scene.run(60.0)
    states = _human_states(scene, "m1")
    moving = [s for s in states if s["moving"]]
    assert moving
    xs = {(s["position"]["x"], s["position"]["y"]) for s in moving}
    nodes = {scene.site.position(n) for n in scene.site.nodes}
    assert xs - nodes  # some reported positions lie between nodes


def test_a_person_waits_for_an_occupied_bay_and_goes_elsewhere_after_half_a_minute():
    only_two = HumanSpec(
        "m9", "Test", "Test", start=walk_node_of("L-A"), places=("L-A", "L-B"), stay_s=(5.0, 5.0)
    )
    blocker = DEFAULT_FLEET[0]
    scene = build_scenario(1, fleet=(blocker,), people=(only_two,))
    # park the robot in L-B for good
    route = scene.site.route("P1", "L-B", User.ROBOT)
    order = order_for_route(
        route, order_id="o", manufacturer=blocker.manufacturer, serial_number=blocker.serial_number,
        header_id=0, sim_time=0.0,
    )  # fmt: skip
    scene.bus.publish(
        robot_topic(blocker.manufacturer, blocker.serial_number, Topic.ORDER), order.to_wire(), sender="t"
    )
    scene.run(900.0)
    assert scene.world.occupant("L-B") == "atlas-1"
    parked_at = next(
        e["t"] for e in scene.trace.of_kind("arrive") if e["entity"] == "atlas-1" and e["node"] == "L-B"
    )
    topic = "tally/v1/human/m9/state"
    after = [
        e["payload"]["activity"]
        for e in scene.trace.of_kind("message")
        if e["topic"] == topic and e["t"] > parked_at
    ]
    assert "arbeitet in L-B" not in after
    assert "arbeitet in L-A" in after
    assert after.count("wartet vor L-B") > 30  # at least one full 30 s wait, reported every second
    assert audit.occupancy_violations(scene.trace, scene.site.to_dict()) == []


def test_a_robot_waits_while_a_person_works_in_its_bay():
    stays = HumanSpec(
        "m9", "Test", "Test", start=walk_node_of("H2-B"), places=("H2-B", "H2-A"), stay_s=(200.0, 200.0)
    )
    robot = DEFAULT_FLEET[0]
    scene = build_scenario(4, fleet=(robot,), people=(stays,))
    scene.run(20.0)
    occupied = next(bay for bay in ("H2-A", "H2-B") if scene.world.occupant(bay) == "m9")
    route = scene.site.route("P1", occupied, User.ROBOT)
    order = order_for_route(
        route, order_id="o", manufacturer=robot.manufacturer, serial_number=robot.serial_number,
        header_id=0, sim_time=20.0,
    )  # fmt: skip
    scene.bus.publish(
        robot_topic(robot.manufacturer, robot.serial_number, Topic.ORDER), order.to_wire(), sender="t"
    )
    scene.run(150.0)
    assert scene.world.entities["atlas-1"].node == route.nodes[-2]  # waiting on the lane
    assert scene.world.occupant(occupied) == "m9"
    scene.run(600.0)
    assert scene.world.entities["atlas-1"].node == occupied
    assert audit.occupancy_violations(scene.trace, scene.site.to_dict()) == []
