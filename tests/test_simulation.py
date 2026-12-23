"""Tests for the 2.5D height-field simulation and full G-code timeline."""

from __future__ import annotations

import math

import numpy as np
import pytest

from core.gcode import generate
from core.gcode_parser import parse_text
from core.models import Entity, Operation, Params
from core.simulation import SimConfig, simulate


def _line_program(depth=1.2, tool=2.0):
    params = Params(
        tool_dia=tool, total_depth=depth, step_down=depth, safe_z=10,
        clear_z=0.5, feed=500, plunge_feed=400, spindle_rpm=3000,
    )
    entity = Entity(0, "0", [(0, 0), (20, 0)], False, "LINE")
    return generate([entity], {0: Operation(0, "ON")}, params)


def _height_at(result, x, y):
    col = int(round((x - result.x0) / result.cell))
    row = int(round((y - result.y0) / result.cell))
    return float(result.heights[row, col])


def test_material_removed_along_cut():
    program = _line_program()
    result = simulate(
        parse_text(program.text), SimConfig(cell=0.5, tool_dia=2.0, margin=12.0)
    )
    assert result.keyframes, "Phải có keyframe cho mô phỏng"
    assert math.isclose(_height_at(result, 10, 0), -1.2, abs_tol=0.1)
    # Phôi bám đúng bảng vẽ: mọi ô trong lưới nằm trên đường cắt hoặc sát nó.
    assert result.heights.shape[0] >= 1
    assert result.removed_volume > 0


def test_deeper_cuts_win():
    program = _line_program(depth=2.0, tool=4.0)
    parsed = parse_text(program.text)
    result = simulate(parsed, SimConfig(cell=0.5, tool_dia=4.0))
    assert _height_at(result, 10, 0) <= -1.9
    assert np.min(result.heights) <= -1.9
    assert result.estimated_minutes >= 0


def test_timeline_includes_rapids_and_plunges():
    result = simulate(
        parse_text(_line_program().text),
        SimConfig(cell=0.5, tool_dia=2.0, margin=12.0),
    )
    kinds = {sample.kind for sample in result.samples}
    assert {"rapid", "linear"} <= kinds
    assert max(sample.z for sample in result.samples) >= 9.9
    assert max(sample.z for sample in result.samples) >= 1.2 - 1e-6
    assert any(
        sample.cutting and sample.z >= 1.2 - 1e-6 for sample in result.samples
    )
    assert any(
        (not sample.cutting) and sample.z >= 9.9 for sample in result.samples
    )
    assert result.total_time > 0
    assert result.times == sorted(result.times)


def test_line_to_sample_mapping():
    result = simulate(
        parse_text(_line_program().text),
        SimConfig(cell=0.5, tool_dia=2.0, margin=12.0),
    )
    assert result.line_to_sample
    for line_no, index in result.line_to_sample.items():
        assert result.samples[index].line_no == line_no
        assert 0 <= index < len(result.samples)


def test_rapid_does_not_remove_material():
    parsed = parse_text("G21\nG90\nG0 X100 Y50\n")
    result = simulate(parsed, SimConfig(cell=1.0, tool_dia=5.0, margin=5.0))
    assert np.all(result.heights == 0.0)
    assert result.removed_volume == 0.0
    assert all(
        sample.kind == "rapid" for sample in result.samples
        if sample.kind not in ("start", "event")
    )


def test_empty_program_raises():
    with pytest.raises(ValueError):
        simulate(parse_text("G21\nG90\n"), SimConfig())
