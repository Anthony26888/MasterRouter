"""Tests cho khoảng cách mm khi kéo hình (core/measure.py)."""

from __future__ import annotations

import pytest

from core.coordinates import WORK_LIMITS, SoftLimits
from core.measure import frame_guides, measure_guides, neighbor_guides


def test_frame_guides_all_four_sides():
    guides = frame_guides((10.0, 20.0, 30.0, 40.0))
    assert guides["left"].distance == pytest.approx(210.0)
    assert guides["right"].distance == pytest.approx(-30.0)
    assert guides["bottom"].distance == pytest.approx(270.0)
    assert guides["top"].distance == pytest.approx(-40.0)
    assert guides["right"].outside is True


def test_neighbor_left_when_y_ranges_overlap():
    guides = neighbor_guides((-60.0, -10.0, -20.0, 10.0), {7: (-100.0, -5.0, -80.0, 5.0)})
    assert set(guides) == {"left"}
    assert guides["left"].distance == pytest.approx(20.0)
    assert guides["left"].target_id == 7


def test_neighbor_ignored_when_no_overlap():
    guides = neighbor_guides((-60.0, -10.0, -20.0, 10.0), {7: (-100.0, 50.0, -80.0, 60.0)})
    assert guides == {}


def test_measure_prefers_neighbor_and_falls_back_to_frame():
    bbox = (-60.0, -10.0, -20.0, 10.0)
    circle = (-10.0, -5.0, 20.0, 25.0)
    guides = {g.direction: g for g in measure_guides(bbox, [(3, circle)])}
    assert guides["right"].target_id == 3
    assert guides["right"].distance == pytest.approx(10.0)
    assert guides["left"].target_id is None
    assert guides["top"].target_id is None
    assert guides["bottom"].target_id is None
    assert len(guides) == 4


def test_measure_covers_four_directions_with_neighbors():
    bbox = (-60.0, -30.0, -20.0, -10.0)
    others = [
        (1, (-100.0, -25.0, -80.0, -15.0)),
        (2, (0.0, -25.0, 20.0, -15.0)),
        (3, (-70.0, 0.0, -10.0, 20.0)),
        (4, (-70.0, -60.0, -10.0, -40.0)),
    ]
    guides = {g.direction: g for g in measure_guides(bbox, others)}
    assert guides["left"].target_id == 1
    assert guides["right"].target_id == 2
    assert guides["top"].target_id == 3
    assert guides["bottom"].target_id == 4
    assert guides["left"].distance == pytest.approx(20.0)
    assert guides["right"].distance == pytest.approx(20.0)


def test_measure_respects_custom_limits():
    limits = SoftLimits(x_min=-50, x_max=50, y_min=-50, y_max=50, z_min=-10, z_max=0)
    guides = {g.direction: g for g in measure_guides((0.0, 0.0, 10.0, 10.0), [], limits)}
    assert guides["left"].distance == pytest.approx(50.0)
    assert guides["right"].distance == pytest.approx(40.0)
    assert guides["bottom"].distance == pytest.approx(50.0)
    assert guides["top"].distance == pytest.approx(40.0)
    assert WORK_LIMITS.x_min == -200.0


def test_gap_guides_measure_real_surface_of_neighbour():
    """Khoảng cách bám theo mặt thật, không dùng bbox."""
    import math

    from core.measure import entity_polygon, gap_guides
    from core.shapes import make_circle, make_rectangle

    hole = make_circle(10, (50.0, 30.0), 24.0)          # lỗ R12
    moving = make_rectangle(1, (46.0, 26.0), 8.0, 8.0, anchor_mode="corner")
    guides = gap_guides(
        [entity_polygon(moving)], [(10, entity_polygon(hole))]
    )
    # Nét lân cận bao quanh hình đang kéo => đo được cả 4 hướng.
    assert len(guides) == 4
    assert {g.direction for g in guides} == {"left", "right", "top", "bottom"}
    assert all(g.inside is True for g in guides)
    # Tia đo từ trung điểm cạnh hình vuông 8×8 ra biên lỗ R12.
    assert all(g.distance == pytest.approx(8.0, abs=0.05) for g in guides)
    # Hai điểm đo nằm trên mặt thật (biên lỗ).
    for guide in guides:
        assert math.dist(guide.start, guide.end) == pytest.approx(
            guide.distance, abs=1e-6
        )


def test_gap_guides_between_two_flat_shapes():
    from core.measure import entity_polygon, gap_guides
    from core.shapes import make_rectangle

    left = make_rectangle(1, (0.0, 0.0), 20.0, 20.0, anchor_mode="corner")
    right = make_rectangle(2, (30.0, 0.0), 20.0, 20.0, anchor_mode="corner")
    guides = gap_guides(
        [entity_polygon(left)], [(2, entity_polygon(right))]
    )
    assert len(guides) == 1
    assert guides[0].distance == pytest.approx(10.0)
    assert guides[0].direction == "right"
    assert guides[0].inside is False


