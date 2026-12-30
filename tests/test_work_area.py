"""Khung làm việc nét đứt, tự căn tâm bản vẽ và tọa độ chuột Light."""

from __future__ import annotations

import tkinter as tk

import pytest

from core.coordinates import (
    WORK_LIMITS,
    center_entities_in_work_area,
    get_anchor,
    work_area_bounds,
)
from core.dxf_loader import load_drawing
from core.geometry import entities_bbox
from ui.canvas import DrawingCanvas
from ui.icons import reset_icon_cache
from ui.theme import PALETTE


def test_work_limits_values():
    assert work_area_bounds() == (-200.0, -250.0, 0.0, 0.0)
    assert WORK_LIMITS.z_min == -28.0
    assert WORK_LIMITS.z_max == 0.0


def test_auto_center_drawing_in_work_area():
    entities = load_drawing("samples/sample_outer_hole.dxf").entities
    moved = center_entities_in_work_area(entities)
    x0, y0, x1, y1 = entities_bbox(moved)
    assert abs((x0 + x1) / 2 - (-100.0)) < 1e-6
    assert abs((y0 + y1) / 2 - (-125.0)) < 1e-6
    assert x0 >= WORK_LIMITS.x_min and x1 <= WORK_LIMITS.x_max
    assert y0 >= WORK_LIMITS.y_min and y1 <= WORK_LIMITS.y_max


@pytest.fixture()
def canvas():
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Không có display/Tk.")
    root.withdraw()
    reset_icon_cache()
    c = DrawingCanvas(root)
    c.set_entities(center_entities_in_work_area(
        load_drawing("samples/sample_outer_hole.dxf").entities
    ))
    yield c, root
    root.destroy()


def test_dashed_limits_visible_and_toggle(canvas):
    c, _ = canvas
    assert c.show_limits is True
    assert c._limits_patch is not None
    assert c._limits_patch.get_linestyle() == "--"
    x0, y0, x1, y1 = work_area_bounds()
    assert c.ax.get_xlim()[0] <= x0 and c.ax.get_xlim()[1] >= x1
    assert c.ax.get_ylim()[0] <= y0 and c.ax.get_ylim()[1] >= y1
    c.set_limits_visible(False)
    assert c._limits_patch is None
    c.set_limits_visible(True)
    assert c._limits_patch is not None


def test_cursor_callback_emits_mm(canvas):
    c, _ = canvas
    seen = []
    c.on_cursor_move = lambda x, y: seen.append((x, y))

    class Event:
        inaxes = c.ax
        xdata = 12.5
        ydata = -30.0

    c._on_motion(Event())
    assert seen[-1] == (12.5, -30.0)


def test_cursor_labels_use_light_ink():
    assert PALETTE["ink"] == "#111827"
    assert PALETTE["panel"] == "#ffffff"


def test_sidebar_tabs_fit_and_no_bottom_cards():
    from ui.main_window import MainWindow

    root = tk.Tk()
    root.geometry("1440x880")
    reset_icon_cache()
    app = MainWindow(root)
    root.update()
    try:
        notebook = None

        def find_notebook(widget):
            nonlocal notebook
            for child in widget.winfo_children():
                if child.winfo_class() == "TNotebook":
                    notebook = child
                find_notebook(child)

        find_notebook(app.root)
        assert notebook is not None
        assert notebook.winfo_reqwidth() <= notebook.winfo_width() + 1
        for tab in notebook.winfo_children():
            assert tab.winfo_reqwidth() <= notebook.winfo_width() + 1
        card = app.canvas.widget.get_tk_widget().master
        assert [c.winfo_class() for c in card.winfo_children()] == ["Canvas"]
    finally:
        root.destroy()


def test_cursor_overlay_on_canvas(canvas):
    c, _ = canvas
    assert c._coord_text is not None
    assert c._coord_text.get_text() == "X: -- mm   Y: -- mm"

    class Event:
        inaxes = c.ax
        xdata = 12.5
        ydata = -3.0

    c._on_motion(Event())
    assert "12.50" in c._coord_text.get_text()
    assert "-3.00" in c._coord_text.get_text()


