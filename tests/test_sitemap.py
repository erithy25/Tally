"""The map: routing rules and the default site."""

from __future__ import annotations

import pytest

from tally.world.sitemap import Edge, MapError, Node, NodeKind, SiteMap, User
from tally.world.sites import basis_alpha, walk_node_of


def _line() -> SiteMap:
    nodes = [Node(n, float(i), 0.0, NodeKind.RING) for i, n in enumerate("ABCD")]
    nodes.append(Node("BAY", 1.0, 1.0, NodeKind.BAY, "Zone"))
    edges = [
        Edge("A>B", "A", "B", 1.0, User.ROBOT),
        Edge("B>C", "B", "C", 1.0, User.ROBOT),
        Edge("C>D", "C", "D", 1.0, User.ROBOT),
        Edge("A>C", "A", "C", 5.0, User.ROBOT),
        Edge("B>BAY", "B", "BAY", 0.1, User.ROBOT),
        Edge("BAY>C", "BAY", "C", 0.1, User.ROBOT),
    ]
    return SiteMap("line", "Line", nodes, edges)


def test_shortest_route_and_its_parts():
    route = _line().route("A", "D", User.ROBOT)
    assert route is not None
    assert route.nodes == ("A", "B", "C", "D")
    assert route.edges == ("A>B", "B>C", "C>D")
    assert route.length == 3.0
    assert _line().route("A", "A", User.ROBOT).nodes == ("A",)


def test_bays_are_destinations_not_through_roads():
    site = _line()
    # A -> B -> BAY -> C would be shorter (1.2) than A -> B -> C (2.0), but a bay is no through road.
    assert site.route("A", "C", User.ROBOT).nodes == ("A", "B", "C")
    assert site.route("A", "BAY", User.ROBOT).nodes == ("A", "B", "BAY")
    assert site.route("BAY", "D", User.ROBOT).nodes == ("BAY", "C", "D")


def test_blocked_nodes_are_avoided_and_one_way_edges_respected():
    site = _line()
    assert site.route("A", "D", User.ROBOT, blocked={"B"}).nodes == ("A", "C", "D")
    assert site.route("A", "D", User.ROBOT, blocked={"B", "C"}) is None
    assert site.route("A", "D", User.ROBOT, blocked={"D"}) is None
    assert site.route("B", "D", User.ROBOT, blocked={"B"}).nodes == (
        "B",
        "C",
        "D",
    )  # may leave a blocked start
    assert site.route("D", "A", User.ROBOT) is None
    assert site.route("A", "D", User.HUMAN) is None


def test_inconsistent_maps_are_rejected():
    node = Node("A", 0.0, 0.0, NodeKind.RING)
    with pytest.raises(MapError, match="twice"):
        SiteMap("m", "M", [node, node], [])
    with pytest.raises(MapError, match="unknown nodes"):
        SiteMap("m", "M", [node], [Edge("A>B", "A", "B", 1.0, User.ROBOT)])
    with pytest.raises(MapError, match="positive finite length"):
        SiteMap("m", "M", [node], [Edge("A>A", "A", "A", 0.0, User.ROBOT)])
    with pytest.raises(MapError, match="unknown node"):
        _line().route("A", "nowhere", User.ROBOT)
    with pytest.raises(MapError, match="unknown zone"):
        _line().zone_nodes("Mars")
    with pytest.raises(MapError, match="invalid map description"):
        SiteMap.from_dict({"mapId": "m", "name": "M", "nodes": [{"id": "A"}], "edges": []})


def test_map_survives_a_round_trip_through_plain_data():
    site = basis_alpha()
    again = SiteMap.from_dict(site.to_dict())
    assert again.to_dict() == site.to_dict()
    assert again.route("P1", "H2-B", User.ROBOT) == site.route("P1", "H2-B", User.ROBOT)


def test_basis_alpha_has_the_expected_places():
    site = basis_alpha()
    assert site.zone_nodes("Halle 2") == ("H2-A", "H2-B", "H2-C")
    assert site.zone_nodes("Lager") == ("L-A", "L-B", "L-C")
    assert site.zone_nodes("Parkplatz") == ("P1", "P2", "P3", "P4", "P5")
    assert sorted(site.zones) == ["Halle 1", "Halle 2", "Lager", "Parkplatz", "Schleuse", "Werkstatt"]
    assert sum(1 for node in site.nodes.values() if node.kind is NodeKind.RING) == 32


def test_every_stop_is_reachable_from_every_other_stop_even_with_one_lane_node_blocked():
    site = basis_alpha()
    stops = sorted(node.id for node in site.nodes.values() if node.kind in (NodeKind.BAY, NodeKind.PARK))
    for start in stops:
        for goal in stops:
            assert site.route(start, goal, User.ROBOT) is not None, (start, goal)
    # An inner-lane node is never the only way: every trip still works with any single one blocked.
    for index in range(16):
        for start in ("P1", "H2-A", "L-B"):
            for goal in ("H2-C", "L-A", "S-A"):
                assert site.route(start, goal, User.ROBOT, blocked={f"I{index}"}) is not None


def test_second_access_keeps_every_bay_usable_when_one_lane_node_is_blocked():
    double, single = basis_alpha(), basis_alpha(second_access=False)
    assert double.exits("H2-B", User.ROBOT) == ("O1", "O2")
    assert single.exits("H2-B", User.ROBOT) == ("O2",)
    assert len(double.edges) == len(single.edges) + 2 * 15  # two more spur directions per bay
    stops = sorted(n.id for n in double.nodes.values() if n.kind in (NodeKind.BAY, NodeKind.PARK))
    cut_off_single = 0
    for index in range(16):
        blocked = {f"O{index}"}
        for bay in stops:
            # reachable from the lane and able to leave again, whichever outer-lane node is blocked
            assert double.route("I8" if index != 8 else "I9", bay, User.ROBOT, blocked=blocked) is not None, (
                index,
                bay,
            )
            assert any(node not in blocked for node in double.exits(bay, User.ROBOT))
            if single.route("I8", bay, User.ROBOT, blocked=blocked) is None or all(
                node in blocked for node in single.exits(bay, User.ROBOT)
            ):
                cut_off_single += 1
    assert cut_off_single == 30  # on the old map each blocked node cut off one entry and one exit


def test_through_traffic_prefers_the_inner_lane():
    route = basis_alpha().route("P1", "H2-C", User.ROBOT)
    inner = [node for node in route.nodes if node.startswith("I")]
    outer = [node for node in route.nodes if node.startswith("O")]
    assert len(inner) > len(outer)
    assert route.nodes[-2] == "O2"  # a bay is entered from the outer lane


def test_people_reach_hall_bays_on_foot_but_not_parking_spots_or_lanes():
    site = basis_alpha()
    route = site.route(walk_node_of("W-A"), "H2-B", User.HUMAN)
    assert route is not None
    assert all(site.node(n).kind is NodeKind.WALK for n in route.nodes[:-1])
    assert site.route(walk_node_of("W-A"), "P1", User.HUMAN) is None
    assert site.route(walk_node_of("W-A"), "O3", User.HUMAN) is None
    assert site.route("L-A", "L-B", User.HUMAN).nodes == ("L-A", "F-L-A", "F-L-B", "L-B")
