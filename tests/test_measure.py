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
