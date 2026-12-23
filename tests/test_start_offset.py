"""Tests cho điểm bắt đầu toolpath (không sửa points gốc)."""

from __future__ import annotations

from core.gcode import generate
from core.models import Operation, Params
from core.shapes import make_rectangle
from core.toolpath import apply_offset, plan_toolpaths, start_offset


def _entities():
    return [make_rectangle(1, (-100.0, -100.0), 20.0, 20.0),
            make_rectangle(2, (100.0, 100.0), 20.0, 20.0)]


def _ops():
    return {1: Operation(1, "ON"), 2: Operation(2, "ON")}


def test_start_offset_keeps_source_points():
    params = Params(use_start_offset=True, start_x=11.0, start_y=22.0,
                    anchor_x=1.0, anchor_y=2.0)
    assert start_offset(params) == (10.0, 20.0)

    entities = _entities()
    before = [list(e.points) for e in entities]
    apply_offset(plan_toolpaths(entities, _ops(), params), *start_offset(params))
    assert [list(e.points) for e in entities] == before


def test_generated_gcode_starts_at_selected_point_on_path():
    entities = _entities()
    params = Params(
        use_start_offset=True,
        start_x=90.0, start_y=90.0,
        anchor_x=90.0, anchor_y=90.0,
    )
    result = generate(entities, _ops(), params)
    assert result.plan.passes[0].entity_id == 2
    assert result.plan.passes[0].ring[0] == (90.0, 90.0)
    assert "G0 G90 G54 X90 Y90" in result.text


def test_disabled_offset_keeps_original_order():
    params = Params(use_start_offset=False, start_x=999.0, start_y=999.0)
    assert start_offset(params) == (0.0, 0.0)
    plan = plan_toolpaths(_entities(), _ops(), params)
    assert plan.passes[0].entity_id == 1


def test_order_uses_anchor_when_offset_enabled():
    params = Params(use_start_offset=True, start_x=100.0, start_y=100.0,
                    anchor_x=-100.0, anchor_y=-100.0)
    plan = plan_toolpaths(_entities(), _ops(), params)
    assert plan.passes[0].entity_id == 1


def test_simulation_rapids_from_home_to_start():
    from core.gcode_parser import parse_text
    from core.machine_state import get_home
    from core.simulation import SimConfig, simulate

    entities = _entities()
    params = Params(use_start_offset=True, start_x=90.0, start_y=90.0,
                    anchor_x=90.0, anchor_y=90.0)
    result = generate(entities, _ops(), params)
    sim = simulate(parse_text(result.text), SimConfig(cell=1.0, tool_dia=5.0))
    hx, hy, _ = get_home()
    assert abs(sim.samples[0].x - hx) < 1e-6
    assert abs(sim.samples[0].y - hy) < 1e-6
    rapid = [s for s in sim.samples if s.phase == "Tiếp cận"]
    assert any(abs(s.x - 90.0) < 0.6 and abs(s.y - 90.0) < 0.6 for s in rapid)


def test_hybrid_offset_moves_whole_program_to_start():
    entities = _entities()
    params = Params(use_start_offset=True, start_x=11.0, start_y=22.0,
                    anchor_x=-90.0, anchor_y=-90.0)
    result = generate(entities, _ops(), params)
    assert result.plan.passes[0].entity_id == 1
    assert result.plan.passes[0].ring[0] == (11.0, 22.0)
    assert "G0 G90 G54 X11 Y22" in result.text
