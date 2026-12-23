"""Tests for selection toggle helper (core/selection.py)."""

from __future__ import annotations

from core.selection import toggle_selected


def test_toggle_selects_then_deselects():
    selection: dict[int, str] = {}
    assert toggle_selected(selection, 5, "OUT") is True
    assert selection == {5: "OUT"}
    assert toggle_selected(selection, 5, "OUT") is False
    assert selection == {}


def test_toggle_deselects_even_when_kind_changed():
    selection = {5: "OUT"}
    assert toggle_selected(selection, 5, "IN") is False
    assert selection == {}


def test_toggle_accumulates_edges():
    selection: dict[int, str] = {}
    toggle_selected(selection, 1, "ON")
    toggle_selected(selection, 2, "OUT")
    assert selection == {1: "ON", 2: "OUT"}
    toggle_selected(selection, 1, "ON")
    assert selection == {2: "OUT"}
