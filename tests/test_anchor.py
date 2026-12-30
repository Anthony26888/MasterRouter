"""Tests cho định vị phôi theo điểm cố định (ốc eto) và góc bao bản vẽ."""

from __future__ import annotations

import math

import pytest

from core.coordinates import (
    anchor_legs,
    anchor_offset,
    anchor_snap,
    bbox_corner,
    get_anchor,
    reset_coordinates,
    set_anchor,
)
from core.gcode import generate
from core.geometry import bounding_box
from core.models import Operation, Params
from core.shapes import make_rectangle
from core.toolpath import plan_toolpaths


@pytest.fixture(autouse=True)
def _reset_anchor():
    reset_coordinates()
    yield
    reset_coordinates()


def _entities():
    """Hình chữ nhật 20×10 với góc trái-dưới tại (0, 0)."""
    return [make_rectangle(1, (0.0, 0.0), 20.0, 10.0, anchor_mode="corner")]


def _bbox():
    return bounding_box(p for e in _entities() for p in e.points)


def test_bbox_corner_for_four_directions():
    bbox = (0.0, 0.0, 20.0, 10.0)
    assert bbox_corner(bbox, "BL") == (0.0, 0.0)
    assert bbox_corner(bbox, "BR") == (20.0, 0.0)
    assert bbox_corner(bbox, "TL") == (0.0, 10.0)
    assert bbox_corner(bbox, "TR") == (20.0, 10.0)
    assert bbox_corner(bbox, "XX") == (0.0, 0.0)


def test_anchor_offset_moves_selected_corner_onto_anchor():
    set_anchor(-42.0, 8.0, "BR")
    dx, dy = anchor_offset(_bbox())
    assert (dx, dy) == (-62.0, 8.0)
    corner = bbox_corner(_bbox(), "BR")
    assert math.isclose(corner[0] + dx, -42.0)
    assert math.isclose(corner[1] + dy, 8.0)


def test_anchor_snap_hits_when_close_and_misses_when_far():
    set_anchor(-42.0, 8.0, "BL", snap_tol=1.5)
    offset, snapped, distance = anchor_snap(_bbox(), (0.0, 0.0))
    assert not snapped
    assert distance == pytest.approx(math.hypot(42.0, 8.0))

    offset, snapped, distance = anchor_snap(_bbox(), (-41.0, 7.0))
    assert snapped
    assert offset == (-42.0, 8.0)
    assert distance == pytest.approx(math.hypot(1.0, 1.0))


def test_anchor_snap_returns_original_offset_when_out_of_tolerance():
    set_anchor(-42.0, 8.0, "BL", snap_tol=0.5)
    offset, snapped, _ = anchor_snap(_bbox(), (-40.0, 6.0))
    assert not snapped
    assert offset == (-40.0, 6.0)


def test_anchor_legs_follow_corner_direction():
    set_anchor(-10.0, -20.0, "BL")
    horizontal, vertical = anchor_legs((-10.0, -20.0), "BL", 5.0)
    assert horizontal == ((-10.0, -20.0), (-5.0, -20.0))
    assert vertical == ((-10.0, -20.0), (-10.0, -15.0))

    horizontal, vertical = anchor_legs((-10.0, -20.0), "TR", 5.0)
    assert horizontal == ((-10.0, -20.0), (-15.0, -20.0))
    assert vertical == ((-10.0, -20.0), (-10.0, -25.0))


def test_get_anchor_defaults_and_normalisation():
    set_anchor(1.0, 2.0, "ZZ", visible=False, snap_tol=-3.0, size_px=1.0)
    anchor = get_anchor()
    assert anchor.corner == "BL"
    assert anchor.visible is False
    assert anchor.snap_tol == 0.0
    assert anchor.size_px == 3.0


def test_generate_applies_anchor_offset_once():
    params = Params(use_anchor=True, translate_x=7.0, translate_y=-3.0)
    result = generate(_entities(), {1: Operation(1, "ON")}, params)
    xs = [p[0] for p in (pt for pas in result.plan.passes for pt in pas.ring)]
    ys = [p[1] for p in (pt for pas in result.plan.passes for pt in pas.ring)]
    assert min(xs) == pytest.approx(7.0)
    assert min(ys) == pytest.approx(-3.0)


def test_anchor_offset_not_applied_when_disabled():
    params = Params(use_anchor=False, translate_x=7.0, translate_y=-3.0)
    result = generate(_entities(), {1: Operation(1, "ON")}, params)
    xs = [p[0] for pas in result.plan.passes for p in pas.ring]
    ys = [p[1] for pas in result.plan.passes for p in pas.ring]
    assert min(xs) == pytest.approx(0.0)
    assert min(ys) == pytest.approx(0.0)


def test_anchor_and_start_offset_are_mutually_exclusive():
    """Bật điểm neo thì offset điểm đầu không được cộng dồn."""
    params = Params(
        use_anchor=True, translate_x=7.0, translate_y=-3.0,
        use_start_offset=True, start_x=100.0, start_y=100.0,
        anchor_x=0.0, anchor_y=0.0,
    )
    result = generate(_entities(), {1: Operation(1, "ON")}, params)
    xs = [p[0] for pas in result.plan.passes for p in pas.ring]
    ys = [p[1] for pas in result.plan.passes for p in pas.ring]
    assert min(xs) == pytest.approx(7.0)
    assert min(ys) == pytest.approx(-3.0)


def test_plan_toolpaths_keeps_source_points_untouched():
    entities = _entities()
    before = [list(e.points) for e in entities]
    params = Params(use_anchor=True, translate_x=7.0, translate_y=-3.0)
    plan = plan_toolpaths(entities, {1: Operation(1, "ON")}, params)
    assert [list(e.points) for e in entities] == before
    assert plan.passes


def test_mach3_header_reports_anchor():
    set_anchor(-42.0, 8.0, "BL")
    params = Params(use_anchor=True, translate_x=7.0, translate_y=-3.0)
    result = generate(_entities(), {1: Operation(1, "ON")}, params)
    assert "(ANCHOR G X-42 Y8 CORNER BL OFFSET X7 Y-3)" in result.text
