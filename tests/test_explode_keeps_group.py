"""Chọn cạnh (explode) hình đang trong nhóm: các cạnh mới giữ vị trí đã căn."""

from __future__ import annotations

import tkinter as tk

import pytest

from core.coordinates import get_anchor, reset_coordinates, set_anchor
from core.models import Group
from core.shapes import make_rectangle
from ui.icons import reset_icon_cache
from ui.main_window import MainWindow


def test_explode_grouped_shape_keeps_anchored_position():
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
        app.operations = {}
        app.created_ids = []
        app.current_kind = "ON"
        app.canvas.set_entities(app.entities)
        app.canvas.set_groups([Group(ids=[1], offset_x=-42.0, offset_y=8.0)], active=0)

        app._on_pick_segment(1, 0)
        group = app.canvas.groups[0]
        assert group.ids == [2, 3, 4, 5]
        new_entity = next(e for e in app.entities if e.id == 2)
        xs = [p[0] for p in app.canvas._display_points(new_entity)]
        ys = [p[1] for p in app.canvas._display_points(new_entity)]
        assert min(xs) >= -42.0 - 1e-6
        assert min(ys) >= 8.0 - 1e-6
    finally:
        set_anchor(original.x, original.y, original.corner,
                   original.visible, original.snap_tol, original.size_px)
        root.destroy()