def test_about_dialog_shows_program_info():
    from ui.icons import icon, reset_icon_cache
    from ui.main_window import MainWindow

    root = tk.Tk()
    root.geometry("1440x880")
    reset_icon_cache()
    assert icon("info", 20, "accent") is not None
    app = MainWindow(root)
    root.update()
    try:
        app.show_about()
        root.update()
        about = next(
            w for w in root.winfo_children()
            if isinstance(w, tk.Toplevel) and w.title() == "Giới thiệu chương trình"
        )
        texts = []

        def collect(widget):
            for child in widget.winfo_children():
                try:
                    texts.append(str(child.cget("text")))
                except tk.TclError:
                    pass
                collect(child)

        collect(about)
        for expected in ("Master Router", "Nguyễn Hải Đăng",
                         "0908799042", "haidang34821@gmail.com"):
            assert expected in texts
    finally:
        root.destroy()


def test_all_ui_icons_exist_and_render():
    from ui.icons import _ICONS, icon, reset_icon_cache

    required = (
        "folder_open", "project", "save", "bolt", "toolpath",
        "view_in_ar", "view_2d", "view_3d", "top_view", "follow_tool",
        "paths", "code", "settings", "sliders", "cut",
        "op_out", "op_in", "op_on", "op_pocket", "op_drill",
        "layers", "check", "clear", "rotate", "reset", "save_preset",
        "target", "play", "pause", "prev_step", "next_step", "replay",
        "help", "info", "warning", "close",
        "zoom_in", "zoom_out", "zoom_fit", "pan", "draw",
        "shape_line", "shape_square", "shape_rect",
        "shape_circle", "shape_triangle", "shape_hexagon",
        "trash", "undo",
    )
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Không có display/Tk.")
    root.withdraw()
    reset_icon_cache()
    try:
        for name in required:
            assert name in _ICONS
            assert icon(name, 18, "accent") is not None
    finally:
        root.destroy()


def test_kind_buttons_update_active_style():
    from ui.main_window import MainWindow

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Không có display/Tk.")
    root.geometry("1440x880")
    reset_icon_cache()
    app = MainWindow(root)
    root.update()
    try:
        assert set(app.kind_buttons) == {"OUT", "IN", "ON", "POCKET", "DRILL", "CUT"}
        assert app.current_kind == "ON"
        assert app.kind_buttons["ON"].cget("style") == "OpActive.TButton"
        assert app.kind_buttons["OUT"].cget("style") == "Op.TButton"
        app._set_kind("POCKET")
        root.update()
        assert app.current_kind == "POCKET"
        assert app.kind_buttons["POCKET"].cget("style") == "OpActive.TButton"
        assert app.kind_buttons["ON"].cget("style") == "Op.TButton"
        assert app.kind_buttons["CUT"].cget("style") == "Op.TButton"
    finally:
        root.destroy()


def test_params_panel_advanced_fits_sidebar():
    from ui.main_window import MainWindow

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Không có display/Tk.")
    root.geometry("1440x880")
    reset_icon_cache()
    app = MainWindow(root)
    app.params_panel._toggle_advanced_click()
    root.update()
    try:
        assert app.params_panel.advanced_visible.get() is True
        notebook = app.params_panel.master.master
        assert notebook.winfo_reqwidth() <= notebook.winfo_width() + 1
        assert app.params_panel.winfo_reqwidth() <= notebook.winfo_width() + 1
    finally:
        root.destroy()


def test_canvas_zoom_in_out_and_fit(canvas):
    c, _ = canvas
    x0, x1 = c.ax.get_xlim()
    span0 = x1 - x0
    c.zoom_in()
    nx0, nx1 = c.ax.get_xlim()
    assert (nx1 - nx0) < span0
    c.zoom_out()
    c.zoom_out()
    ox0, ox1 = c.ax.get_xlim()
    assert (ox1 - ox0) > (nx1 - nx0)
    c.zoom_fit()
    fx0, fx1 = c.ax.get_xlim()
    assert abs((fx1 - fx0) - span0) < 1e-6


