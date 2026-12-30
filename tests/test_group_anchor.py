"""Tests cho nhóm hình (chọn trên canvas) và căn nhóm vào điểm cố định G."""

from __future__ import annotations

import math

import pytest

from core.coordinates import (
    group_anchor_offset,
    group_bbox,
    reset_coordinates,
    set_anchor,
)
from core.gcode import generate
from core.models import Group, Operation, Params, Project
from core.shapes import make_rectangle
from core.toolpath import apply_entity_offsets, plan_toolpaths


@pytest.fixture(autouse=True)
def _reset_anchor():
    reset_coordinates()
    yield
    reset_coordinates()


def _entities():
    """Hai hình chữ nhật: hình 1 tại (0,0)-(20,10), hình 2 tại (50,0)-(70,10)."""
    return [
        make_rectangle(1, (0.0, 0.0), 20.0, 10.0, anchor_mode="corner"),
        make_rectangle(2, (50.0, 0.0), 20.0, 10.0, anchor_mode="corner"),
    ]


def _ops():
    return {1: Operation(1, "ON"), 2: Operation(2, "ON")}


def test_group_bbox_only_covers_group_members():
    entities = _entities()
    bbox = group_bbox(entities, [2])
    assert bbox == (50.0, 0.0, 70.0, 10.0)
    assert group_bbox(entities, []) == (0.0, 0.0, 0.0, 0.0)


def test_group_anchor_offset_uses_selected_corner():
    set_anchor(-42.0, 8.0, "BL")
    bbox = group_bbox(_entities(), [2])
    dx, dy = group_anchor_offset(bbox)
    assert (dx, dy) == (-92.0, 8.0)
    corner = (bbox[0] + dx, bbox[1] + dy)
    assert corner == pytest.approx((-42.0, 8.0))


def test_apply_entity_offsets_moves_only_listed_entities():
    plan = plan_toolpaths(_entities(), _ops(), Params())
    moved = apply_entity_offsets(plan, {2: (5.0, -3.0)})
    by_entity = {}
    for pass_ in moved.passes:
        by_entity.setdefault(pass_.entity_id, []).extend(pass_.ring)
    xs2 = [p[0] for p in by_entity[2]]
    ys2 = [p[1] for p in by_entity[2]]
    assert min(xs2) == pytest.approx(50.0 + 5.0)
    assert min(ys2) == pytest.approx(0.0 - 3.0)
    xs1 = [p[0] for p in by_entity[1]]
    assert min(xs1) == pytest.approx(0.0)


def test_generate_with_entity_offsets_only_moves_that_group():
    params = Params()
    result = generate(_entities(), _ops(), params, entity_offsets={2: (5.0, -3.0)})
    by_entity = {}
    for pass_ in result.plan.passes:
        by_entity.setdefault(pass_.entity_id, []).extend(pass_.ring)
    xs2 = [p[0] for p in by_entity[2]]
    assert min(xs2) == pytest.approx(55.0)
    xs1 = [p[0] for p in by_entity[1]]
    assert min(xs1) == pytest.approx(0.0)


def test_generate_without_offsets_keeps_original_positions():
    params = Params()
    result = generate(_entities(), _ops(), params)
    xs = [p[0] for pass_ in result.plan.passes for p in pass_.ring]
    ys = [p[1] for pass_ in result.plan.passes for p in pass_.ring]
    assert min(xs) == pytest.approx(0.0)
    assert min(ys) == pytest.approx(0.0)


def test_group_offsets_add_comment_to_nc():
    params = Params()
    result = generate(_entities(), _ops(), params, entity_offsets={2: (5.0, -3.0)})
    assert "(GROUPS 1 E2X5.0Y-3.0)" in result.text


def test_project_roundtrip_keeps_groups(tmp_path):
    project = Project(
        entities=_entities(),
        operations={"1": Operation(1, "ON")},
        groups=[Group(ids=[1, 2], offset_x=12.5, offset_y=-4.25)],
    )
    path = tmp_path / "demo.mrc"
    project.to_dict()
    from core.project_io import open_project, save_project

    save_project(path, project)
    loaded = open_project(path)
    assert len(loaded.groups) == 1
    assert loaded.groups[0].ids == [1, 2]
    assert loaded.groups[0].offset_x == pytest.approx(12.5)
    assert loaded.groups[0].offset_y == pytest.approx(-4.25)


def test_project_without_groups_still_loads():
    data = Project(entities=_entities()).to_dict()
    data.pop("groups", None)
    restored = Project.from_dict(data)
    assert restored.groups == []


def test_group_geometry_math_matches_formula():
    set_anchor(-42.0, 8.0, "TR")
    entities = _entities()
    bbox = group_bbox(entities, [1])
    dx, dy = group_anchor_offset(bbox)
    corner = (bbox[2] + dx, bbox[3] + dy)
    assert corner[0] == pytest.approx(-42.0)
    assert corner[1] == pytest.approx(8.0)
    assert math.isclose(math.hypot(dx, dy), math.hypot(-62.0, -2.0))
