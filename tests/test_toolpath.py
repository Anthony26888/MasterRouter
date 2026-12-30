"""M2/M3 tests: offsets, pockets, drilling, levels and ordering."""

from __future__ import annotations

import math

from core.geometry import bounding_box, orient, signed_area
from core.models import Entity, Operation, Params
from core.toolpath import plan_toolpaths, z_levels
from tests.conftest import circle_points, rectangle


def _entity(points, closed=True, source="LWPOLYLINE", center=None, radius=None):
    return Entity(
        id=0,
        layer="0",
        points=list(points),
        closed=closed,
        source_type=source,
        center=center,
        radius=radius,
        is_circle=radius is not None,
    )


def test_outward_offset_rectangle():
    params = Params(tool_dia=6)
    entity = _entity(rectangle(0, 0, 100, 60))
    plan = plan_toolpaths([entity], {0: Operation(0, "OUT")}, params)
    assert not plan.warnings
    assert len(plan.passes) == 1
    x0, y0, x1, y1 = bounding_box(plan.passes[0].ring)
    assert math.isclose(x1 - x0, 106, abs_tol=0.01)
    assert math.isclose(y1 - y0, 66, abs_tol=0.01)
    # Sharp corners: the mitre point (-3, -3) must exist.
    assert any(
        math.isclose(x, -3, abs_tol=0.01) and math.isclose(y, -3, abs_tol=0.01)
        for x, y in plan.passes[0].ring
    )


def test_inward_offset_circle():
    params = Params(tool_dia=6)
    entity = _entity(
        circle_points(0, 0, 10), center=(0, 0), radius=10, source="CIRCLE"
    )
    plan = plan_toolpaths([entity], {0: Operation(0, "IN")}, params)
    assert len(plan.passes) == 1
    for x, y in plan.passes[0].ring[:-1]:
        assert math.isclose(math.hypot(x, y), 7, abs_tol=0.05)


def test_hole_smaller_than_tool_is_skipped():
    params = Params(tool_dia=6)
    entity = _entity(
        circle_points(0, 0, 2.5), center=(0, 0), radius=2.5, source="CIRCLE"
    )
    plan = plan_toolpaths([entity], {0: Operation(0, "IN")}, params)
    assert plan.passes == []
    assert any("nhỏ hơn dao" in w for w in plan.warnings)


def test_open_entity_out_becomes_on():
    params = Params(tool_dia=6)
    entity = _entity([(0, 0), (10, 0)], closed=False, source="LINE")
    plan = plan_toolpaths([entity], {0: Operation(0, "OUT")}, params)
    assert len(plan.passes) == 1
    assert plan.passes[0].kind == "ON"
    assert any("ON" in w for w in plan.warnings)


def test_depth_levels():
    assert z_levels(18.5, 3) == [3, 6, 9, 12, 15, 18, 18.5]
    assert z_levels(3, 3) == [3]
    assert z_levels(1.2, 1.2) == [1.2]


def test_pocket_stays_inside_boundary():
    params = Params(tool_dia=6, stepover=2.5, total_depth=3, step_down=1)
    entity = _entity(rectangle(0, 0, 50, 30))
    plan = plan_toolpaths([entity], {0: Operation(0, "POCKET")}, params)
    assert plan.passes
    for pass_ in plan.passes:
        x0, y0, x1, y1 = bounding_box(pass_.ring)
        assert x0 >= 3 - 0.01 and y0 >= 3 - 0.01
        assert x1 <= 47 + 0.01 and y1 <= 27 + 0.01
        assert math.dist(pass_.ring[0], pass_.ring[-1]) < 1e-6


def test_pocket_inside_out_ordering():
    params = Params(tool_dia=6, stepover=2.5, pocket_outside_in=False)
    entity = _entity(rectangle(0, 0, 50, 30))
    plan = plan_toolpaths([entity], {0: Operation(0, "POCKET")}, params)
    areas = [abs(signed_area(p.ring)) for p in plan.passes]
    assert areas == sorted(areas)


def test_drill_priority_before_outer_cut():
    outer = Entity(1, "0", rectangle(1000, 1000, 1060, 1060), True, "LWPOLYLINE")
    hole = Entity(2, "0", circle_points(5, 5, 5), True, "CIRCLE",
                  center=(5, 5), radius=5, is_circle=True)
    operations = {1: Operation(1, "OUT"), 2: Operation(2, "IN")}
    plan = plan_toolpaths([outer, hole], operations, Params(tool_dia=6))
    kinds = [p.kind for p in plan.passes]
    assert kinds.index("IN") < kinds.index("OUT")
    assert plan.passes[0].entity_id == 2