def test_shape_input_dialog_creates_all_shapes():
    from ui.shape_dialog import ShapeInputDialog

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Không có display/Tk.")
    root.withdraw()
    reset_icon_cache()
    try:
        for eid, kind in enumerate(
            ("LINE", "SQUARE", "RECT", "CIRCLE", "TRIANGLE", "HEXAGON"), start=1
        ):
            dlg = ShapeInputDialog(root, kind, (-100.0, -120.0), eid)
            dlg.update()
            dlg._confirm()
            assert dlg.result_entity is not None
            assert dlg.result_entity.id == eid
            assert dlg.result_entity.closed is (kind != "LINE")
    finally:
        root.destroy()


def test_main_window_place_and_delete_created_shapes(monkeypatch):
    from core.shapes import make_square
    from ui import main_window
    from ui.main_window import MainWindow

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Không có display/Tk.")
    root.geometry("1440x880")
    reset_icon_cache()
    app = MainWindow(root)
    root.update()
    try:
        app.toggle_shape_tool("SQUARE")
        assert app.active_shape_tool == "SQUARE"
        assert app.canvas.placement_mode == "SQUARE"

        monkeypatch.setattr(
            main_window,
            "ask_shape_entity",
            lambda _m, _k, pt, eid, initial=None: (
                make_square(eid, pt, 35.0),
                "Hình vuông 35×35 mm",
                {"side": "35"},
            ),
        )
        created = app.place_shape_at("SQUARE", (-100.0, -100.0))
        assert created is not None
        assert len(app.entities) == 1
        assert app.created_ids == [created.id]
        assert app.created_list.size() == 1

        # Chọn nét vừa tạo và xoá bằng delete_selected_entities
        app.canvas._selection[created.id] = "OUT"
        app.delete_selected_entities()
        assert app.entities == []
        assert app.created_ids == []
        assert app.created_list.size() == 0

        # Thêm lại 2 nét và kiểm tra undo_last_created
        e1 = app.place_shape_at("SQUARE", (-80.0, -80.0))
        e2 = app.place_shape_at("SQUARE", (-40.0, -40.0))
        assert len(app.entities) == 2
        app.undo_last_created()
        assert [e.id for e in app.entities] == [e1.id]
        assert e2 is not None
    finally:
        root.destroy()


def test_drag_created_shape_emits_move_and_guides():
    c, root = _canvas_with_created_shapes()
    try:
        c.current_op = "OUT"
        moved = []
        c.on_move_entities = lambda ids, dx, dy: moved.append((ids, dx, dy))
        c.movable_ids = {1}
        c.draw_only = True

        class Press:
            inaxes = c.ax
            button = 1
            xdata = -100.0
            ydata = -105.0
            x = 100
            y = 100
            key = ""

        c._on_press(Press())
        assert c._move_pending is not None

        class Motion:
            inaxes = c.ax
            button = 1
            xdata = -90.0
            ydata = -105.0
            x = 140
            y = 100
            key = ""

        c._on_motion(Motion())
        assert c._move_active is True
        assert c._guide_artists
        labels = [a.get_text() for a in c._guide_artists if hasattr(a, "get_text")]
        assert any("mm" in text for text in labels)
        assert "70.0 mm" in labels

        class Release:
            inaxes = c.ax
            button = 1
            xdata = -90.0
            ydata = -105.0
            x = 140
            y = 100
            key = ""

        c._on_release(Release())
        assert moved and moved[-1][0] == [1]
        assert moved[-1][1] == 10.0
        assert moved[-1][2] == 0.0
        assert c._guide_artists == []
    finally:
        root.destroy()


def _canvas_with_created_shapes():
    from core.shapes import make_square

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Không có display/Tk.")
    root.withdraw()
    reset_icon_cache()
    c = DrawingCanvas(root)
    c.set_entities([make_square(1, (-100.0, -125.0), 40.0)])
    return c, root


def test_work_limits_export_boundary():
    inside = (-200.0, -250.0, -28.0, 0.0, 0.0, 0.0)
    assert WORK_LIMITS.violations(inside) == []
    outside = (-210.0, -250.0, -28.0, 1.0, 0.0, 0.0)
    messages = WORK_LIMITS.violations(outside)
    assert len(messages) == 1 and "X" in messages[0]




def test_pick_reports_segment_index(canvas):
    c, _ = canvas
    seen = []
    c.on_pick_segment = lambda entity_id, index: seen.append((entity_id, index))
    c.current_op = "OUT"

    class Event:
        artist = c.collection
        ind = [0]

    c._on_pick(Event())
    assert len(seen) == 1
    assert seen[0][0] == c._segment_entity[0]
    assert seen[0][1] == c._segment_index[0]


