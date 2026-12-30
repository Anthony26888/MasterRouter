"""Sau khi căn nhóm vào G, tự tắt chế độ Chọn nhóm và ẩn viền vàng."""

from __future__ import annotations

import tkinter as tk

import pytest

from core.coordinates import get_anchor, reset_coordinates, set_anchor
from core.models import Group, Operation
from core.shapes import make_rectangle
from ui.icons import reset_icon_cache
from ui.main_window import MainWindow


def test_snap_group_turns_off_group_mode_and_hides_overlay():
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Không có display/Tk.")
    root.withdraw()
    reset_icon_cache()
    original = get_anchor()
    app = MainWindow(root)
    root.update()
    try:
        reset_coordinates()
        set_anchor(-42.0, 8.0, "BL", visible=False)
        app.entities = [make_rectangle(1, (0.0, 0.0), 20.0, 10.0, anchor_mode="corner")]
        app.operations = {1: Operation(1, "ON")}
        app.canvas.set_entities(app.entities)
        app.canvas.set_groups([Group(ids=[1], offset_x=0.0, offset_y=0.0)], active=0)
        app.canvas.set_group_mode(True)
        assert app.canvas._group_artists

        app.snap_group_to_anchor()
        assert app.canvas.group_mode is False
        assert app.canvas._group_artists == []
        group = app.canvas.active_group_obj()
        assert group is not None
        assert group.offset_x == pytest.approx(-42.0)
        assert group.offset_y == pytest.approx(8.0)
    finally:
        set_anchor(original.x, original.y, original.corner,
                   original.visible, original.snap_tol, original.size_px)
        root.destroy()