def test_orientation_climb():
    params = Params(tool_dia=6, climb=True)
    outer = _entity(rectangle(0, 0, 100, 60))
    plan = plan_toolpaths([outer], {0: Operation(0, "OUT")}, params)
    assert signed_area(orient(plan.passes[0].ring, False)) > 0
    assert signed_area(plan.passes[0].ring) > 0


def test_order_is_nearest_neighbor_from_start_point():
    near = Entity(1, "0", [(50.0, 0.0), (60.0, 0.0)], False, "LINE")
    far = Entity(2, "0", [(500.0, 500.0), (510.0, 500.0)], False, "LINE")
    operations = {1: Operation(1, "ON"), 2: Operation(2, "ON")}
    plan = plan_toolpaths([far, near], operations, Params(),)
    assert [p.entity_id for p in plan.passes] == [1, 2]
    assert plan.passes[0].ring[0] == (50.0, 0.0)


def test_pocket_rings_stay_consecutive():
    params = Params(tool_dia=6, stepover=2.5, total_depth=3, step_down=1)
    p1 = Entity(1, "0", rectangle(0, 0, 50, 30), True, "LWPOLYLINE")
    p2 = Entity(2, "0", rectangle(300, 300, 350, 330), True, "LWPOLYLINE")
    operations = {1: Operation(1, "POCKET"), 2: Operation(2, "POCKET")}
    plan = plan_toolpaths([p2, p1], operations, params)
    ids = [p.entity_id for p in plan.passes]
    assert ids.count(1) > 1 and ids.count(2) > 1
    assert ids == [1] * ids.count(1) + [2] * ids.count(2)


def test_order_starts_from_current_home():
    from core.machine_state import get_home, set_home

    left = Entity(1, "0", [(10.0, 0.0), (20.0, 0.0)], False, "LINE")
    right = Entity(2, "0", [(500.0, 0.0), (510.0, 0.0)], False, "LINE")
    operations = {1: Operation(1, "ON"), 2: Operation(2, "ON")}
    original = get_home()
    try:
        set_home(1000.0, 0.0, 28.0)
        plan = plan_toolpaths([left, right], operations, Params())
        assert plan.passes[0].entity_id == 2
    finally:
        set_home(*original)


def test_passes_carry_group_id():
    entity = _entity(rectangle(0, 0, 50, 30))
    entity.group_id = 42
    plan = plan_toolpaths([entity], {0: Operation(0, "OUT")}, Params())
    assert plan.passes[0].group_id == 42


def test_open_edge_warning_is_explicit():
    params = Params(tool_dia=6)
    entity = _entity([(0, 0), (10, 0)], closed=False, source="LINE")
    plan = plan_toolpaths([entity], {0: Operation(0, "OUT")}, params)
    assert any("không thể OUT (cần contour kín)" in w and
               "tự chuyển sang ON (phay trên nét)" in w for w in plan.warnings)


def test_open_edges_of_same_group_form_continuous_chain():
    from core.geometry import explode_entity
    from core.shapes import make_square

    edges = explode_entity(make_square(1, (-100.0, -125.0), 40.0), 10)
    operations = {e.id: Operation(e.id, "ON") for e in edges}
    plan = plan_toolpaths(edges, operations, Params())
    rings = [p.ring for p in plan.passes]
    assert len(rings) == 4
    assert math.dist(rings[0][0], (-120.0, -105.0)) < 1e-6
    for a, b in zip(rings, rings[1:]):
        assert math.dist(a[-1], b[0]) < 1e-6
    assert math.dist(rings[-1][-1], rings[0][0]) < 1e-6


def test_start_point_on_one_of_three_edges_becomes_first_cut_point():
    from core.geometry import explode_entity
    from core.shapes import make_square

    square = make_square(1, (-100.0, -125.0), 40.0)
    edges = explode_entity(square, 10)[:3]
    operations = {e.id: Operation(e.id, "ON") for e in edges}
    start = (-80.0, -125.0)
    params = Params(use_start_offset=True, start_x=start[0], start_y=start[1],
                    anchor_x=start[0], anchor_y=start[1])
    plan = plan_toolpaths(edges, operations, params)
    assert plan.passes[0].ring[0] == start
    assert plan.passes[0].entity_id == edges[1].id
