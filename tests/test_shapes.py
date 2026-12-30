"""Tests for user-created CAD geometry builders (core/shapes.py)."""

from __future__ import annotations

import math

import pytest

from core.gcode import generate
from core.geometry import bounding_box, is_closed, polyline_length
from core.models import Operation, Params
from core.shapes import (
    make_circle,
    make_hexagon,
    make_line,
    make_rectangle,
    make_square,
    make_triangle,
    next_entity_id,
)


def test_next_entity_id():
    assert next_entity_id([]) == 1
    e1 = make_line(5, (0, 0), 10)
    e2 = make_square(12, (0, 0), 20)
    assert next_entity_id([e1, e2]) == 13


def test_make_line_dimensions_and_angle():
    line = make_line(1, (10.0, 20.0), 50.0, angle_deg=90.0)
    assert line.closed is False
    assert line.source_type == "LINE"
    assert len(line.points) == 2
    assert math.isclose(polyline_length(line.points), 50.0, rel_tol=1e-6)
    assert math.isclose(line.points[1][0], 10.0, abs_tol=1e-6)
    assert math.isclose(line.points[1][1], 70.0, abs_tol=1e-6)
    with pytest.raises(ValueError):
        make_line(1, (0, 0), 0)


def test_make_square_and_rectangle():
    sq = make_square(2, (0.0, 0.0), 40.0, anchor_mode="center")
    assert sq.closed is True
    assert is_closed(sq.points)
    assert bounding_box(sq.points) == (-20.0, -20.0, 20.0, 20.0)

    rect = make_rectangle(3, (5.0, 10.0), 60.0, 30.0, anchor_mode="corner")
    assert rect.closed is True
    assert bounding_box(rect.points) == (5.0, 10.0, 65.0, 40.0)


def test_anchor_modes_for_rectangle_square_triangle():
    cases = {
        "center": (-30.0, -20.0, 30.0, 20.0),
        "bottom_left": (0.0, 0.0, 60.0, 40.0),
        "top_left": (0.0, -40.0, 60.0, 0.0),
        "top_right": (-60.0, -40.0, 0.0, 0.0),
        "bottom_right": (-60.0, 0.0, 0.0, 40.0),
    }
    for mode, expected in cases.items():
        assert bounding_box(
            make_rectangle(1, (0.0, 0.0), 60.0, 40.0, anchor_mode=mode).points
        ) == expected
        h = 40.0 * math.sqrt(3.0) / 2.0
        tri_box = bounding_box(
            make_triangle(3, (0.0, 0.0), 40.0, height_mm=h, anchor_mode=mode).points
        )
        assert tri_box[2] - tri_box[0] == pytest.approx(40.0)
        assert tri_box[3] - tri_box[1] == pytest.approx(h)

    assert bounding_box(
        make_square(2, (0.0, 0.0), 40.0, anchor_mode="top_right").points
    ) == (-40.0, -40.0, 0.0, 0.0)
    assert bounding_box(
        make_triangle(3, (0.0, 0.0), 40.0, height_mm=30.0, anchor_mode="top_left").points
    ) == (0.0, -30.0, 40.0, 0.0)
    assert bounding_box(
        make_triangle(3, (0.0, 0.0), 40.0, height_mm=30.0, anchor_mode="bottom_right").points
    ) == (-40.0, 0.0, 0.0, 30.0)


def test_make_circle_metadata_and_diameter():
    circle = make_circle(4, (-50.0, -60.0), 20.0)
    assert circle.closed is True
    assert circle.is_circle is True
    assert circle.source_type == "CIRCLE"
    assert circle.center == (-50.0, -60.0)
    assert math.isclose(circle.radius or 0.0, 10.0, abs_tol=1e-9)
    x0, y0, x1, y1 = bounding_box(circle.points)
    assert math.isclose(x1 - x0, 20.0, abs_tol=0.05)
    assert math.isclose(y1 - y0, 20.0, abs_tol=0.05)


def test_make_triangle_equilateral_and_custom():
    tri = make_triangle(5, (0.0, 0.0), 40.0, height_mm=None, anchor_mode="corner")
    assert tri.closed is True
    assert len(tri.points) == 4
    x0, y0, x1, y1 = bounding_box(tri.points)
    assert math.isclose(x1 - x0, 40.0, abs_tol=1e-6)
    assert math.isclose(y1 - y0, 40.0 * math.sqrt(3) / 2.0, abs_tol=1e-6)

    custom = make_triangle(6, (0.0, 0.0), 30.0, height_mm=50.0, anchor_mode="corner")
    cx0, cy0, cx1, cy1 = bounding_box(custom.points)
    assert (cx0, cy0, cx1, cy1) == (0.0, 0.0, 30.0, 50.0)


def test_make_hexagon_regular_side_lengths():
    hex_ent = make_hexagon(7, (0.0, 0.0), 25.0, flat_top=True)
    assert hex_ent.closed is True
    assert len(hex_ent.points) == 7
    for a, b in zip(hex_ent.points, hex_ent.points[1:]):
        assert math.isclose(math.dist(a, b), 25.0, rel_tol=1e-6)


def test_created_shapes_generate_valid_gcode():
    rect = make_rectangle(1, (-100.0, -100.0), 60.0, 40.0)
    circle = make_circle(2, (-100.0, -100.0), 20.0)
    line = make_line(3, (-50.0, -50.0), 30.0, angle_deg=0.0)
    ops = {
        1: Operation(1, "OUT"),
        2: Operation(2, "IN"),
        3: Operation(3, "ON"),
    }
    res = generate([rect, circle, line], ops, Params())
    assert res.ok
    assert res.cut_length > 0
    assert "M30" in res.text


def test_translate_entity_preserves_metadata():
    from core.geometry import translate_entities

    circle = make_circle(9, (-50.0, -60.0), 20.0)
    moved = translate_entities([circle], 10.0, -5.0)[0]
    assert moved.id == 9 and moved.layer == circle.layer
    assert moved.is_circle and moved.radius == circle.radius
    assert moved.center == (-40.0, -65.0)
    x0, y0, x1, y1 = bounding_box(moved.points)
    assert x0 == pytest.approx(-50.0) and x1 == pytest.approx(-30.0)
    assert y0 == pytest.approx(-75.0, abs=0.05) and y1 == pytest.approx(-55.0, abs=0.05)
    assert circle.center == (-50.0, -60.0)
