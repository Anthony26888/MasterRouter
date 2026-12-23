"""Kiểm tra bbox/center file NC Mastercam tham chiếu và soft limits."""

from __future__ import annotations

from pathlib import Path

from core.coordinates import (
    MASTERCAM_LIMITS,
    center_offset,
    moves_bounds,
    nc_bounds,
)
from core.gcode_parser import parse_file

REF = Path(__file__).resolve().parents[1] / "tests" / "data" / "mastercam_reference.nc"


def test_mastercam_reference_bounds():
    bounds = nc_bounds(REF)
    assert bounds is not None
    assert abs(bounds[0] - (-114.76)) < 1e-6
    assert abs(bounds[1] - (-115.409)) < 1e-6
    assert bounds[3] == 0.0
    assert bounds[4] == 0.0
    assert abs(bounds[2] - (-1.2)) < 1e-6
    assert abs(bounds[5] - 10.0) < 1e-6


def test_reference_inside_default_soft_limits():
    bounds = nc_bounds(REF)
    assert bounds is not None
    assert MASTERCAM_LIMITS.violations(bounds) == []


def test_soft_limits_detect_out_of_range():
    bad = (-116.0, -251.0, -29.0, 1.0, 1.0, 11.0)
    messages = MASTERCAM_LIMITS.violations(bad)
    assert len(messages) == 3
    assert "X" in messages[0] and "Y" in messages[1] and "Z" in messages[2]


def test_center_offset():
    current = (-2.5, -2.5, 0.0, 102.5, 62.5, 0.0)
    reference = nc_bounds(REF)
    assert reference is not None
    dx, dy = center_offset(current, reference)
    moved = (current[0] + dx, current[1] + dy,
             current[3] + dx, current[4] + dy)
    assert abs((moved[0] + moved[2]) / 2 - (reference[0] + reference[3]) / 2) < 1e-6
    assert abs((moved[1] + moved[3]) / 2 - (reference[1] + reference[4]) / 2) < 1e-6


def test_moves_bounds_from_program():
    program = parse_file(REF)
    bounds = moves_bounds(program.moves)
    assert bounds == nc_bounds(REF)


def test_violations_xy_ignores_safe_z():
    from core.coordinates import WORK_LIMITS

    bounds = (-200.0, -250.0, -1.2, 0.0, 0.0, 10.0)
    assert WORK_LIMITS.violations(bounds)
    assert WORK_LIMITS.violations_xy(bounds) == []


def test_violations_xy_still_checks_x_y():
    from core.coordinates import WORK_LIMITS

    bounds = (-201.0, -251.0, -1.2, 1.0, 1.0, 10.0)
    messages = WORK_LIMITS.violations_xy(bounds)
    assert len(messages) == 2 and "X" in messages[0] and "Y" in messages[1]