def test_gap_guides_circle_neighbour_is_exact():
    """Cung tròn: bbox cho kết quả sai, mặt thật cho kết quả đúng."""
    from shapely.geometry import Polygon

    from core.measure import entity_polygon, gap_guides
    from core.shapes import make_circle, make_rectangle

    circle = make_circle(2, (60.0, 30.0), 20.0)      # R10
    moving = make_rectangle(1, (30.0, 20.0), 20.0, 20.0, anchor_mode="corner")
    guides = gap_guides(
        [entity_polygon(moving)], [(2, entity_polygon(circle))]
    )
    assert guides
    expected = Polygon(
        [(30.0, 20.0), (50.0, 20.0), (50.0, 40.0), (30.0, 40.0)]
    ).distance(entity_polygon(circle))
    assert min(g.distance for g in guides) == pytest.approx(expected, abs=1e-6)


def test_gap_guides_empty_without_neighbours():
    from core.measure import entity_polygon, gap_guides
    from core.shapes import make_rectangle

    moving = make_rectangle(1, (0.0, 0.0), 20.0, 20.0, anchor_mode="corner")
    assert gap_guides([entity_polygon(moving)], []) == []


def test_entity_polygon_only_for_closed_shapes():
    """Nét hở không được coi như vùng đặc."""
    from core.measure import entity_lines, entity_polygon
    from core.models import Entity
    from core.shapes import make_rectangle

    closed = make_rectangle(1, (0.0, 0.0), 20.0, 20.0, anchor_mode="corner")
    assert entity_polygon(closed) is not None

    opened = Entity(2, "0", [(0.0, 0.0), (10.0, 0.0), (20.0, 5.0)], False, "SPLIT")
    assert entity_polygon(opened) is None
    assert len(entity_lines(opened)) == 2


def test_gap_guides_reports_every_neighbour():
    """Mỗi nét lân cận cho 1 khe hở — không gộp theo hướng."""
    from core.measure import entity_polygon, gap_guides
    from core.shapes import make_rectangle

    moving = make_rectangle(1, (0.0, 0.0), 20.0, 20.0, anchor_mode="corner")
    left = make_rectangle(2, (-30.0, 0.0), 20.0, 20.0, anchor_mode="corner")
    right = make_rectangle(3, (30.0, 0.0), 20.0, 20.0, anchor_mode="corner")
    guides = gap_guides(
        [entity_polygon(moving)],
        [(2, entity_polygon(left)), (3, entity_polygon(right))],
    )
    assert len(guides) == 2
    assert sorted(g.distance for g in guides) == pytest.approx([10.0, 10.0])
    assert {g.direction for g in guides} == {"left", "right"}


def test_gap_guides_include_open_neighbours():
    from core.measure import entity_lines, entity_polygon, gap_guides
    from core.models import Entity
    from core.shapes import make_rectangle

    moving = make_rectangle(1, (0.0, 0.0), 20.0, 20.0, anchor_mode="corner")
    open_edge = Entity(2, "0", [(30.0, 0.0), (30.0, 20.0)], False, "SPLIT")
    guides = gap_guides(
        [entity_polygon(moving)],
        [],
        [(2, entity_lines(open_edge))],
    )
    assert len(guides) == 1
    assert guides[0].distance == pytest.approx(10.0)
    assert guides[0].inside is False


def test_frame_gaps_returns_four_directions():
    from core.measure import entity_polygon, frame_gaps
    from core.shapes import make_rectangle

    moving = make_rectangle(1, (-100.0, -100.0), 20.0, 20.0, anchor_mode="corner")
    gaps = frame_gaps([entity_polygon(moving)])
    assert len(gaps) == 4
    assert {g.direction for g in gaps} == {"left", "right", "top", "bottom"}
    by_direction = {g.direction: g for g in gaps}
    assert by_direction["left"].distance == pytest.approx(100.0)
    assert by_direction["right"].distance == pytest.approx(80.0)


def test_gap_guides_four_directions_when_neighbour_surrounds():
    """Hình vuông trong hình vuông: thấy khoảng cách tới cả 4 cạnh."""
    from core.measure import entity_polygon, gap_guides
    from core.shapes import make_rectangle

    outer = make_rectangle(2, (0.0, 0.0), 100.0, 100.0, anchor_mode="corner")
    inner = make_rectangle(1, (30.0, 30.0), 40.0, 40.0, anchor_mode="corner")
    guides = gap_guides(
        [entity_polygon(inner)], [(2, entity_polygon(outer))]
    )
    assert len(guides) == 4
    assert {g.direction for g in guides} == {"left", "right", "top", "bottom"}
    assert all(g.distance == pytest.approx(30.0) for g in guides)
    assert all(g.inside is True for g in guides)