def test_group_drag_moves_whole_shape_only(canvas):
    c, _ = canvas
    from core.geometry import explode_entity
    from core.shapes import make_circle, make_square

    square = make_square(1, (-100.0, -120.0), 40.0)
    circle = make_circle(2, (-160.0, -120.0), 30.0)
    edges = explode_entity(square, 3)
    c.set_entities(edges + [circle])
    edge_ids = {e.id for e in edges}
    c.movable_ids = edge_ids | {2}
    c._selection = {eid: "ON" for eid in (edge_ids | {2})}
    moved = []
    c.on_move_entities = lambda ids, dx, dy: moved.append((ids, dx, dy))
    c.draw_only = True

    target = edges[1]
    mx, my = (target.points[0][0] + target.points[1][0]) / 2.0, (
        target.points[0][1] + target.points[1][1]) / 2.0

    class Press:
        inaxes = c.ax
        xdata = mx
        ydata = my
        x = 100
        y = 100
        button = 1
        key = ""

    class Motion:
        inaxes = c.ax
        xdata = mx + 10
        ydata = my
        x = 140
        y = 100
        button = 1
        key = ""

    class Release(Motion):
        pass

    c._on_press(Press())
    assert set(c._move_origin) == edge_ids
    c._on_motion(Motion())
    c._on_release(Release())
    assert moved[-1][0] == sorted(edge_ids)
    assert 2 not in moved[-1][0]


def test_draw_only_click_does_not_change_toolpath_selection(canvas):
    c, _ = canvas
    c.movable_ids = {1}
    c.draw_only = True
    c.current_op = "OUT"
    c._selection = {}
    c.set_entities([make_square_for_test()])

    class Event:
        inaxes = c.ax
        xdata = -100.0
        ydata = -105.0
        x = 100
        y = 100
        button = 1
        key = ""

    c._on_press(Event())
    c._on_release(Event())
    assert c.selection_map() == {}


def make_square_for_test():
    from core.shapes import make_square
    return make_square(1, (-100.0, -125.0), 40.0)




def test_pick_nearest_segment_when_multiple_indices(canvas):
    c, _ = canvas
    seen = []
    c.on_pick_segment = lambda entity_id, index: seen.append(index)
    c.current_op = "OUT"
    segments = c.collection.get_segments()
    target = 2
    mx = (segments[target][0][0] + segments[target][1][0]) / 2.0
    my = (segments[target][0][1] + segments[target][1][1]) / 2.0

    class Event:
        artist = c.collection
        ind = list(range(len(segments)))
        xdata = mx
        ydata = my

    c._on_pick(Event())
    assert seen[-1] == c._segment_index[target]


def test_selected_edges_are_visible_over_preview(canvas):
    c, _ = canvas
    c.current_op = "ON"
    c._selection = {}
    c.set_entities([make_square_for_test(), make_circle_for_test(2, (-150.0, -125.0))])
    c.movable_ids = set()
    c.current_op = "ON"

    class Event:
        artist = c.collection
        ind = [0]
        xdata = -120.0
        ydata = -145.0

    c._on_pick(Event())
    c.preview_toolpath([[(-200, -250), (0, 0)]], color="#111111")
    colors = c.collection.get_colors()
    selected = [tuple(colors[i][:3]) for i, eid in enumerate(c._segment_entity)
                if eid in c._selection]
    assert selected and all(all(abs(a - b) < 1e-6 for a, b in zip(color, (0.18431373, 0.61960784, 0.26666667)))
                            for color in selected)
    assert c.collection.get_zorder() > max(p.get_zorder() for p in c._preview)
    assert max(c.collection.get_linewidths()) >= 3.0


def make_circle_for_test(entity_id, center):
    from core.shapes import make_circle
    return make_circle(entity_id, center, 30.0)






