"""Kiểm tra nút Bỏ chọn nhóm trên thanh canvas."""

from __future__ import annotations

import tkinter as tk

import pytest

from core.coordinates import get_anchor, set_anchor
from core.models import Group
from core.shapes import make_rectangle
from ui.icons import reset_icon_cache
from ui.main_window import MainWindow


def test_clear_group_button_enabled_and_restores_position():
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
        set_anchor(-42.0, 8.0, "BL", visible=False)
        app._on_group_changed()
        assert str(app.clear_group_btn["state"]) == "disabled"

        app.entities = [
            make_rectangle(1, (0.0, 0.0), 20.0, 10.0, anchor_mode="corner"),
            make_rectangle(2, (50.0, 0.0), 20.0, 10.0, anchor_mode="corner"),
        ]
        app.canvas.set_entities(app.entities)
        app.canvas.set_groups([Group(ids=[1], offset_x=-42.0, offset_y=8.0)], active=0)
        assert str(app.clear_group_btn["state"]) == "normal"
        assert min(p[0] for p in app.canvas._display_points(app.entities[0])) == pytest.approx(-42.0)

        app.clear_active_group()
        assert app.canvas.groups == []
        assert str(app.clear_group_btn["state"]) == "disabled"
        assert min(p[0] for p in app.canvas._display_points(app.entities[0])) == pytest.approx(0.0)
        assert min(p[1] for p in app.canvas._display_points(app.entities[0])) == pytest.approx(0.0)
    finally:
        set_anchor(original.x, original.y, original.corner,
                   original.visible, original.snap_tol, original.size_px)
        root.destroy()
