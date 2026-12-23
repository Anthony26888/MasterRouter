"""M1 tests: DXF loading, flattening and joining."""

from __future__ import annotations

import math

import ezdxf

from core.dxf_loader import load_drawing
from tests.conftest import circle_points, rectangle, write_dxf


def test_load_basic_types(tmp_path):
    path = tmp_path / "basic.dxf"
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    msp.add_line((0, 0), (10, 0))
    msp.add_circle((0, 0), 5)
    msp.add_arc((0, 0), 4, start_angle=0, end_angle=90)
    msp.add_lwpolyline(rectangle(0, 0, 20, 10))
    msp.add_spline([(0, 0), (5, 3), (10, 0)])
    msp.add_text("ignored")
    doc.saveas(str(path))

    result = load_drawing(path, flatten_tol=0.02, join_tol=0.0)
    kinds = {e.source_type for e in result.entities}
    assert {"LINE", "CIRCLE", "ARC", "LWPOLYLINE", "SPLINE"} <= kinds
    assert all(e.source_type != "TEXT" for e in result.entities)
    assert any("TEXT" in warning for warning in result.warnings)

    circle = next(e for e in result.entities if e.source_type == "CIRCLE")
    assert circle.closed
    assert circle.is_circle
    assert math.isclose(circle.radius, 5.0, rel_tol=1e-9)
    # Flattening tolerance: every point lies on the circle within tolerance.
    assert all(
        abs(math.hypot(x, y) - 5.0) <= 0.03 for x, y in circle.points
    )


def test_join_touching_segments(tmp_path):
    path = write_dxf(
        tmp_path / "join.dxf",
        [
            [(0, 0), (10, 0)],
            [(10, 0), (10, 10)],
            [(10, 10), (0, 10)],
            [(0, 10), (0, 0)],
        ],
    )
    result = load_drawing(path, join_tol=0.01)
    assert len(result.entities) == 1
    entity = result.entities[0]
    assert entity.closed
    assert len(entity.points) == 5


def test_negative_coordinates_preserved(tmp_path):
    path = write_dxf(tmp_path / "neg.dxf", [rectangle(-100, -50, -20, -10)])
    result = load_drawing(path)
    xs = [p[0] for p in result.entities[0].points]
    ys = [p[1] for p in result.entities[0].points]
    assert min(xs) == -100 and max(xs) == -20
    assert min(ys) == -50 and max(ys) == -10


def test_translate_option(tmp_path):
    path = write_dxf(tmp_path / "tr.dxf", [circle_points(10, 10, 2)])
    result = load_drawing(path, translate=(5, -3))
    xs = [p[0] for p in result.entities[0].points]
    ys = [p[1] for p in result.entities[0].points]
    assert math.isclose((min(xs) + max(xs)) / 2, 15, abs_tol=0.01)
    assert math.isclose((min(ys) + max(ys)) / 2, 7, abs_tol=0.01)
