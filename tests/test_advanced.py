"""M7 tests: arc output (G2/G3), ramp, tabs and roughing."""

from __future__ import annotations

import math

from core.gcode import generate
from core.gcode_parser import parse_text
from core.models import Entity, Operation, Params
from tests.conftest import circle_points, rectangle


def _circle_entity(radius=10.0):
    return Entity(0, "0", circle_points(0, 0, radius), True, "CIRCLE",
                  center=(0, 0), radius=radius, is_circle=True)


def test_arc_output_for_circle():
    params = Params(tool_dia=6, curve_mode="arc")
    result = generate([_circle_entity(10)], {0: Operation(0, "IN")}, params)
    text = result.text
    assert "G3" in text or "G2" in text
    assert "I" in text and "J" in text
    parsed = parse_text(text)
    assert any(move.kind == "arc" for move in parsed.moves)
    radii = [
        math.hypot(move.start[0], move.start[1])
        for move in parsed.moves
        if move.kind == "arc"
    ]
    assert all(math.isclose(r, 7.0, abs_tol=0.05) for r in radii)


def test_linear_mode_has_no_arcs():
    params = Params(tool_dia=6, curve_mode="linear")
    result = generate([_circle_entity(10)], {0: Operation(0, "IN")}, params)
    parsed = parse_text(result.text)
    assert not any(move.kind == "arc" for move in parsed.moves)


def test_ramp_entry_moves_diagonally():
    params = Params(
        tool_dia=6, total_depth=6, step_down=3, ramp=True, ramp_angle=5
    )
    entity = Entity(0, "0", rectangle(0, 0, 100, 60), True, "LWPOLYLINE")
    result = generate([entity], {0: Operation(0, "OUT")}, params)
    diagonal = [
        line for line in result.text.splitlines()
        if line.startswith("G1") and "X" in line and "Z" in line
    ]
    assert diagonal, "Ramp phải tạo chuyển động X/Y/Z đồng thời"


def test_tabs_raise_tool():
    params = Params(
        tool_dia=6, total_depth=3, step_down=3, tabs=True,
        tab_count=4, tab_width=3, tab_height=1.5,
    )
    entity = Entity(0, "0", rectangle(0, 0, 100, 60), True, "LWPOLYLINE")
    result = generate([entity], {0: Operation(0, "OUT")}, params)
    parsed = parse_text(result.text)
    raised = [
        move.end[2] for move in parsed.moves if 1.0 < move.end[2] < 3.0
    ]
    assert raised
    peak = min(raised)
    assert peak >= 1.5 - 1e-6
    assert peak > 0


def test_roughing_adds_second_contour():
    plain = generate(
        [Entity(0, "0", rectangle(0, 0, 100, 60), True, "LWPOLYLINE")],
        {0: Operation(0, "OUT")},
        Params(tool_dia=6, roughing=False),
    )
    rough = generate(
        [Entity(0, "0", rectangle(0, 0, 100, 60), True, "LWPOLYLINE")],
        {0: Operation(0, "OUT")},
        Params(tool_dia=6, roughing=True, finish_allowance=0.2),
    )
    assert len(rough.plan.passes) == len(plain.plan.passes) + 1
    widths = [
        round(p.ring[0][0] - min(q[0] for q in p.ring), 3) for p in rough.plan.passes
    ]
    assert len(set(widths)) >= 1
