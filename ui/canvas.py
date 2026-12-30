"""2D DXF canvas: hiển thị bản vẽ, chọn nét, zoom/pan, preview toolpath."""

from __future__ import annotations

import math
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import matplotlib
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from matplotlib.path import Path
from shapely.geometry import LineString, Polygon

from core.coordinates import (
    SoftLimits,
    anchor_legs,
    anchor_snap,
    bbox_corner,
    get_anchor,
    get_work_limits,
    work_area_bounds,
)
from core.geometry import bounding_box
from core.machine_state import get_home
from core.measure import (
    GapGuide,
    closed_polygon_of_points,
    entity_lines,
    frame_gaps,
    gap_guides,
    measure_guides,
)
from core.models import Entity, Group
from core.selection import toggle_selected
from ui.theme import PALETTE

matplotlib.use("TkAgg")

COLORS = {
    None: "#888888",
    "OUT": "#e03131",
    "IN": "#1971c2",
    "ON": "#2f9e44",
    "CUT": "#0f766e",
    "POCKET": "#f08c00",
    "DRILL": "#9c36b5",
}
GROUP_COLOR = "#f59e0b"
FRAME_GUIDE_COLOR = "#7c3aed"
Point = Tuple[float, float]


class DrawingCanvas:
    """Wraps a TkAgg figure with pick/box-selection behavior.

    All entities share one ``LineCollection`` so drawings with 10.000+
    entities still pan/zoom and repaint quickly.
    """

    def __init__(self, master):
        self.figure = Figure(figsize=(7, 6), dpi=100, facecolor=PALETTE["panel"])
        self.figure.subplots_adjust(left=0.06, right=0.98, top=0.97, bottom=0.06)
        self.ax = self.figure.add_subplot(111)
        self._style_axes()

        widget = FigureCanvasTkAgg(self.figure, master=master)
        widget.draw()
        widget.get_tk_widget().pack(side="top", fill="both", expand=True)
        self.widget = widget

        self.entities: List[Entity] = []
        self.collection: Optional[LineCollection] = None
        self._segment_entity: List[int] = []
        self._segment_index: List[int] = []
        self.current_op: Optional[str] = None
        self._selection: Dict[int, str] = {}
        self._drag_start: Optional[Point] = None
        self._drag_rect = None
        self._pan_start: Optional[Tuple[float, float, Tuple[float, float], Tuple[float, float]]] = None
        self._preview: List = []
        self.interaction_guard: Optional[Callable[[], bool]] = None
        self.on_selection_change: Optional[Callable[[], None]] = None
        self.on_toolpath_change: Optional[Callable[[], None]] = None
        self.on_cursor_move: Optional[Callable[[float, float], None]] = None
        self.on_place_click: Optional[Callable[[float, float], None]] = None
        self.on_pick_segment: Optional[Callable[[int, int], None]] = None
        self.on_move_entities: Optional[Callable[[List[int], float, float], None]] = None
        self.on_start_point_moved: Optional[Callable[[float, float], None]] = None
        self.on_drag_drawing: Optional[Callable[[float, float], None]] = None
        self.on_group_changed: Optional[Callable[[], None]] = None
        self.movable_ids: set[int] = set()
        self.groups: List[Group] = []
        self.active_group: int = -1
        self.group_mode: bool = False
        self._group_artists: List = []
        self.draw_only = False
        self._start_drag = False
        self._drag_pending: Optional[Point] = None
        self._drag_active = False
        self._drag_press_px: Optional[Tuple[float, float]] = None
        self._drag_snap: Optional[Tuple[Tuple[float, float], bool, float]] = None
        self._move_pending: Optional[Point] = None
        self._move_active = False
        self._move_origin: Dict[int, Entity] = {}
        self._move_dx = 0.0
        self._move_dy = 0.0
        self._move_press_px: Optional[Tuple[float, float]] = None
        self._guide_artists: List = []
        self._hover_movable = False
        self.placement_mode: Optional[str] = None
        self.pan_mode: bool = False
        self.drag_drawing_mode: bool = False
        self.show_toolpath = False
        self.show_limits = True
        self.work_limits: SoftLimits = get_work_limits()
        self.display_offset: Tuple[float, float] = (0.0, 0.0)
        self._limits_patch = None
        self._limits_label = None
        self._home_marker = None
        self._home_label = None
        self._anchor_lines: List = []
        self._anchor_label = None
        self._start_marker = None
        self._start_label = None
        self.start_point: Optional[Point] = None
        self._coord_text = None
        self._empty_text = None
        self._draw_coord_overlay()
        self._draw_empty_state()
        self._draw_anchor()
        self._auto_scale()

        widget.mpl_connect("pick_event", self._on_pick)
        widget.mpl_connect("button_press_event", self._on_press)
        widget.mpl_connect("motion_notify_event", self._on_motion)
        widget.mpl_connect("button_release_event", self._on_release)
        widget.mpl_connect("scroll_event", self._on_scroll)

    # ----------------------------------------------------------------- coord overlay

    def _style_axes(self) -> None:
        self.ax.set_facecolor("#ffffff")
        self.ax.set_aspect("equal")
        self.ax.grid(True, color="#e2e8f0", linestyle="-", linewidth=0.7, alpha=0.9)
        self.ax.tick_params(colors=PALETTE["muted"], labelsize=8)
        for spine in self.ax.spines.values():
            spine.set_edgecolor(PALETTE["border"])
            spine.set_linewidth(0.8)

    def _draw_empty_state(self) -> None:
        if not self.entities:
            self._empty_text = self.ax.text(
                0.5, 0.5,
                "Chưa có bản vẽ DXF/DWG\nChọn 'Mở DXF' hoặc 'Dự án' trên thanh công cụ để bắt đầu",
                transform=self.ax.transAxes,
                ha="center", va="center",
                color=PALETTE["muted"], fontsize=10, zorder=15,
                bbox={
                    "facecolor": PALETTE["surface"],
                    "edgecolor": PALETTE["border"],
                    "boxstyle": "round,pad=0.6",
                },
            )

    def _draw_coord_overlay(self) -> None:
        """Hiện toạ độ chuột góc dưới-trái của canvas."""
        self._coord_text = self.ax.text(
            0.02, 0.02, "X: -- mm   Y: -- mm",
            transform=self.ax.transAxes,
            color=PALETTE["ink"], fontsize=9, zorder=20,
            bbox={
                "facecolor": PALETTE["surface"], "edgecolor": PALETTE["border"],
                "alpha": 0.94, "boxstyle": "round,pad=0.4",
            },
        )

    # ----------------------------------------------------------------- work limits

    def _draw_work_limits(self) -> None:
        """Vẽ khung làm việc dạng nét đứt trên bản vẽ."""
        x0, y0, x1, y1 = work_area_bounds(self.work_limits)
        self._limits_patch = Rectangle(
            (x0, y0), x1 - x0, y1 - y0,
            fill=False, edgecolor="#2563eb", linestyle="--",
            linewidth=1.2, zorder=6,
        )
        self.ax.add_patch(self._limits_patch)
        self._limits_label = self.ax.text(
            x1, y1, f"Khung làm việc X[{x0:g},{x1:g}] Y[{y0:g},{y1:g}]",
            color="#2563eb", fontsize=8, ha="right", va="bottom", zorder=7,
        )

    def _draw_home_marker(self) -> None:
        """Vẽ HOME máy bằng icon ngôi nhà theo cài đặt."""
        hx, hy, hz = get_home()
        house = Path(
            [
                (-0.5, 0.0), (0.0, 0.55), (0.5, 0.0),
                (0.35, 0.0), (0.35, -0.5), (-0.35, -0.5),
                (-0.35, 0.0), (-0.5, 0.0),
            ],
            [Path.MOVETO, Path.LINETO, Path.LINETO, Path.LINETO,
             Path.LINETO, Path.LINETO, Path.LINETO, Path.CLOSEPOLY],
        )
        self._home_marker, = self.ax.plot(
            [hx], [hy], marker=house, markersize=12,
            markerfacecolor="#dc2626", markeredgecolor="#7f1d1d",
            markeredgewidth=1.0, linestyle="none", zorder=9,
        )
        self._home_label = self.ax.annotate(
            f"HOME X{hx:g} Y{hy:g} Z{hz:g}",
            xy=(hx, hy), xytext=(10, 10), textcoords="offset points",
            color="#dc2626", fontsize=8, ha="left", va="bottom", zorder=9,
        )

    def _pixels_to_mm(self, pixels: float) -> float:
        """Quy đổi pixel màn hình sang mm theo tỉ lệ khung nhìn hiện tại."""
        span_x = max(1e-9, self.ax.get_xlim()[1] - self.ax.get_xlim()[0])
        span_y = max(1e-9, self.ax.get_ylim()[1] - self.ax.get_ylim()[0])
        return max(
            pixels * span_x / max(1.0, self.ax.bbox.width),
            pixels * span_y / max(1.0, self.ax.bbox.height),
        )

    def _draw_anchor(self) -> None:
        """Vẽ dấu góc vuông nhỏ tại điểm cố định (ốc eto)."""
        for artist in list(self._anchor_lines):
            try:
                artist.remove()
            except (ValueError, AttributeError):
                pass
        if self._anchor_label is not None:
            try:
                self._anchor_label.remove()
            except (ValueError, AttributeError):
                pass
        self._anchor_lines = []
        self._anchor_label = None
        anchor = get_anchor()
        if not anchor.visible:
            self.widget.draw_idle()
            return
        leg = self._pixels_to_mm(anchor.size_px)
        horizontal, vertical = anchor_legs(
            (anchor.x, anchor.y), anchor.corner, leg
        )
        for start, end in (horizontal, vertical):
            line, = self.ax.plot(
                [start[0], end[0]], [start[1], end[1]],
                color="#f59e0b", linewidth=1.2, zorder=9, picker=False,
            )
            self._anchor_lines.append(line)
        self._anchor_label = self.ax.annotate(
            f"G X{anchor.x:g} Y{anchor.y:g}",
            xy=(anchor.x, anchor.y), xytext=(6, 6),
            textcoords="offset points",
            color="#b45309", fontsize=7, ha="left", va="bottom", zorder=9,
        )
        self.widget.draw_idle()

    def set_anchor(self) -> None:
        """Vẽ lại dấu điểm cố định theo cài đặt hiện tại."""
        self._draw_anchor()

    def set_start_point(self, x: Optional[float], y: Optional[float]) -> None:
        """Vẽ/kéo điểm đầu toolpath (toạ độ máy thực tế)."""
        if self._start_marker is not None:
            self._start_marker.remove()
            self._start_marker = None
        if self._start_label is not None:
            self._start_label.remove()
            self._start_label = None
        if x is None or y is None:
            self.start_point = None
            self.widget.draw_idle()
            return
        self.start_point = (float(x), float(y))
        self._start_marker, = self.ax.plot(
            [x], [y], marker="o", markersize=10,
            markerfacecolor="#f59e0b", markeredgecolor="#7c2d12",
            markeredgewidth=1.2, linestyle="none", zorder=10,
        )
        self._start_label = self.ax.annotate(
            f"START X{x:g} Y{y:g}",
            xy=(x, y), xytext=(10, -16), textcoords="offset points",
            color="#b45309", fontsize=8, ha="left", va="top", zorder=10,
        )
        self.widget.draw_idle()

    def set_limits_visible(self, visible: bool) -> None:
        self.show_limits = visible
        self.update_entities(self.entities, preserve_view=False)

    def set_display_offset(self, dx: float, dy: float) -> None:
        """Dịch toàn bộ nét hiển thị theo offset mà không sửa entity gốc."""
        self.display_offset = (float(dx), float(dy))
        self.update_entities(self.entities, preserve_view=False)

    # ----------------------------------------------------------------- groups

    def group_offsets(self) -> Dict[int, Tuple[float, float]]:
        """Offset riêng của từng entity theo nhóm chứa nó."""
        result: Dict[int, Tuple[float, float]] = {}
        for group in self.groups:
            for entity_id in group.ids:
                result[entity_id] = (group.offset_x, group.offset_y)
        return result

    def group_offset_of(self, entity_id: int) -> Tuple[float, float]:
        """Offset của entity trong nhóm (0,0 nếu không thuộc nhóm nào)."""
        for group in self.groups:
            if entity_id in group.ids:
                return (group.offset_x, group.offset_y)
        return (0.0, 0.0)

    def active_group_obj(self) -> Optional[Group]:
        """Nhóm đang được chỉnh (None nếu chưa có nhóm nào)."""
        if 0 <= self.active_group < len(self.groups):
            return self.groups[self.active_group]
        return None

    def set_group_mode(self, enabled: bool) -> None:
        """Bật/tắt chế độ kéo khung chọn nhóm hình."""
        self.cancel_move()
        self.group_mode = bool(enabled)
        if enabled:
            self.pan_mode = False
            self.drag_drawing_mode = False
            self.placement_mode = None
            self._drag_start = None
        self._update_cursor()
        self.refresh_colors()
        self.widget.draw_idle()

    def set_groups(self, groups: Sequence[Group], active: int = -1) -> None:
        """Nạp danh sách nhóm (mở dự án) và vẽ lại."""
        self.groups = list(groups)
        self.active_group = active if 0 <= active < len(self.groups) else -1
        self.update_entities(self.entities, preserve_view=True)
        if self.on_group_changed is not None:
            self.on_group_changed()

    def set_active_group(self, index: int) -> None:
        """Chọn nhóm đang làm việc."""
        self.active_group = int(index)
        self.update_entities(self.entities, preserve_view=True)
        if self.on_group_changed is not None:
            self.on_group_changed()

    def add_entities_to_group(
        self, ids: Sequence[int], additive: bool = False,
    ) -> Group:
        """Đưa entity vào nhóm đang chọn (tạo nhóm mới nếu chưa có)."""
        unique = [int(i) for i in ids]
        group = self.active_group_obj()
        if group is None or not additive:
            group = Group(ids=list(unique))
            self.groups.append(group)
            self.active_group = len(self.groups) - 1
        else:
            for entity_id in unique:
                if entity_id not in group.ids:
                    group.ids.append(entity_id)
        self.update_entities(self.entities, preserve_view=True)
        if self.on_group_changed is not None:
            self.on_group_changed()
        return group

    def toggle_entity_in_group(self, entity_id: int) -> None:
        """Bật/tắt một entity trong nhóm đang chọn."""
        group = self.active_group_obj()
        if group is None:
            self.add_entities_to_group([entity_id])
            return
        if entity_id in group.ids:
            group.ids.remove(entity_id)
        else:
            group.ids.append(int(entity_id))
        self.update_entities(self.entities, preserve_view=True)
        if self.on_group_changed is not None:
            self.on_group_changed()

    def clear_groups(self) -> None:
        """Xoá mọi nhóm (các hình tự về vị trí trước khi căn)."""
        self.groups = []
        self.active_group = -1
        self.update_entities(self.entities, preserve_view=True)
        if self.on_group_changed is not None:
            self.on_group_changed()

    def clear_active_group(self) -> bool:
        """Xoá nhóm đang chọn, hoàn vị trí các hình trong nhóm đó."""
        if self.active_group_obj() is None:
            return False
        self.groups.pop(self.active_group)
        self.active_group = (
            min(self.active_group, len(self.groups) - 1) if self.groups else -1
        )
        self.update_entities(self.entities, preserve_view=True)
        if self.on_group_changed is not None:
            self.on_group_changed()
        return True

    def replace_group_entity(
        self, old_id: int, new_ids: Sequence[int],
    ) -> None:
        """Thay entity ``old_id`` bằng các id mới (khi tách hình thành cạnh).

        Các cạnh mới thừa hưởng offset của nhóm nên giữ đúng vị trí đã căn.
        """
        replacements = [int(i) for i in new_ids]
        changed = False
        for group in self.groups:
            if old_id not in group.ids:
                continue
            changed = True
            index = group.ids.index(old_id)
            group.ids = (
                group.ids[:index] + replacements + group.ids[index + 1:]
            )
            seen: List[int] = []
            for entity_id in group.ids:
                if entity_id not in seen:
                    seen.append(entity_id)
            group.ids = seen
        if changed:
            self._drop_empty_groups()

    def remove_group_entities(self, ids: Sequence[int]) -> None:
        """Bỏ các entity đã xoá khỏi mọi nhóm (nhóm rỗng bị xoá)."""
        removed = {int(i) for i in ids}
        changed = False
        for group in self.groups:
            before = len(group.ids)
            group.ids = [i for i in group.ids if i not in removed]
            if len(group.ids) != before:
                changed = True
        if changed:
            self._drop_empty_groups()

    def _drop_empty_groups(self) -> None:
        """Xoá nhóm không còn hình nào và chỉnh ``active_group`` cho hợp lệ."""
        if not any(not group.ids for group in self.groups):
            return
        before = self.active_group
        self.groups = [group for group in self.groups if group.ids]
        if not self.groups:
            self.active_group = -1
        else:
            self.active_group = max(0, min(before, len(self.groups) - 1))

    def group_bbox(self, group: Optional[Group] = None) -> Tuple[float, float, float, float]:
        """Bbox hiển thị (đã gồm offset toàn cục và offset nhóm) của nhóm."""
        target = group or self.active_group_obj()
        if target is None:
            return (0.0, 0.0, 0.0, 0.0)
        wanted = set(target.ids)
        points = [
            (p[0] + self.display_offset[0] + target.offset_x,
             p[1] + self.display_offset[1] + target.offset_y)
            for e in self.entities if e.id in wanted for p in e.points
        ]
        if not points:
            return (0.0, 0.0, 0.0, 0.0)
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        return (min(xs), min(ys), max(xs), max(ys))

    def _display_points(self, entity: Entity) -> List[Point]:
        dx, dy = self.display_offset
        gx, gy = self.group_offset_of(entity.id)
        return [(p[0] + dx + gx, p[1] + dy + gy) for p in entity.points]

    def apply_work_limits(self, limits: SoftLimits | None = None) -> None:
        """Cập nhật khung làm việc đang vẽ."""
        self.work_limits = limits or get_work_limits()
        self.update_entities(self.entities, preserve_view=False)

    # ----------------------------------------------------------------- zoom & modes

    def _update_cursor(self) -> None:
        tk_w = self.widget.get_tk_widget()
        if self.placement_mode is not None:
            cursor = "crosshair"
        elif self.pan_mode or self._hover_movable or self._move_pending is not None or self.drag_drawing_mode:
            cursor = "fleur"
        else:
            cursor = ""
        try:
            tk_w.configure(cursor=cursor)
        except Exception:
            pass

    def set_placement_mode(self, kind: Optional[str]) -> None:
        """Enable/disable interactive shape placement mode on left click."""
        self.cancel_move()
        self.placement_mode = kind
        if kind is not None:
            self.pan_mode = False
            self.drag_drawing_mode = False
            self.group_mode = False
            self._drag_start = None
        self._update_cursor()

    def set_drag_drawing_mode(self, enabled: bool) -> None:
        """Bật/tắt chế độ kéo toàn bộ bản vẽ vào điểm cố định."""
        self.cancel_move()
        self.drag_drawing_mode = bool(enabled)
        if enabled:
            self.pan_mode = False
            self.placement_mode = None
            self.group_mode = False
            self._drag_start = None
        self._update_cursor()

    def set_pan_mode(self, enabled: bool) -> None:
        """Enable/disable left-drag pan mode."""
        self.cancel_move()
        self.pan_mode = bool(enabled)
        if enabled:
            self.placement_mode = None
            self.drag_drawing_mode = False
            self.group_mode = False
            self._drag_start = None
        self._update_cursor()

    def zoom_by(self, factor: float, anchor: Optional[Point] = None) -> None:
        """Zoom current viewport by ``factor`` (<1 zooms in, >1 zooms out)."""
        x0, x1 = self.ax.get_xlim()
        y0, y1 = self.ax.get_ylim()
        span_x = x1 - x0
        span_y = y1 - y0
        new_x = span_x * factor
        new_y = span_y * factor
        if min(new_x, new_y) < 0.5 or max(new_x, new_y) > 100_000.0:
            return
        if anchor is None:
            cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        else:
            cx, cy = anchor
        rx = (cx - x0) / span_x if span_x else 0.5
        ry = (cy - y0) / span_y if span_y else 0.5
        nx0 = cx - rx * new_x
        ny0 = cy - ry * new_y
        self.ax.set_xlim(nx0, nx0 + new_x)
        self.ax.set_ylim(ny0, ny0 + new_y)
        self._draw_anchor()
        self.widget.draw_idle()

    def zoom_in(self) -> None:
        """Zoom in centered on the current canvas view."""
        self.zoom_by(0.8)

    def zoom_out(self) -> None:
        """Zoom out centered on the current canvas view."""
        self.zoom_by(1.25)

    def zoom_fit(self) -> None:
        """Fit drawing entities and work limits into the viewport."""
        self._auto_scale()
        self._draw_anchor()
        self.widget.draw_idle()

    # ----------------------------------------------------------------- data

    def _rebuild_scene(self, entities: Sequence[Entity], preserve_view: bool = False) -> None:
        saved_limits = (self.ax.get_xlim(), self.ax.get_ylim()) if preserve_view else None
        self.entities = list(entities)
        self._drag_rect = None
        self._segment_entity = []
        self._segment_index = []
        self._preview = []
        self._clear_guides()
        for artist in self._group_artists:
            try:
                artist.remove()
            except (ValueError, AttributeError):
                pass
        self._group_artists = []
        self.ax.clear()
        self._style_axes()
        self._coord_text = None
        self._empty_text = None
        self._draw_coord_overlay()
        self._limits_patch = None
        self._limits_label = None
        self._home_marker = None
        self._home_label = None
        self._anchor_lines = []
        self._anchor_label = None
        self._start_marker = None
        self._start_label = None
        if self.show_limits:
            self._draw_work_limits()
        self._draw_home_marker()
        self._draw_anchor()
        if self.start_point is not None:
            self.set_start_point(*self.start_point)
        self._draw_empty_state()

        segments: List[List[Point]] = []
        for entity in self.entities:
            for index, (start, end) in enumerate(
                    zip(self._display_points(entity), self._display_points(entity)[1:])):
                segments.append([start, end])
                self._segment_entity.append(entity.id)
                self._segment_index.append(index)
        if segments:
            self.collection = LineCollection(
                segments,
                colors=[COLORS[None]],
                linewidths=0.9,
                picker=5,
                pickradius=5,
                zorder=8,
            )
            self.ax.add_collection(self.collection)
        else:
            self.collection = None

        if saved_limits is not None:
            self.ax.set_xlim(saved_limits[0])
            self.ax.set_ylim(saved_limits[1])
        else:
            self._auto_scale()

    def set_entities(self, entities: Sequence[Entity]) -> None:
        """Replace the drawing content and reset selection."""
        self._selection = {}
        self._rebuild_scene(entities, preserve_view=False)
        self.widget.draw_idle()
        self._notify()

    def update_entities(
        self,
        entities: Sequence[Entity],
        preserve_view: bool = True,
    ) -> None:
        """Update entities while keeping valid selections and optionally the viewport."""
        valid_ids = {e.id for e in entities}
        self._selection = {k: v for k, v in self._selection.items() if k in valid_ids}
        self._rebuild_scene(entities, preserve_view=preserve_view)
        self.refresh_colors()
        self.widget.draw_idle()

    def set_operations(self, operations) -> None:
        """Refresh entity colors from current operations."""
        self._selection = {
            entity.id: operation.kind
            for entity in self.entities
            if (operation := operations.get(entity.id)) is not None
        }
        self.refresh_colors()

    def _draw_groups(self) -> None:
        """Vẽ bbox nhóm đang làm việc và đường dẫn góc bbox → điểm G."""
        for artist in self._group_artists:
            try:
                artist.remove()
            except (ValueError, AttributeError):
                pass
        self._group_artists = []
        group = self.active_group_obj()
        if not self.group_mode or group is None or not group.ids:
            self.widget.draw_idle()
            return
        bbox = self.group_bbox(group)
        x0, y0, x1, y1 = bbox
        rect = Rectangle(
            (x0, y0), x1 - x0, y1 - y0,
            fill=False, edgecolor=GROUP_COLOR, linestyle="--",
            linewidth=1.2, zorder=29, picker=False,
        )
        self.ax.add_patch(rect)
        self._group_artists.append(rect)
        tag = self.ax.text(
            x0, y1, f"NHÓM {self.active_group + 1} ({len(group.ids)} hình)",
            color="#b45309", fontsize=7, ha="left", va="bottom", zorder=30,
            bbox={"facecolor": "#ffffff", "edgecolor": GROUP_COLOR,
                  "alpha": 0.9, "boxstyle": "round,pad=0.2"},
        )
        self._group_artists.append(tag)
        cfg = get_anchor()
        corner = bbox_corner(bbox, cfg.corner)
        target = (cfg.x, cfg.y)
        dist = math.hypot(corner[0] - target[0], corner[1] - target[1])
        snapped = dist <= cfg.snap_tol
        color = "#2f9e44" if snapped else GROUP_COLOR
        line, = self.ax.plot(
            [corner[0], target[0]], [corner[1], target[1]],
            linestyle="--", linewidth=1.2, color=color,
            zorder=30, picker=False,
        )
        self._group_artists.append(line)
        label = self.ax.text(
            (corner[0] + target[0]) / 2.0, (corner[1] + target[1]) / 2.0,
            "KHỚP G" if snapped else f"{dist:.1f} mm",
            ha="center", va="center", color=color, fontsize=8, zorder=31,
            bbox={"facecolor": "#ffffff", "edgecolor": PALETTE["border"],
                  "alpha": 0.94, "boxstyle": "round,pad=0.25"},
        )
        self._group_artists.append(label)
        self.widget.draw_idle()

    def refresh_colors(self) -> None:
        """Repaint entity colors according to the selected operation."""
        self._draw_groups()
        if self.collection is None:
            self._notify(0)
            return
        colors = []
        widths = []
        count = 0
        selected = set(self._selection)
        group_ids = set(self.group_offsets()) if self.group_mode else set()
        for entity_id in self._segment_entity:
            kind = self._selection.get(entity_id)
            in_group = entity_id in group_ids
            if kind:
                colors.append(COLORS.get(kind, COLORS[None]))
                widths.append(3.0)
            elif in_group:
                colors.append(GROUP_COLOR)
                widths.append(2.5)
            else:
                colors.append(COLORS[None])
                widths.append(0.9)
        count = sum(1 for entity in self.entities if entity.id in selected)
        self.collection.set_color(colors)
        self.collection.set_linewidths(widths)
        self._notify(count)

    # ----------------------------------------------------------------- interaction

    def _on_pick(self, event) -> None:
        if self.draw_only:
            return
        if (self.placement_mode is not None or self.pan_mode
                or self._move_pending is not None or self._move_active):
            return
        if self.collection is None or event.artist is not self.collection:
            return
        if not self.current_op and not self.group_mode:
            return
        indices = getattr(event, "ind", None)
        if indices is None or len(indices) == 0:
            return
        index = self._nearest_pick_index(
            indices, getattr(event, "xdata", None), getattr(event, "ydata", None)
        )
        entity_id = self._segment_entity[index]
        if self.group_mode:
            self.toggle_entity_in_group(entity_id)
            return
        if self.on_pick_segment is not None:
            self.on_pick_segment(entity_id, self._segment_index[index])
            return
        toggle_selected(self._selection, entity_id, self.current_op)
        self.refresh_colors()

    def _nearest_pick_index(self, indices, xdata, ydata) -> int:
        """Chọn segment gần vị trí click nhất trong các segment được pick."""
        indices = [int(i) for i in indices
                   if 0 <= int(i) < len(self._segment_entity)]
        if not indices:
            return 0
        if xdata is None or ydata is None:
            return indices[0]
        x, y = float(xdata), float(ydata)
        best = indices[0]
        best_distance = float("inf")
        for index in indices:
            start, end = self.collection.get_segments()[index]
            distance = self._distance_to_segment((x, y), start, end)
            if distance < best_distance:
                best, best_distance = index, distance
        return best

    def apply_op_to_selected(self, kind: str) -> List[int]:
        """Assign ``kind`` to every selected entity."""
        changed = list(self._selection)
        for entity_id in changed:
            self._selection[entity_id] = kind
        self.refresh_colors()
        return changed

    def select_layer(self, layer: str, kind: str) -> List[int]:
        """Apply ``kind`` to all entities on ``layer``."""
        changed = []
        for entity in self.entities:
            if entity.layer == layer:
                self._selection[entity.id] = kind
                changed.append(entity.id)
        self.refresh_colors()
        return changed

    def clear_selection(self) -> None:
        """Deselect everything."""
        self._selection = {}
        self.refresh_colors()

    def selected_ids(self) -> List[int]:
        return [entity.id for entity in self.entities if self._selection.get(entity.id)]

    def selection_map(self) -> Dict[int, str]:
        """Return {entity_id: kind} for currently selected entities."""
        return dict(self._selection)

    def selected_count(self) -> int:
        return len(self._selection)

    # ----------------------------------------------------------------- move shapes

    @staticmethod
    def _distance_to_segment(p: Point, a: Point, b: Point) -> float:
        ax, ay = a
        bx, by = b
        px, py = p
        dx, dy = bx - ax, by - ay
        length2 = dx * dx + dy * dy
        if length2 <= 1e-12:
            return ((px - ax) ** 2 + (py - ay) ** 2) ** 0.5
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length2))
        return ((px - (ax + t * dx)) ** 2 + (py - (ay + t * dy)) ** 2) ** 0.5

    def _hit_movable(self, x: float, y: float) -> Optional[int]:
        """Trả id nét vẽ tay gần điểm nhất trong ngưỡng 6 pixel."""
        bbox = self.ax.bbox
        span_x = max(1e-9, self.ax.get_xlim()[1] - self.ax.get_xlim()[0])
        span_y = max(1e-9, self.ax.get_ylim()[1] - self.ax.get_ylim()[0])
        tol = max(6.0 * span_x / max(1.0, bbox.width),
                  6.0 * span_y / max(1.0, bbox.height))
        best_id: Optional[int] = None
        best_dist = tol
        for entity in self.entities:
            if entity.id not in self.movable_ids:
                continue
            for a, b in zip(self._display_points(entity), self._display_points(entity)[1:]):
                dist = self._distance_to_segment((x, y), a, b)
                if dist <= best_dist:
                    best_id, best_dist = entity.id, dist
        return best_id

    def _hit_start(self, x: float, y: float) -> bool:
        """Kiểm tra click có trúng marker START trong ngưỡng 10px."""
        if self.start_point is None or self.draw_only:
            return False
        span_x = max(1e-9, self.ax.get_xlim()[1] - self.ax.get_xlim()[0])
        span_y = max(1e-9, self.ax.get_ylim()[1] - self.ax.get_ylim()[0])
        tol = max(10.0 * span_x / max(1.0, self.ax.bbox.width),
                  10.0 * span_y / max(1.0, self.ax.bbox.height))
        return math.dist((x, y), self.start_point) <= tol

    def _group_ids(self, entity_id: int) -> set[int]:
        """Các nét vẽ tay cùng hình gốc (group_id) với ``entity_id``."""
        anchor = next((e for e in self.entities if e.id == entity_id), None)
        if anchor is None:
            return {entity_id}
        group = anchor.group_id if anchor.group_id is not None else anchor.id
        return {
            e.id for e in self.entities
            if e.id in self.movable_ids
            and (e.group_id if e.group_id is not None else e.id) == group
        }

    def _clear_guides(self) -> None:
        for artist in self._guide_artists:
            try:
                artist.remove()
            except (ValueError, AttributeError):
                pass
        self._guide_artists = []

    def _draw_anchor_guide(
        self, offset: Tuple[float, float], snapped: bool, distance: float
    ) -> None:
        """Đường nối góc bbox đang kéo tới điểm neo kèm khoảng cách mm."""
        self._clear_guides()
        if not self.entities:
            return
        bbox = bounding_box(p for e in self.entities for p in e.points)
        cfg = get_anchor()
        corner = bbox_corner(bbox, cfg.corner)
        cur = (corner[0] + offset[0], corner[1] + offset[1])
        target = (cfg.x, cfg.y)
        color = "#2f9e44" if snapped else "#f59e0b"
        line, = self.ax.plot(
            [cur[0], target[0]], [cur[1], target[1]],
            linestyle="--", linewidth=1.3, color=color,
            zorder=30, picker=False,
        )
        self._guide_artists.append(line)
        text = "KHỚP G" if snapped else f"{distance:.1f} mm"
        label = self.ax.text(
            (cur[0] + target[0]) / 2.0, (cur[1] + target[1]) / 2.0,
            text, ha="center", va="center", color=color, fontsize=8, zorder=31,
            bbox={
                "facecolor": "#ffffff", "edgecolor": PALETTE["border"],
                "alpha": 0.94, "boxstyle": "round,pad=0.25",
            },
        )
        self._guide_artists.append(label)
        self.widget.draw_idle()

    def _draw_guides(self, moving_ids: set[int], dx: float = 0.0, dy: float = 0.0) -> None:
        self._clear_guides()
        moved = [e for e in self.entities if e.id in moving_ids]
        if not moved:
            return
        moving_polys = self._moving_polygons(moving_ids, dx, dy)
        if moving_polys:
            guides = self._gap_guides(moving_polys)
            labelled = self._pick_labels_per_direction(guides)
            for guide in guides:
                self._draw_gap_guide(guide, with_label=guide in labelled)
            for guide in frame_gaps(moving_polys, self.work_limits):
                self._draw_frame_guide(guide)
        else:
            self._draw_frame_guides(moving_ids, dx, dy)
        self.widget.draw_idle()

    @staticmethod
    def _pick_labels_per_direction(guides: List[GapGuide]) -> List[GapGuide]:
        """Mỗi (hướng, loại trong/ngoài) giữ 1 nhãn gần nhất — đủ 2 nhãn/hướng."""
        best: Dict[tuple[str, bool], GapGuide] = {}
        for guide in guides:
            key = (guide.direction, guide.inside)
            current = best.get(key)
            if current is None or guide.distance < current.distance:
                best[key] = guide
        return list(best.values())

    def _moving_polygons(
        self, moving_ids: set[int], dx: float, dy: float,
    ) -> List[Polygon]:
        """Vùng của các hình đang kéo (đã cộng offset hiển thị và kéo).

        Hình kín ⇒ dùng chính polygon (bám mặt thật); hình hở ⇒ dùng bbox
        của nó để vẫn đo được khoảng cách.
        """
        result: List[Polygon] = []
        for entity in self.entities:
            if entity.id not in moving_ids:
                continue
            base = self._move_origin.get(entity.id, entity)
            points = [
                (p[0] + dx, p[1] + dy) for p in self._display_points(base)
            ]
            polygon = None
            if entity.closed:
                polygon = closed_polygon_of_points(points)
            else:
                x0, y0, x1, y1 = bounding_box(points)
                polygon = Polygon([
                    (x0, y0), (x1, y0), (x1, y1), (x0, y1),
                ])
            if polygon is not None:
                result.append(polygon)
        return result

    def _gap_guides(self, moving_polys: List[Polygon]) -> List[GapGuide]:
        """Khe hở tới từng nét lân cận (nét kín và nét hở)."""
        moving_ids = set(self._move_origin)
        closed_others: List[Tuple[int, Polygon]] = []
        open_others: List[Tuple[int, List[LineString]]] = []
        for entity in self.entities:
            if entity.id in moving_ids:
                continue
            if entity.closed:
                polygon = closed_polygon_of_points(self._display_points(entity))
                if polygon is not None:
                    closed_others.append((entity.id, polygon))
                continue
            lines = entity_lines(entity)
            if lines:
                gx, gy = self.group_offset_of(entity.id)
                shifted = [
                    LineString([
                        (p[0] + self.display_offset[0] + gx,
                         p[1] + self.display_offset[1] + gy)
                        for p in line.coords
                    ])
                    for line in lines
                ]
                open_others.append((entity.id, shifted))
        return gap_guides(moving_polys, closed_others, open_others)

    def _draw_gap_guide(self, guide: GapGuide, with_label: bool = True) -> None:
        """Vẽ đường đứt nối 2 mép kèm vạch chỉ báo mép và số mm."""
        color = PALETTE["danger"] if guide.outside else PALETTE["accent"]
        (gx0, gy0), (gx1, gy1) = guide.start, guide.end
        line, = self.ax.plot(
            [gx0, gx1], [gy0, gy1],
            linestyle="--", linewidth=1.2, color=color,
            zorder=30, picker=False,
        )
        self._guide_artists.append(line)
        self._guide_artists.extend(
            self._draw_edge_marks(gx0, gy0, gx1, gy1, color)
        )
        if not with_label:
            return
        mx, my = (gx0 + gx1) / 2.0, (gy0 + gy1) / 2.0
        label = self.ax.text(
            mx, my, f"{abs(guide.distance):.1f} mm",
            ha="center", va="center", color=color, fontsize=8, zorder=31,
            bbox={
                "facecolor": "#ffffff", "edgecolor": PALETTE["border"],
                "alpha": 0.94, "boxstyle": "round,pad=0.25",
            },
        )
        self._guide_artists.append(label)

    def _draw_frame_guide(self, guide: GapGuide) -> None:
        """Vẽ khoảng cách tới khung làm việc (màu tím, không có vạch mép)."""
        color = PALETTE["danger"] if guide.outside else FRAME_GUIDE_COLOR
        (gx0, gy0), (gx1, gy1) = guide.start, guide.end
        line, = self.ax.plot(
            [gx0, gx1], [gy0, gy1],
            linestyle=":", linewidth=1.0, color=color, alpha=0.85,
            zorder=29, picker=False,
        )
        self._guide_artists.append(line)
        mx, my = (gx0 + gx1) / 2.0, (gy0 + gy1) / 2.0
        label = self.ax.text(
            mx, my, f"{abs(guide.distance):.1f} mm",
            ha="center", va="center", color=color, fontsize=8, zorder=31,
            bbox={
                "facecolor": "#ffffff", "edgecolor": PALETTE["border"],
                "alpha": 0.9, "boxstyle": "round,pad=0.2",
            },
        )
        self._guide_artists.append(label)

    def _draw_edge_marks(
        self, x0: float, y0: float, x1: float, y1: float, color: str,
    ) -> List:
        """Hai vạch ngắn vuông góc tại 2 mép để biết đo từ đâu tới đâu."""
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        if length <= 1e-9:
            return []
        ux, uy = dx / length, dy / length
        px, py = -uy, ux
        size = min(2.0, max(0.6, length * 0.18))
        marks = []
        for (mx, my) in ((x0, y0), (x1, y1)):
            half = size / 2.0
            line, = self.ax.plot(
                [mx - px * half, mx + px * half],
                [my - py * half, my + py * half],
                color=color, linewidth=1.4, zorder=31, picker=False,
            )
            marks.append(line)
        return marks

    def _draw_frame_guides(
        self, moving_ids: set[int], dx: float, dy: float,
    ) -> None:
        """Fallback: 4 khoảng cách tới khung làm việc (khi không dựng được vùng)."""
        moved = [e for e in self.entities if e.id in moving_ids]
        x0, y0, x1, y1 = bounding_box(
            p for e in moved for p in self._display_points(e)
        )
        x0, y0, x1, y1 = x0 + dx, y0 + dy, x1 + dx, y1 + dy
        others = {
            e.id: bounding_box(self._display_points(e))
            for e in self.entities if e.id not in moving_ids
        }
        for guide in measure_guides((x0, y0, x1, y1), others, self.work_limits):
            color = PALETTE["danger"] if guide.outside else PALETTE["accent"]
            (gx0, gy0), (gx1, gy1) = guide.start, guide.end
            line, = self.ax.plot(
                [gx0, gx1], [gy0, gy1],
                linestyle="--", linewidth=1.2, color=color,
                zorder=30, picker=False,
            )
            self._guide_artists.append(line)
            mx, my = (gx0 + gx1) / 2.0, (gy0 + gy1) / 2.0
            label = self.ax.text(
                mx, my, f"{abs(guide.distance):.1f} mm",
                ha="center", va="center", color=color, fontsize=8, zorder=31,
                bbox={
                    "facecolor": "#ffffff", "edgecolor": PALETTE["border"],
                    "alpha": 0.94, "boxstyle": "round,pad=0.25",
                },
            )
            self._guide_artists.append(label)

    def _preview_drag_anchor(
        self, offset: Tuple[float, float], snapped: bool, distance: float
    ) -> None:
        """Dịch tạm LineCollection theo offset và vẽ thước tới điểm neo."""
        if self.collection is not None:
            segments: List[List[Point]] = []
            for entity in self.entities:
                points = [(p[0] + offset[0], p[1] + offset[1]) for p in entity.points]
                for start, end in zip(points, points[1:]):
                    segments.append([start, end])
            self.collection.set_segments(segments)
        self._draw_anchor_guide(offset, snapped, distance)

    def _preview_move(self, ids: set[int], dx: float, dy: float) -> None:
        self._move_dx, self._move_dy = dx, dy
        if self.collection is not None:
            segments: List[List[Point]] = []
            for entity in self.entities:
                base = self._move_origin.get(entity.id, entity)
                points = (
                    [(p[0] + dx, p[1] + dy) for p in self._display_points(base)]
                    if entity.id in ids else self._display_points(base)
                )
                for start, end in zip(points, points[1:]):
                    segments.append([start, end])
            self.collection.set_segments(segments)
        self._draw_guides(ids, dx, dy)
        self.widget.draw_idle()

    def _restore_preview(self) -> None:
        if self.collection is not None and self._move_origin:
            segments: List[List[Point]] = []
            for entity in self.entities:
                base = self._move_origin.get(entity.id, entity)
                for start, end in zip(self._display_points(base), self._display_points(base)[1:]):
                    segments.append([start, end])
            self.collection.set_segments(segments)
        self._clear_guides()
        self.widget.draw_idle()

    def cancel_move(self) -> None:
        """Huỷ thao tác kéo đang diễn ra, khôi phục vị trí cũ."""
        self._start_drag = False
        self._drag_pending = None
        self._drag_active = False
        self._drag_press_px = None
        self._drag_snap = None
        if self._move_pending is None:
            self._clear_guides()
            return
        self._restore_preview()
        self._move_pending = None
        self._move_active = False
        self._move_origin = {}
        self._move_press_px = None
        self._drag_start = None

    # ----------------------------------------------------------------- box selection & pan

    def _on_scroll(self, event) -> None:
        if event.inaxes != self.ax or event.xdata is None or event.ydata is None:
            return
        step = getattr(event, "step", 0)
        zoom_in = step > 0 or getattr(event, "button", "") == "up"
        factor = 0.85 if zoom_in else (1.0 / 0.85)
        self.zoom_by(factor, anchor=(float(event.xdata), float(event.ydata)))

    def _on_press(self, event) -> None:
        if event.inaxes != self.ax:
            return
        if self.interaction_guard and self.interaction_guard():
            return
        if event.button == 2 or (event.button == 1 and self.pan_mode):
            self._pan_start = (
                float(event.x),
                float(event.y),
                self.ax.get_xlim(),
                self.ax.get_ylim(),
            )
            return
        if event.button != 1:
            return
        if self.placement_mode is not None:
            if event.xdata is not None and event.ydata is not None and self.on_place_click:
                self.on_place_click(float(event.xdata), float(event.ydata))
            return
        if (self.drag_drawing_mode and event.button == 1
                and event.xdata is not None and event.ydata is not None):
            self._drag_pending = (float(event.xdata), float(event.ydata))
            self._drag_press_px = (
                float(event.x) if event.x is not None else None,
                float(event.y) if event.y is not None else None,
            )
            self._drag_active = False
            self._drag_start = None
            return
        if (event.button == 1 and not self.draw_only
                and event.xdata is not None and event.ydata is not None
                and self._hit_start(float(event.xdata), float(event.ydata))):
            self._start_drag = True
            return
        if (event.button == 1 and self.draw_only
                and event.xdata is not None and event.ydata is not None):
            hit_id = self._hit_movable(float(event.xdata), float(event.ydata))
            if hit_id is not None:
                ids = self._group_ids(hit_id)
                self._move_pending = (float(event.xdata), float(event.ydata))
                self._move_press_px = (float(event.x), float(event.y))
                self._move_active = False
                self._move_origin = {
                    e.id: e for e in self.entities if e.id in ids
                }
                self._move_dx = self._move_dy = 0.0
                self._drag_start = None
                self._hover_movable = False
                self._update_cursor()
                return
        self._drag_start = (event.xdata, event.ydata)

    def _on_motion(self, event) -> None:
        if self._pan_start is not None and event.x is not None and event.y is not None:
            sx, sy, (x0, x1), (y0, y1) = self._pan_start
            bbox = self.ax.bbox
            dx = -(float(event.x) - sx) * (x1 - x0) / max(1.0, float(bbox.width))
            dy = -(float(event.y) - sy) * (y1 - y0) / max(1.0, float(bbox.height))
            self.ax.set_xlim(x0 + dx, x1 + dx)
            self.ax.set_ylim(y0 + dy, y1 + dy)
            self._draw_anchor()
            self.widget.draw_idle()
            return
        if event.inaxes != self.ax:
            if self._coord_text is not None:
                self._coord_text.set_text("X: -- mm   Y: -- mm")
                self.widget.draw_idle()
            if self.on_cursor_move is not None:
                self.on_cursor_move(float("nan"), float("nan"))
            return
        if event.xdata is None or event.ydata is None:
            return
        x, y = float(event.xdata), float(event.ydata)
        if self._coord_text is not None:
            self._coord_text.set_text(f"X: {x:.2f} mm   Y: {y:.2f} mm")
            self.widget.draw_idle()
        if self.on_cursor_move is not None:
            self.on_cursor_move(x, y)
        if self._start_drag:
            self.set_start_point(x, y)
            if self.on_start_point_moved is not None:
                self.on_start_point_moved(x, y)
            return
        if self._drag_pending is not None:
            if not self._drag_active and self._drag_press_px is not None and event.x is not None:
                moved_px = ((float(event.x) - self._drag_press_px[0]) ** 2
                            + (float(event.y) - self._drag_press_px[1]) ** 2)
                if moved_px >= 4.0:
                    self._drag_active = True
            if self._drag_active:
                base_dx, base_dy = self.display_offset
                dx = base_dx + x - self._drag_pending[0]
                dy = base_dy + y - self._drag_pending[1]
                bbox = bounding_box(p for e in self.entities for p in e.points)
                offset, snapped, distance = anchor_snap(bbox, (dx, dy))
                self._drag_snap = (offset, snapped, distance)
                self._preview_drag_anchor(offset, snapped, distance)
            return
        if self._move_pending is not None:
            if self._move_press_px is not None and event.x is not None and event.y is not None:
                px = (float(event.x) - self._move_press_px[0]) ** 2
                py = (float(event.y) - self._move_press_px[1]) ** 2
                if not self._move_active and px + py >= 9.0:
                    self._move_active = True
            if self._move_active:
                dx = x - self._move_pending[0]
                dy = y - self._move_pending[1]
                self._preview_move(set(self._move_origin), dx, dy)
            return
        hover = self.draw_only and self._hit_movable(x, y) is not None
        if hover != self._hover_movable:
            self._hover_movable = hover
            self._update_cursor()
        if self._drag_start is None:
            return
        x0, y0 = self._drag_start
        x1, y1 = event.xdata, event.ydata
        if self._drag_rect is None:
            self._drag_rect = Rectangle(
                (min(x0, x1), min(y0, y1)),
                abs(x1 - x0),
                abs(y1 - y0),
                facecolor="none",
                edgecolor="#0078d7",
                linewidth=1.2,
                linestyle="--",
                zorder=10,
            )
            self.ax.add_patch(self._drag_rect)
        else:
            self._drag_rect.set_x(min(x0, x1))
            self._drag_rect.set_y(min(y0, y1))
            self._drag_rect.set_width(abs(x1 - x0))
            self._drag_rect.set_height(abs(y1 - y0))
        self.widget.draw_idle()

    def _on_release(self, event) -> None:
        if self._pan_start is not None and event.button in (1, 2):
            self._pan_start = None
            return
        if self._start_drag and event.button == 1:
            self._start_drag = False
            return
        if self._drag_pending is not None and event.button == 1:
            snap = self._drag_snap
            self._drag_pending = None
            self._drag_active = False
            self._drag_press_px = None
            self._drag_snap = None
            self._clear_guides()
            if snap is not None:
                self.set_display_offset(snap[0][0], snap[0][1])
                if self.on_drag_drawing is not None:
                    self.on_drag_drawing(snap[0][0], snap[0][1])
            self._rebuild_scene(self.entities, preserve_view=True)
            self.refresh_colors()
            self.widget.draw_idle()
            return
        if self._move_pending is not None and event.button == 1:
            ids = set(self._move_origin)
            hit_id = self._hit_movable(*self._move_pending) if self._move_pending else None
            dx, dy = self._move_dx, self._move_dy
            was_active = self._move_active
            if not was_active:
                self._restore_preview()
            self._clear_guides()
            self._move_pending = None
            self._move_active = False
            self._move_origin = {}
            self._move_press_px = None
            self._move_dx = self._move_dy = 0.0
            if was_active:
                if self.on_move_entities is not None and (abs(dx) > 1e-9 or abs(dy) > 1e-9):
                    self.on_move_entities(sorted(ids), dx, dy)
                else:
                    self._rebuild_scene(self.entities, preserve_view=True)
                    self.refresh_colors()
                    self.widget.draw_idle()
                return
            if hit_id is not None and self.current_op and not self.draw_only:
                toggle_selected(self._selection, hit_id, self.current_op)
                self.refresh_colors()
            return
        if self._drag_start is None or event.button != 1:
            return
        moved = self._drag_rect is not None
        if moved:
            self._drag_rect.remove()
            self._drag_rect = None
            x0, y0 = self._drag_start
            x1, y1 = event.xdata, event.ydata
            if x1 is not None and y1 is not None:
                left, right = sorted((x0, x1))
                bottom, top = sorted((y0, y1))
                add = bool(getattr(event, "key", "") == "shift")
                if self.group_mode:
                    hits = [
                        entity.id for entity in self.entities
                        if self._in_box(
                            self._display_points(entity), left, right, bottom, top
                        )
                    ]
                    if hits:
                        self.add_entities_to_group(hits, additive=add)
                    else:
                        self.widget.draw_idle()
                    self._drag_start = None
                    return
                if not add:
                    self._selection = {}
                value = self.current_op or "ON"
                for entity in self.entities:
                    if self._in_box(self._display_points(entity), left, right, bottom, top):
                        self._selection[entity.id] = value
                self.refresh_colors()
        self._drag_start = None
        self.widget.draw_idle()

    @staticmethod
    def _in_box(points, left, right, bottom, top) -> bool:
        for x, y in points:
            if left <= x <= right and bottom <= y <= top:
                return True
        return False

    # ----------------------------------------------------------------- toolpath preview

    def preview_toolpath(
        self, rings: Sequence[Sequence[Point]], color: str = "#000000", style: str = "-"
    ) -> List:
        drawn = []
        for ring in rings:
            if len(ring) < 2:
                continue
            line, = self.ax.plot(
                [p[0] for p in ring], [p[1] for p in ring],
                color=color, linewidth=1.4, linestyle=style, zorder=1,
            )
            drawn.append(line)
        self.widget.draw_idle()
        self._preview.extend(drawn)
        return drawn

    def clear_preview(self) -> None:
        for line in self._preview:
            try:
                line.remove()
            except ValueError:
                pass
        self._preview = []
        self.widget.draw_idle()

    def set_toolpath_visible(self, visible: bool) -> None:
        self.show_toolpath = visible
        if not visible:
            self.clear_preview()

    def bounds(self) -> Optional[Tuple[float, float, float, float]]:
        if not self.entities:
            return None
        xs = [p[0] for e in self.entities for p in self._display_points(e)]
        ys = [p[1] for e in self.entities for p in self._display_points(e)]
        if not xs:
            return None
        return min(xs), min(ys), max(xs), max(ys)

    def _auto_scale(self) -> None:
        b = self.bounds()
        if not b:
            if not self.show_limits:
                return
            x0, y0, x1, y1 = work_area_bounds(self.work_limits)
        else:
            x0, y0, x1, y1 = b
            if self.show_limits:
                wx0, wy0, wx1, wy1 = work_area_bounds(self.work_limits)
                x0, y0 = min(x0, wx0), min(y0, wy0)
                x1, y1 = max(x1, wx1), max(y1, wy1)
        pad = max(1.0, (x1 - x0 + y1 - y0) * 0.05)
        self.ax.set_xlim(x0 - pad, x1 + pad)
        self.ax.set_ylim(y0 - pad, y1 + pad)

    def _notify(self, selected: int = -1) -> None:
        if self.on_selection_change:
            self.on_selection_change()
        if self.on_toolpath_change and self.show_toolpath:
            self.on_toolpath_change()
