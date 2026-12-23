"""Kiểm tra xoay bản vẽ 0/90 độ và căn khung Mastercam."""

from __future__ import annotations

from pathlib import Path

from core.coordinates import center_work_area_offset, suggest_rotation
from core.dxf_loader import load_drawing
from core.geometry import entities_bbox, rotate_entities
from core.models import Entity, Project
from core.project_io import open_project, save_project

RECT = [
    Entity(
        id=0, layer="0",
        points=[(0, 0), (100, 0), (100, 20), (0, 20), (0, 0)],
        closed=True, source_type="LWPOLYLINE",
    )
]


def test_rotate_zero_keeps_geometry():
    result = rotate_entities(RECT, 0)
    assert entities_bbox(result) == entities_bbox(RECT)
    assert result[0].id == RECT[0].id
    assert result is not RECT  # bản sao, không sửa gốc


def test_rotate_90_swaps_width_height_around_center():
    result = rotate_entities(RECT, 90)
    x0, y0, x1, y1 = entities_bbox(result)
    assert abs((x1 - x0) - 20) < 1e-6
    assert abs((y1 - y0) - 100) < 1e-6
    assert abs((x0 + x1) / 2 - 50) < 1e-6
    assert abs((y0 + y1) / 2 - 10) < 1e-6
    assert result[0].closed and result[0].id == 0 and result[0].layer == "0"


def test_rotate_arc_angles():
    arc = Entity(
        id=1, layer="0", points=[(1, 0), (0, 1), (-1, 0)],
        closed=False, source_type="ARC", center=(0, 0), radius=1,
        start_angle=10, end_angle=90,
    )
    result = rotate_entities([arc], 90)
    assert result[0].start_angle == 100
    assert result[0].end_angle == 180
    # Tâm bbox của 3 điểm là (0, 0.5); xoay 90° → (0.5, 0.5).
    assert abs(result[0].center[0] - 0.5) < 1e-6
    assert abs(result[0].center[1] - 0.5) < 1e-6


def test_suggest_rotation_for_mastercam_area():
    assert suggest_rotation(RECT, 5.0) == 0
    tall = rotate_entities(RECT, 90)
    # Cả 0° và 90° đều vừa khung 115x250 mm; gợi ý vẫn là góc hợp lệ.
    assert suggest_rotation(tall, 5.0) in (0, 90)


def test_center_work_area_offset():
    dx, dy = center_work_area_offset(tall := rotate_entities(RECT, 90))
    moved = [
        Entity(
            id=e.id, layer=e.layer,
            points=[(p[0] + dx, p[1] + dy) for p in e.points],
            closed=e.closed, source_type=e.source_type,
        )
        for e in tall
    ]
    x0, y0, x1, y1 = entities_bbox(moved)
    assert abs((x0 + x1) / 2 - (-57.5)) < 1e-6
    assert abs((y0 + y1) / 2 - (-125.0)) < 1e-6


def test_rotated_entities_roundtrip_mrc(tmp_path: Path):
    rotated = rotate_entities(RECT, 90)
    path = tmp_path / "rotated.mrc"
    save_project(path, Project(entities=rotated))
    loaded = open_project(path)
    assert entities_bbox(loaded.entities) == entities_bbox(rotated)
    assert loaded.entities[0].id == 0


def test_rotate_real_dxf(tmp_path: Path):
    dxf = Path(__file__).resolve().parents[1] / "samples" / "sample_outer_hole.dxf"
    entities = load_drawing(dxf).entities
    rotated = rotate_entities(entities, 90)
    assert len(rotated) == len(entities)
    x0, y0, x1, y1 = entities_bbox(rotated)
    assert abs((x1 - x0) - 60) < 1e-6
    assert abs((y1 - y0) - 100) < 1e-6
