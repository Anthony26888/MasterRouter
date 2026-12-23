"""Kiểm tra chọn từng cạnh của hình vẽ tay trong tab Gia công."""

from __future__ import annotations

import tkinter as tk
from types import SimpleNamespace

import pytest

from core.shapes import make_square
from ui.icons import reset_icon_cache
from ui.main_window import MainWindow


def _square(center=(-100.0, -125.0), side=40.0):
    return make_square(1, center, side)


def test_gong_tab_click_selects_each_created_edge():
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Không có display/Tk.")
    root.withdraw()
    reset_icon_cache()
    app = MainWindow(root)
    root.update()
    try:
        app.canvas.draw_only = False
        app.entities = [_square()]
        app.operations = {}
        app.canvas.set_entities(app.entities)
        app.canvas.current_op = "ON"
        app.canvas.on_pick_segment = app._on_pick_segment

        segment = app.canvas.collection.get_segments()[0]
        press = SimpleNamespace(
            inaxes=app.canvas.ax, button=1,
            xdata=(segment[0][0] + segment[1][0]) / 2.0,
            ydata=(segment[0][1] + segment[1][1]) / 2.0,
            x=100, y=100, key="",
        )
        app.canvas._on_press(press)
        assert app.canvas._move_pending is None

        def pick(segment_index):
            seg = app.canvas.collection.get_segments()[segment_index]
            event = SimpleNamespace(
                artist=app.canvas.collection, ind=[segment_index],
                xdata=seg[0][0], ydata=seg[0][1],
            )
            app.canvas._on_pick(event)
            root.update()

        pick(0)
        first = set(app.canvas.selection_map())
        assert len(first) == 1
        pick(1)
        assert len(app.canvas.selection_map()) == 2
        assert first <= set(app.canvas.selection_map())
        green = (0.18431373, 0.61960784, 0.26666667)
        colors = app.canvas.collection.get_colors()
        selected_colors = [
            tuple(colors[i][:3])
            for i, eid in enumerate(app.canvas._segment_entity)
            if eid in app.canvas.selection_map()
        ]
        assert len(selected_colors) == 2
        assert all(c == pytest.approx(green) for c in selected_colors)
    finally:
        root.destroy()