def test_canvas_home_marker_follows_settings(canvas):
    c, _ = canvas
    from core.machine_state import get_home, set_home

    original = get_home()
    try:
        assert c._home_marker is not None
        assert tuple(c._home_marker.get_data()) == ([-200.0], [0.0])
        from matplotlib.path import Path
        assert isinstance(c._home_marker.get_marker(), Path)
        assert tuple(c._home_label.xyann) == (10, 10)
        assert c._limits_label.get_position() == (c.work_limits.x_max, c.work_limits.y_max)
        assert any("HOME X-200 Y0 Z28" in text.get_text()
                   for text in c.ax.texts if text is c._home_label)

        set_home(-100.0, 50.0, 28.0)
        c.apply_work_limits()
        assert tuple(c._home_marker.get_data()) == ([-100.0], [50.0])
        assert "HOME X-100 Y50 Z28" in c._home_label.get_text()
    finally:
        set_home(*original)
        c.apply_work_limits()


def test_start_point_marker_drag_is_realtime(canvas):
    c, _ = canvas
    c.draw_only = False
    c.set_start_point(-100.0, -125.0)
    moved = []
    c.on_start_point_moved = lambda x, y: moved.append((x, y))

    from types import SimpleNamespace

    press = SimpleNamespace(inaxes=c.ax, button=1, xdata=-100.0, ydata=-125.0, x=100, y=100)
    c._on_press(press)
    assert c._start_drag is True

    motion = SimpleNamespace(inaxes=c.ax, xdata=-90.0, ydata=-115.0, x=120, y=110)
    c._on_motion(motion)
    assert moved[-1] == (-90.0, -115.0)
    assert c.start_point == (-90.0, -115.0)

    c._on_release(SimpleNamespace(button=1))
    assert c._start_drag is False


def test_canvas_anchor_marker_stays_small_on_zoom(canvas):
    c, _ = canvas
    from core.coordinates import set_anchor

    original = get_anchor()
    try:
        set_anchor(-42.0, 8.0, "BL", visible=True, size_px=10.0)
        c.figure.canvas.draw()
        c.set_anchor()
        assert len(c._anchor_lines) == 2
        assert "G X-42 Y8" in c._anchor_label.get_text()
        assert c._anchor_label.get_fontsize() <= 8

        def leg_pixels():
            h, v = c._anchor_lines
            span_x = c.ax.get_xlim()[1] - c.ax.get_xlim()[0]
            span_y = c.ax.get_ylim()[1] - c.ax.get_ylim()[0]
            hx = abs(h.get_xdata()[1] - h.get_xdata()[0]) * c.ax.bbox.width / span_x
            vy = abs(v.get_ydata()[1] - v.get_ydata()[0]) * c.ax.bbox.height / span_y
            return hx, vy

        hx, vy = leg_pixels()
        assert hx == pytest.approx(10.0, rel=0.15)
        assert vy == pytest.approx(10.0, rel=0.15)
        c.zoom_out()
        c.zoom_out()
        hx2, vy2 = leg_pixels()
        assert hx2 == pytest.approx(10.0, rel=0.15)
        assert vy2 == pytest.approx(10.0, rel=0.15)
    finally:
        set_anchor(original.x, original.y, original.corner,
                   original.visible, original.snap_tol, original.size_px)


def test_canvas_drag_drawing_snap_emits_anchor_offset(canvas):
    c, _ = canvas
    from types import SimpleNamespace

    from core.coordinates import set_anchor
    from core.shapes import make_rectangle

    original = get_anchor()
    emitted = []
    try:
        set_anchor(-42.0, 8.0, "BL", visible=True, snap_tol=1.5)
        c.set_entities([make_rectangle(1, (0.0, 0.0), 20.0, 10.0, anchor_mode="corner")])
        c.on_drag_drawing = lambda dx, dy: emitted.append((dx, dy))
        c.set_drag_drawing_mode(True)
        assert c.drag_drawing_mode is True

        press = SimpleNamespace(inaxes=c.ax, button=1, xdata=0.0, ydata=0.0, x=100, y=100)
        c._on_press(press)
        motion = SimpleNamespace(inaxes=c.ax, xdata=-41.0, ydata=7.0, x=120, y=110)
        c._on_motion(motion)
        c._on_release(SimpleNamespace(button=1))
        assert emitted and emitted[0] == pytest.approx((-42.0, 8.0))
        assert c.display_offset == pytest.approx((-42.0, 8.0))
    finally:
        c.set_drag_drawing_mode(False)
        set_anchor(original.x, original.y, original.corner,
                   original.visible, original.snap_tol, original.size_px)


