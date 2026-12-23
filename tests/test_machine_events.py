"""Tests for M3/M4/M5/M6/G28/S parsing and machine-event ordering."""

from __future__ import annotations

from core.gcode_parser import parse_text

PROGRAM = """%
O0000(TEST)
G21
G0 G17 G40 G49 G80 G90
T2 M6
G0 G90 G54 X0 Y0 A0. S3500 M3
G43 H2 Z10
Z.5
G1 Z1.2 F400.
G1 X10 F500.
G0 Z10
M5
G91 G28 Z0.
G28 X0. Y0. A0.
M30
%
"""


def test_machine_events_parsed_in_order():
    program = parse_text(PROGRAM)
    assert [event.kind for event in program.events] == [
        "tool_change", "spindle_on", "spindle_off",
        "home_z", "home_xy", "program_end",
    ]
    assert [event.line_no for event in program.events] == [5, 6, 12, 13, 14, 15]
    orders = [event.order for event in program.events]
    assert orders == sorted(orders)


def test_spindle_rpm_from_s_word():
    program = parse_text(PROGRAM)
    on = next(event for event in program.events if event.kind == "spindle_on")
    assert on.rpm == 3500.0


def test_g28_does_not_create_normal_move():
    program = parse_text(PROGRAM)
    home_lines = {14, 15}
    assert not any(move.line_no in home_lines for move in program.moves)


def test_feed_and_moves_still_parsed():
    program = parse_text(PROGRAM)
    assert program.moves
    assert any(move.kind == "linear" and move.feed == 500.0
               for move in program.moves)