def test_gap_guides_four_directions_follow_offset():
    """Hình vuông lệch tâm: mỗi hướng ra số mm đúng theo vị trí."""
    from core.measure import entity_polygon, gap_guides
    from core.shapes import make_rectangle

    outer = make_rectangle(2, (0.0, 0.0), 100.0, 100.0, anchor_mode="corner")
    inner = make_rectangle(1, (20.0, 20.0), 40.0, 40.0, anchor_mode="corner")
    guides = gap_guides(
        [entity_polygon(inner)], [(2, entity_polygon(outer))]
    )
    by_direction = {g.direction: g.distance for g in guides}
    assert by_direction["left"] == pytest.approx(20.0)
    assert by_direction["bottom"] == pytest.approx(20.0)
    assert by_direction["right"] == pytest.approx(40.0)
    assert by_direction["top"] == pytest.approx(40.0)


def test_gap_guides_four_directions_for_circle_inside_square():
    from core.measure import entity_polygon, gap_guides
    from core.shapes import make_circle, make_rectangle

    outer = make_rectangle(2, (0.0, 0.0), 100.0, 100.0, anchor_mode="corner")
    circle = make_circle(1, (50.0, 50.0), 40.0)
    guides = gap_guides(
        [entity_polygon(circle)], [(2, entity_polygon(outer))]
    )
    assert len(guides) == 4
    assert {g.direction for g in guides} == {"left", "right", "top", "bottom"}
    assert all(g.distance == pytest.approx(30.0, abs=1.0) for g in guides)


def test_directional_gaps_skips_directions_without_hit():
    """Nét lân cận nằm hẳn sang bên: hướng không giao thì bỏ."""
    from core.measure import directional_gaps, entity_polygon
    from core.shapes import make_rectangle

    moving = make_rectangle(1, (30.0, 30.0), 40.0, 40.0, anchor_mode="corner")
    side = make_rectangle(2, (70.0, 30.0), 20.0, 40.0, anchor_mode="corner")
    guides = directional_gaps(
        entity_polygon(moving), entity_polygon(side).boundary
    )
    # Nét lân cận nằm bên phải: chỉ hướng có tia giao mới được đo.
    assert {g.direction for g in guides} == {"right"}
    assert guides[0].distance == pytest.approx(0.0, abs=1e-6)


def test_gap_guides_outer_contains_inner_four_directions():
    """Kéo hình NGOÀI: vẫn thấy khoảng cách tới 4 cạnh nét bên trong."""
    from core.measure import entity_polygon, gap_guides
    from core.shapes import make_rectangle

    outer = make_rectangle(2, (0.0, 0.0), 100.0, 100.0, anchor_mode="corner")
    inner = make_rectangle(1, (30.0, 30.0), 40.0, 40.0, anchor_mode="corner")
    guides = gap_guides(
        [entity_polygon(outer)], [(1, entity_polygon(inner))]
    )
    assert len(guides) == 4
    assert {g.direction for g in guides} == {"left", "right", "top", "bottom"}
    assert all(g.distance == pytest.approx(30.0) for g in guides)
    assert all(g.inside is False for g in guides)


def test_gap_guides_outer_contains_inner_offset_follows_position():
    from core.measure import entity_polygon, gap_guides
    from core.shapes import make_rectangle

    outer = make_rectangle(2, (0.0, 0.0), 100.0, 100.0, anchor_mode="corner")
    inner = make_rectangle(1, (20.0, 20.0), 40.0, 40.0, anchor_mode="corner")
    guides = gap_guides(
        [entity_polygon(outer)], [(1, entity_polygon(inner))]
    )
    by_direction = {g.direction: g.distance for g in guides}
    assert by_direction["left"] == pytest.approx(20.0)
    assert by_direction["bottom"] == pytest.approx(20.0)
    assert by_direction["right"] == pytest.approx(40.0)
    assert by_direction["top"] == pytest.approx(40.0)


def test_gap_guides_outer_contains_circle_four_directions():
    from core.measure import entity_polygon, gap_guides
    from core.shapes import make_circle, make_rectangle

    outer = make_rectangle(2, (0.0, 0.0), 100.0, 100.0, anchor_mode="corner")
    circle = make_circle(1, (50.0, 50.0), 40.0)
    guides = gap_guides(
        [entity_polygon(outer)], [(1, entity_polygon(circle))]
    )
    assert len(guides) == 4
    assert all(g.distance == pytest.approx(30.0, abs=1.0) for g in guides)