def test_canvas_box_select_creates_group(canvas):
    c, _ = canvas
    from types import SimpleNamespace

    from core.shapes import make_rectangle

    c.set_entities([
        make_rectangle(1, (0.0, 0.0), 20.0, 10.0, anchor_mode="corner"),
        make_rectangle(2, (50.0, 0.0), 20.0, 10.0, anchor_mode="corner"),
    ])
    c.set_group_mode(True)
    assert c.group_mode is True

    press = SimpleNamespace(inaxes=c.ax, button=1, xdata=-5.0, ydata=-5.0,
                            x=100, y=100, key="")
    c._on_press(press)
    motion = SimpleNamespace(inaxes=c.ax, xdata=30.0, ydata=20.0, x=200, y=200)
    c._on_motion(motion)
    release = SimpleNamespace(inaxes=c.ax, button=1, xdata=30.0, ydata=20.0,
                               x=200, y=200, key="")
    c._on_release(release)
    assert len(c.groups) == 1
    assert c.groups[0].ids == [1]
    assert c.active_group == 0

    # Shift + kéo thêm hình thứ hai vào cùng nhóm.
    press2 = SimpleNamespace(inaxes=c.ax, button=1, xdata=45.0, ydata=-5.0,
                             x=100, y=100, key="shift")
    c._on_press(press2)
    motion2 = SimpleNamespace(inaxes=c.ax, xdata=80.0, ydata=20.0, x=200, y=200)
    c._on_motion(motion2)
    release2 = SimpleNamespace(inaxes=c.ax, button=1, xdata=80.0, ydata=20.0,
                               x=200, y=200, key="shift")
    c._on_release(release2)
    assert len(c.groups) == 1
    assert sorted(c.groups[0].ids) == [1, 2]
    c.set_group_mode(False)


def test_canvas_group_offset_moves_only_group_entities(canvas):
    c, _ = canvas
    from core.models import Group
    from core.shapes import make_rectangle

    c.set_entities([
        make_rectangle(1, (0.0, 0.0), 20.0, 10.0, anchor_mode="corner"),
        make_rectangle(2, (50.0, 0.0), 20.0, 10.0, anchor_mode="corner"),
    ])
    c.set_groups([Group(ids=[1], offset_x=7.0, offset_y=-3.0)], active=0)
    points1 = c._display_points(c.entities[0])
    points2 = c._display_points(c.entities[1])
    assert min(p[0] for p in points1) == pytest.approx(7.0)
    assert min(p[1] for p in points1) == pytest.approx(-3.0)
    assert min(p[0] for p in points2) == pytest.approx(50.0)
    assert min(p[1] for p in points2) == pytest.approx(0.0)
    assert c.group_offsets() == {1: (7.0, -3.0)}


def test_canvas_clear_active_group_restores_positions(canvas):
    c, _ = canvas
    from core.models import Group
    from core.shapes import make_rectangle

    c.set_entities([
        make_rectangle(1, (0.0, 0.0), 20.0, 10.0, anchor_mode="corner"),
        make_rectangle(2, (50.0, 0.0), 20.0, 10.0, anchor_mode="corner"),
    ])
    c.set_groups([
        Group(ids=[1], offset_x=0.0, offset_y=0.0),
        Group(ids=[2], offset_x=7.0, offset_y=-3.0),
    ], active=1)
    assert c.active_group_obj() is not None
    assert min(p[0] for p in c._display_points(c.entities[1])) == pytest.approx(57.0)

    assert c.clear_active_group() is True
    assert len(c.groups) == 1
    assert c.groups[0].ids == [1]
    # Nhóm bị xoá ⇒ hình về đúng vị trí gốc.
    assert min(p[0] for p in c._display_points(c.entities[1])) == pytest.approx(50.0)
    assert min(p[1] for p in c._display_points(c.entities[1])) == pytest.approx(0.0)

    # Xoá nốt nhóm cuối ⇒ không còn nhóm nào.
    assert c.clear_active_group() is True
    assert c.groups == []
    assert c.active_group == -1
    assert c.clear_active_group() is False


