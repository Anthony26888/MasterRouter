"""Khung làm việc nét đứt, tự căn tâm bản vẽ và tọa độ chuột Light."""

from __future__ import annotations

import tkinter as tk

import pytest

from core.coordinates import WORK_LIMITS, center_entities_in_work_area, work_area_bounds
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
