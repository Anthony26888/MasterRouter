"""Tests for full-machine simulation: spindle, HOME and phases."""

from __future__ import annotations

from core.gcode_parser import parse_text
from core.simulation import SimConfig, simulate

PROGRAM = """%
O0000(TEST)
G21
G0 G17 G40 G49 G80 G90
T2 M6
G0 G90 G54 X0 Y0 S3500 M3
G43 H2 Z10
Z.5
G1 Z1.2 F400.
G1 X10 F500.
G0 Z10
M5
G91 G28 Z0.
G28 X-200. Y0.
M30
%
"""


def _result():
    return simulate(
        parse_text(PROGRAM),
        SimConfig(cell=1.0, tool_dia=5.0, home_z=10.0, margin=4.0),
    )


def test_timeline_starts_idle_and_ends_at_home_spindle_off():
    result = _result()
    first, last = result.samples[0], result.samples[-1]
    assert first.spindle is False
    assert first.phase == "Chờ lệnh"
    assert abs(last.x - (-200.0)) < 1e-6 and abs(last.y) < 1e-6
    assert abs(last.z - 10.0) < 1e-6
    assert last.spindle is False
    assert last.phase == "Kết thúc"


def test_phases_include_full_operation():
    result = _result()
    phases = {sample.phase for sample in result.samples}
    assert {
        "Đổi dao", "Khởi động trục chính", "Cắt",
        "Dừng trục chính", "Về HOME", "Kết thúc",
    } <= phases


def test_spindle_rpm_from_code():
    result = _result()
    active = [sample for sample in result.samples if sample.spindle]
    assert active and all(sample.rpm == 3500.0 for sample in active)


def test_home_return_does_not_cut():
    result = _result()
    home = [sample for sample in result.samples if sample.phase == "Về HOME"]
    assert home
    assert not any(sample.cutting for sample in home)


def test_events_are_mapped_to_code_lines():
    result = _result()
    assert all(line in result.line_to_sample for line in (5, 6, 12, 13, 14, 15))


def test_no_spindle_events_keeps_cutting_spin():
    program = parse_text("G21\nG90\nG1 X10 F500\n")
    result = simulate(program, SimConfig(cell=1.0, tool_dia=5.0))
    assert any(sample.cutting and sample.spindle for sample in result.samples)
    assert result.samples[-1].spindle is False


def test_include_events_false_keeps_old_toolpath_mode():
    program = parse_text(PROGRAM)
    result = simulate(
        program, SimConfig(cell=1.0, tool_dia=5.0, include_events=False)
    )
    assert not any(sample.phase == "Về HOME" for sample in result.samples)
    assert result.samples[-1].spindle is False


def test_simulation_starts_at_current_home():
    from core.machine_state import get_home, set_home

    original = get_home()
    try:
        set_home(-123.0, 45.0, 28.0)
        result = _result()
        first = result.samples[0]
        assert first.phase == "Chờ lệnh"
        assert abs(first.x - (-123.0)) < 1e-6
        assert abs(first.y - 45.0) < 1e-6
    finally:
        set_home(*original)