def _drag_shape(c, press, motion):
    """Mô phỏng kéo 1 hình vẽ tay và trả về các nhãn mm đang hiển thị."""

    class Press:
        inaxes = c.ax
        button = 1
        xdata = press[0]
        ydata = press[1]
        x = 100
        y = 100
        key = ""

    class Motion:
        inaxes = c.ax
        button = 1
        xdata = motion[0]
        ydata = motion[1]
        x = 140
        y = 100
        key = ""

    c._on_press(Press())
    c._on_motion(Motion())
    labels = [a.get_text() for a in c._guide_artists if hasattr(a, "get_text")]
    c._restore_preview()
    return labels


def test_drag_shape_shows_gap_and_frame_together(canvas):
    """Có nét lân cận: vẫn phải thấy khoảng cách tới cả 4 cạnh khung làm việc."""
    c, _ = canvas
    from core.shapes import make_rectangle

    c.set_entities([
        make_rectangle(1, (0.0, 0.0), 20.0, 20.0, anchor_mode="corner"),
        make_rectangle(2, (30.0, 0.0), 20.0, 20.0, anchor_mode="corner"),
    ])
    c.movable_ids = {1}
    c.draw_only = True

    labels = _drag_shape(c, (10.0, 0.0), (12.0, 0.0))
    assert "8.0 mm" in labels          # khe hở tới nét lân cận
    assert "202.0 mm" in labels        # tới cạnh khung bên trái
    assert "22.0 mm" in labels         # tới cạnh khung dưới
    assert "250.0 mm" in labels        # tới cạnh khung trên
    assert "20.0 mm" in labels         # tới cạnh khung phải


def test_drag_shape_shows_gap_to_every_neighbour(canvas):
    """Nhiều nét liền kề: thấy khoảng cách tới tất cả, không bị gộp."""
    c, _ = canvas
    from core.shapes import make_rectangle

    c.set_entities([
        make_rectangle(1, (0.0, 0.0), 20.0, 20.0, anchor_mode="corner"),
        make_rectangle(2, (30.0, 0.0), 20.0, 20.0, anchor_mode="corner"),
        make_rectangle(3, (60.0, 0.0), 20.0, 20.0, anchor_mode="corner"),
    ])
    c.movable_ids = {1}
    c.draw_only = True

    labels = _drag_shape(c, (10.0, 0.0), (12.0, 0.0))
    # Nét gần nhất bên phải: mép phải ở x=22, mép trái nét kia ở x=30.
    assert "8.0 mm" in labels
    # Nét xa hơn nữa (mép trái ở x=60 ⇒ 38 mm) vẫn có **đường đứt**,
    # chỉ không vẽ nhãn để tránh chồng chữ với nét gần hơn cùng hướng.
    gaps = c._gap_guides(c._moving_polygons({1}, 2.0, 0.0))
    assert len(gaps) >= 2
    assert any(
        abs(gap.distance - 38.0) < 0.05 and gap.direction == "right"
        for gap in gaps
    )


def test_drag_shape_inside_hole_measures_wall(canvas):
    """Hình nhỏ nằm trong lỗ: khoảng cách = bề dày tường thực."""
    c, _ = canvas
    from core.shapes import make_circle, make_rectangle

    c.set_entities([
        make_rectangle(1, (47.0, 27.0), 6.0, 6.0, anchor_mode="corner"),
        make_circle(2, (50.0, 30.0), 24.0),
    ])
    c.movable_ids = {1}
    c.draw_only = True

    labels = _drag_shape(c, (47.0, 27.0), (49.0, 27.0))
    # Lỗ R12, hình 6x6 đã kéo 2mm sang phải: tia đo từ trung điểm cạnh cho
    # khe hở ~7mm (trái) và ~11mm (phải).
    assert "7.0 mm" in labels
    assert "11.0 mm" in labels
    assert any(text.endswith("mm") for text in labels)


