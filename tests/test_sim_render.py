"""Smoke test renderer 3D: mặt phôi phẳng theo DXF, render incremental và camera."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import tkinter as tk

import pytest

from core.dxf_loader import load_drawing
from core.gcode_parser import parse_file
from core.models import Params

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_NC = ROOT / "samples" / "sample_outer_hole.nc"
SAMPLE_DXF = ROOT / "samples" / "sample_outer_hole.dxf"


@pytest.fixture()
def window():
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Không có display/Tk để test renderer.")
    root.withdraw()

    from ui.icons import reset_icon_cache
    from ui.sim3d_panel import Sim3DWindow

    reset_icon_cache()
    win = Sim3DWindow(
        root, parse_file(SAMPLE_NC), Params(), text="G0 X0",
        entities=load_drawing(SAMPLE_DXF).entities,
    )
    # Dựng kết quả đồng bộ, không phụ thuộc thread nền.
    import time

    for _ in range(300):
        if win.result is not None:
            break
        win._poll()
        time.sleep(0.01)
    win._stop()
    yield win
    win.destroy()
    root.destroy()


def test_board_is_flat_outline_from_dxf(window):
    assert window.result is not None
    assert window.result.board_outline
    parts = window._board_parts()
    assert parts
    exterior, holes = parts[0]
    assert len(exterior) >= 3
    assert isinstance(holes, list)


def test_scene_is_drawn_once_and_stays_flat(window):
    window._render()
    assert window._scene_ready is True
    polygons = window._board_polygons
    assert polygons
    # Mặt phôi phẳng: mọi đỉnh của biên đều có Z = 0 (không hốc).
    collection_count = len(window.ax.collections)
    for index in (1, 2, 5, 10, len(window.samples) - 1):
        window.index = index
        window._render()
    assert window._scene_ready is True
    assert window._board_polygons == polygons
    assert len(window.ax.collections) <= collection_count + 1


def test_board_fits_inside_grid_with_padding(window):
    window._render()
    x0, y0, x1, y1 = window._board_bounds()
    pad = window._frame_pad()
    xlim = window.ax.get_xlim3d()
    ylim = window.ax.get_ylim3d()
    assert xlim[0] <= x0 - pad + 1e-6
    assert xlim[1] >= x1 + pad - 1e-6
    assert ylim[0] <= y0 - pad + 1e-6
    assert ylim[1] >= y1 + pad - 1e-6
    assert pad >= 8.0


def test_backdrop_covers_entire_toolpath(window):
    window._render()
    x0, y0, x1, y1 = window._board_bounds()
    pad = window._frame_pad()
    tx0, ty0, tx1, ty1 = window._toolpath_bounds()
    assert x0 - pad <= tx0 and y0 - pad <= ty0
    assert x1 + pad >= tx1 and y1 + pad >= ty1
    assert all(s.x >= x0 - pad and s.x <= x1 + pad for s in window.samples)
    assert all(s.y >= y0 - pad and s.y <= y1 + pad for s in window.samples)


def test_scene_has_floor_and_axis_lines_without_grid(window):
    window._render()
    # Nền tối z=-2 vẫn tồn tại, mặt phôi phẳng hiện diện.
    assert window.ax.collections
    assert window._board_polygons
    assert window.ax.get_zlim3d()[0] <= -2.0 - 1e-6
    # Không còn số tick, lưới hay viền khung.
    assert len(window.ax.get_xticks()) == 0
    assert len(window.ax.get_yticks()) == 0
    assert len(window.ax.get_zticks()) == 0
    assert not any(line.get_visible() for line in window.ax.get_xgridlines())
    # Ba đường trục X/Y/Z + nhãn chữ được vẽ trong scene.
    labels = {text.get_text() for text in window.ax.texts}
    assert {"X", "Y", "Z"} <= labels


def test_paths_toggle_hides_toolpath_and_trace(window):
    assert window.show_paths.get() is True
    window.toggle_paths()
    assert window.show_paths.get() is False
    # Không còn vệt phay (Line3DCollection màu nâu) sau khi tắt.
    trace_colors = set()
    for collection in window.ax.collections:
        colors = getattr(collection, "get_colors", lambda: [])()
        for color in colors if colors is not None else []:
            trace_colors.add(tuple(color))
    assert (0.486, 0.247, 0.0, 1.0) not in trace_colors
    window.toggle_paths()
    assert window.show_paths.get() is True


def test_tool_is_simple_point_and_line(window):
    window.index = len(window.samples) // 2
    window._render()
    window._draw_tool(window.samples[window.index], 0.0)
    surfaces = [
        c for c in window._dynamic_artists
        if type(c).__name__ == "Poly3DCollection"
    ]
    assert not surfaces
    has_line = any(type(c).__name__ == "Line3D" for c in window._dynamic_artists)
    has_point = any(
        type(c).__name__ == "Path3DCollection" for c in window._dynamic_artists
    )
    assert has_line and has_point


def test_camera_views(window):
    window.top_view()
    assert window._camera_mode == "top"
    assert round(window.ax.elev) == 90
    window.standard_view()
    assert window._camera_mode == "standard"
    assert round(window.ax.elev) == 35


def test_follow_tool_toggles(window):
    assert not window._follow_tool.get()
    window.toggle_follow()
    assert window._follow_tool.get()
    window.toggle_follow()
    assert not window._follow_tool.get()


def test_speed_change_keeps_playing(window):
    window._stop()
    window.speed.set(20.0)
    window.toggle_play()
    assert window.playing is True
    for _ in range(3):
        window._advance()
    window.speed.set(1.0)
    window._speed_changed()
    assert window.playing is True
    assert window._job is not None
    window.speed.set(50.0)
    window._speed_changed()
    assert window.playing is True
    window._stop()


def test_low_speed_always_advances():
    from ui.sim3d_panel import advance_index

    times = [0.0, 0.0, 1.0, 1.0, 2.0, 2.5]
    index, accumulated = 0, 0.0
    for _ in range(8):
        index, accumulated = advance_index(times, index, accumulated, speed=1.0)
    assert index > 0
    assert accumulated > 0.0


def test_code_panel_full_height_and_readable_highlight(window):
    info = window.code.pack_info()
    assert "both" in info["fill"]
    tag = window.code.tag_configure("current")
    assert tag["background"] and "#ffe08a" not in str(tag["background"])


def test_no_white_cut_path_underlay(window):
    """Không còn lớp trắng cố định dưới đường cắt (tránh hiểu lầm cắt 2 lần)."""
    window._render()
    for line in window.ax.lines:
        rgb = tuple(round(c, 3) for c in line.get_color()[:3]) \
            if isinstance(line.get_color(), (list, tuple)) else line.get_color()
        if rgb == "#ffffff" or rgb == (1.0, 1.0, 1.0):
            raise AssertionError("Vẫn còn đường màu trắng trong scene")


def test_default_speed_and_no_autoplay(window):
    assert window.speed.get() == 1.0
    assert window.playing is False
    assert window._job is None


def test_mode_toggle_2d_3d(window):
    assert window.mode_2d.get() is False
    window._seek_index(50)
    window.set_mode(True)
    assert window.mode_2d.get() is True
    assert window.ax2.get_visible() is True
    assert window.ax.get_visible() is False
    assert len(window.ax2.patches) >= 1
    assert window.index == 50
    window.set_mode(False)
    assert window.mode_2d.get() is False
    assert window.ax.get_visible() is True
    assert window.ax2.get_visible() is False


def test_2d_background_covers_toolpath(window):
    window._seek_index(0)
    window.set_mode(True)
    from ui.theme import PALETTE

    patches = [p for p in window.ax2.patches if type(p).__name__ == "Polygon"]
    assert len(patches) == 2
    background = next(p for p in patches if p.get_facecolor()[3] > 0)
    frame = next(p for p in patches if p.get_facecolor()[3] == 0)
    verts = background.get_xy()
    expected = tuple(int(PALETTE["surface2"][i:i + 2], 16) / 255 for i in (1, 3, 5))
    assert tuple(background.get_facecolor()[:3]) == expected
    for sample in window.samples:
        assert verts[:, 0].min() <= sample.x <= verts[:, 0].max()
        assert verts[:, 1].min() <= sample.y <= verts[:, 1].max()
    assert frame.get_linestyle() == "--"
    x0, _, x1, _ = window._view_bounds()
    assert abs((window.ax2.get_xlim()[0] + window.ax2.get_xlim()[1]) / 2 -
               (x0 + x1) / 2) < 1e-6


def test_view_bounds_include_work_area(window):
    x0, y0, x1, y1 = window._view_bounds()
    assert x0 <= -200.0 and y0 <= -250.0
    assert x1 >= 0.0 and y1 >= 0.0
    window._render()
    assert window.ax.get_xlim3d()[0] <= -200.0
    assert window.ax.get_ylim3d()[0] <= -250.0


def test_work_area_toggle_2d(window):
    window.set_mode(True)
    window._render()
    assert any(type(p).__name__ == "Polygon" and p.get_facecolor()[3] == 0
               for p in window.ax2.patches)
    window.toggle_work_area()
    window._render()
    assert window.show_work_area.get() is False
    assert not any(type(p).__name__ == "Polygon" and p.get_facecolor()[3] == 0
                   for p in window.ax2.patches)
    window.toggle_work_area()
    window._render()
    assert any(type(p).__name__ == "Polygon" and p.get_facecolor()[3] == 0
               for p in window.ax2.patches)


def test_scroll_zooms_3d_and_2d(window):
    from types import SimpleNamespace

    window._render()
    before = window.ax.get_xlim()[1] - window.ax.get_xlim()[0]
    window._on_scroll(SimpleNamespace(step=1, button="up", xdata=None, ydata=None))
    after = window.ax.get_xlim()[1] - window.ax.get_xlim()[0]
    assert after < before
    assert window._user_zoomed is True

    window.set_mode(True)
    window._render()
    before2 = window.ax2.get_xlim()[1] - window.ax2.get_xlim()[0]
    window._on_scroll(SimpleNamespace(step=-1, button="down", xdata=-100.0, ydata=-100.0))
    after2 = window.ax2.get_xlim()[1] - window.ax2.get_xlim()[0]
    assert after2 > before2


def test_zoom_buttons_and_user_zoom_not_reset(window):
    window._render()
    window._user_zoomed = False
    before = window.ax.get_xlim()[1] - window.ax.get_xlim()[0]
    window.zoom_in()
    zoomed = window.ax.get_xlim()[1] - window.ax.get_xlim()[0]
    assert zoomed < before
    window._render()
    assert window.ax.get_xlim()[1] - window.ax.get_xlim()[0] == pytest.approx(zoomed)
    window.zoom_fit()
    assert window._user_zoomed is False
    assert window.ax.get_xlim()[1] - window.ax.get_xlim()[0] > zoomed


def test_2d_background_covers_work_area(window):
    window.set_mode(True)
    window._render()
    background = next(p for p in window.ax2.patches
                      if type(p).__name__ == "Polygon" and p.get_facecolor()[3] > 0)
    verts = background.get_xy()
    x0, y0, x1, y1 = window._view_bounds()
    assert verts[:, 0].min() <= x0 and verts[:, 0].max() >= x1
    assert verts[:, 1].min() <= y0 and verts[:, 1].max() >= y1
