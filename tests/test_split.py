"""Tests for exploding merged DXF polylines into individual cut edges."""

from __future__ import annotations

import pytest

from core.geometry import explode_entity, split_entity_at_segment
from core.shapes import make_circle, make_rectangle


def test_split_entity_at_segment():
    rect = make_rectangle(1, (-100.0, -100.0), 40.0, 20.0)
    segment = split_entity_at_segment(rect, 1)
    assert segment.id == rect.id
    assert segment.layer == rect.layer
    assert segment.closed is False
    assert segment.source_type == "SPLIT"
    assert len(segment.points) == 2
    assert segment.points == rect.points[1:3]
    with pytest.raises(IndexError):
        split_entity_at_segment(rect, 99)


def test_explode_rectangle_into_four_edges():
    rect = make_rectangle(1, (-100.0, -100.0), 40.0, 20.0)
    edges = explode_entity(rect, 10)
    assert [edge.id for edge in edges] == [10, 11, 12, 13]
    assert all(edge.source_type == "SPLIT" for edge in edges)
    assert all(edge.closed is False for edge in edges)
    assert all(edge.layer == rect.layer for edge in edges)
    assert sum(abs(e.points[1][0] - e.points[0][0])
               + abs(e.points[1][1] - e.points[0][1]) for e in edges) == pytest.approx(
        2 * (40.0 + 20.0)
    )


def test_explode_circle_keeps_all_segments():
    circle = make_circle(5, (0.0, 0.0), 10.0)
    edges = explode_entity(circle, 100)
    assert len(edges) == len(circle.points) - 1
    assert all(edge.source_type == "SPLIT" for edge in edges)