def test_drag_shape_inside_shape_shows_four_sides(canvas):
    """Hình vuông trong hình vuông: thấy khoảng cách tới cả 4 cạnh nét ngoài."""
    c, _ = canvas
    from core.shapes import make_rectangle

    c.set_entities([
        make_rectangle(2, (0.0, 0.0), 100.0, 100.0, anchor_mode="corner"),
        make_rectangle(1, (30.0, 30.0), 40.0, 40.0, anchor_mode="corner"),
    ])
    c.movable_ids = {1}
    c.draw_only = True

    labels = _drag_shape(c, (50.0, 30.0), (50.0, 30.0))
    # 4 khe hở tới nét ngoài + 4 khoảng cách tới khung làm việc.
    assert labels.count("30.0 mm") >= 4
    assert any(text.endswith("mm") for text in labels)


def test_drag_outer_shape_shows_inner_and_outer_labels(canvas):
    """Kéo hình ngoài: có nhãn tới nét bên trong và tới nét bao ngoài."""
    c, _ = canvas
    from core.shapes import make_rectangle

    c.set_entities([
        make_rectangle(3, (-40.0, -40.0), 180.0, 180.0, anchor_mode="corner"),
        make_rectangle(2, (0.0, 0.0), 100.0, 100.0, anchor_mode="corner"),
        make_rectangle(1, (30.0, 30.0), 40.0, 40.0, anchor_mode="corner"),
    ])
    c.movable_ids = {2}
    c.draw_only = True
    labels = _drag_shape(c, (0.0, 50.0), (0.0, 50.0))
    # 30 mm: từ hình đang kéo tới nét trong (4 hướng).
    assert labels.count("30.0 mm") >= 4
    # 40 mm: từ hình đang kéo tới nét bao ngoài (4 hướng).
    assert labels.count("40.0 mm") >= 4


def test_group_overlay_only_in_group_mode(canvas):
    """Viền vàng + tô cam chỉ hiện khi bật chế độ Chọn nhóm."""
    c, _ = canvas
    from core.models import Group
    from core.shapes import make_rectangle

    c.set_entities([
        make_rectangle(1, (0.0, 0.0), 20.0, 10.0, anchor_mode="corner"),
        make_rectangle(2, (50.0, 0.0), 20.0, 10.0, anchor_mode="corner"),
    ])
    c.set_groups([Group(ids=[1], offset_x=7.0, offset_y=-3.0)], active=0)
    # Chế độ Chọn nhóm đang TẮT (mặc định) => không vẽ viền, không tô cam.
    assert c._group_artists == []
    colors = [tuple(round(v, 3) for v in color[:3])
              for color in c.collection.get_colors()]
    assert all(color != (0.961, 0.620, 0.043) for color in colors)

    c.set_group_mode(True)
    assert c._group_artists
    colors = [tuple(round(v, 3) for v in color[:3])
              for color in c.collection.get_colors()]
    assert any(color == (0.961, 0.620, 0.043) for color in colors)

    c.set_group_mode(False)
    assert c._group_artists == []
    # Offset nhóm vẫn giữ nguyên dù đã ẩn viền.
    assert min(p[0] for p in c._display_points(c.entities[0])) == pytest.approx(7.0)


def test_replace_group_entity_keeps_offset(canvas):
    """Explode hình trong nhóm: cạnh mới thừa hưởng vị trí đã căn."""
    c, _ = canvas
    from core.geometry import explode_entity
    from core.models import Group
    from core.shapes import make_rectangle

    rect = make_rectangle(1, (0.0, 0.0), 20.0, 10.0, anchor_mode="corner")
    c.set_entities([rect])
    c.set_groups([Group(ids=[1], offset_x=-42.0, offset_y=8.0)], active=0)
    segments = explode_entity(rect, 2)
    c.replace_group_entity(1, [s.id for s in segments])
    assert c.groups[0].ids == [2, 3, 4, 5]
    for segment in segments:
        points = c._display_points(segment)
        assert min(p[0] for p in points) >= -42.0 - 1e-6
        assert min(p[1] for p in points) >= 8.0 - 1e-6


def test_remove_group_entities_drops_empty_group(canvas):
    c, _ = canvas
    from core.models import Group
    from core.shapes import make_rectangle

    c.set_entities([
        make_rectangle(1, (0.0, 0.0), 20.0, 10.0, anchor_mode="corner"),
    ])
    c.set_groups([Group(ids=[1], offset_x=5.0, offset_y=0.0)], active=0)
    c.remove_group_entities([1])
    assert c.groups == []
    assert c.active_group == -1
