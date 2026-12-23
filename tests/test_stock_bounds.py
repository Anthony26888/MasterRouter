"""Phôi mô phỏng phải khớp bảng vẽ, không bị kéo theo điểm HOME (0,0)."""

from __future__ import annotations

from pathlib import Path

from core.gcode_parser import parse_file
from core.simulation import SimConfig, simulate, simulation_bounds


def test_stock_matches_drawing_bounds():
    program = parse_file(
        Path(__file__).resolve().parents[1] / "samples" / "sample_outer_hole.nc"
    )
    result = simulate(program, SimConfig(cell=0.5, tool_dia=5.0))
    x0, y0, x1, y1 = simulation_bounds(result)
    # Phôi bám đúng vùng toolpath (đã gồm bù dao OUT), không dính điểm HOME.
    cut = [
        s for s in result.samples
        if s.kind in ("linear", "arc") and s.phase not in ("Về HOME", "Chờ lệnh", "Kết thúc")
    ]
    assert abs(x0 - min(s.x for s in cut)) < 1e-6
    assert abs(y0 - min(s.y for s in cut)) < 1e-6
    assert x1 >= max(s.x for s in cut)
    assert y1 >= max(s.y for s in cut)
    assert abs(x0 - (-2.5)) < 1e-6
    assert result.board_thickness == 18.0
    assert result.board_bottom == -18.0


def test_home_point_does_not_expand_stock():
    program = parse_file(
        Path(__file__).resolve().parents[1] / "samples" / "sample_outer_hole.nc"
    )
    result = simulate(program, SimConfig(cell=0.5, tool_dia=5.0))
    home_samples = [s for s in result.samples if s.phase == "Về HOME"]
    assert home_samples
    x0, y0, _, _ = simulation_bounds(result)
    # HOME ở (-200,0), nhưng gốc phôi vẫn bằng min của đường cắt.
    assert x0 > min(s.x for s in home_samples)
    home_last = home_samples[-1]
    assert abs(home_last.x - (-200.0)) < 1e-6 and abs(home_last.y) < 1e-6


def test_board_outline_from_dxf_entities():
    from core.dxf_loader import load_drawing
    from core.simulation import board_outline_from_entities, board_shape

    entities = load_drawing(
        Path(__file__).resolve().parents[1] / "samples" / "sample_outer_hole.dxf"
    ).entities
    rings = board_outline_from_entities(entities)
    assert rings
    parts = board_shape(rings)
    assert parts
    exterior, holes = parts[0]
    assert len(exterior) >= 3
    # Mẫu có một vòng tròn khép kín → biên phôi là đĩa, không có lỗ.
    assert isinstance(holes, list)


def test_simulate_keeps_outline_in_result():
    program = parse_file(
        Path(__file__).resolve().parents[1] / "samples" / "sample_outer_hole.nc"
    )
    outline = [[(0, 0), (10, 0), (10, 10), (0, 10)]]
    result = simulate(
        program, SimConfig(cell=0.5, tool_dia=5.0, board_outline=outline)
    )
    assert result.board_outline == outline
