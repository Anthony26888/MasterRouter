"""Main application window for DXF -> Mach3 G-code."""

from __future__ import annotations

import logging
import math
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Dict, List, Optional

from core.coordinates import (
    anchor_offset,
    bbox_corner,
    center_entities_in_work_area,
    get_anchor,
    get_work_limits,
    group_anchor_offset,
    suggest_rotation,
    work_area_bounds,
)
from core.dxf_loader import load_drawing
from core.gcode import GenerateResult, generate, write_program
from core.gcode_parser import parse_text
from core.geometry import (
    bounding_box,
    explode_entity,
    rotate_entities,
    translate_entities,
)
from core.machine_state import get_home
from core.models import Entity, Group, Operation, Params, Project
from core.presets import load_presets, machine_defaults
from core.project_io import open_project, save_project
from core.selection import toggle_selected
from core.settings import apply_settings, current_settings, load_settings, save_settings
from core.shapes import next_entity_id
from core.toolpath import ToolpathPlan, nearest_point_on_plan
from ui.canvas import DrawingCanvas
from ui.icons import icon
from ui.params_panel import ParamsPanel
from ui.settings_dialog import ask_settings
from ui.shape_dialog import SHAPE_META, ask_shape_entity
from ui.sim3d_panel import Sim3DWindow
from ui.theme import (
    FONT_BADGE,
    FONT_BOLD,
    FONT_SMALL,
    PALETTE,
    create_card,
    icon_button,
)
from ui.theme import apply as apply_theme

LOGGER = logging.getLogger("dxf2nc")

OPS = {
    "Cắt ngoài (OUT)": "OUT",
    "Cắt trong (IN)": "IN",
    "Trên nét (ON)": "ON",
    "Phay theo nét (CUT)": "CUT",
    "Khoét lòng (POCKET)": "POCKET",
    "Khoan (DRILL)": "DRILL",
}
OPS_LABELS = {
    "OUT": "Offset ra ngoài bán kính dao, dùng cho biên ngoài",
    "IN": "Offset vào trong bán kính dao, dùng cho lỗ/biên trong",
    "ON": "Chạy đúng tâm đường nét, áp dụng được cho nét hở",
    "CUT": "Hạ dao một lần đúng tổng sâu, cắt liên tục theo nét, không nhấc giữa các đoạn",
    "POCKET": "Khoét lòng theo nhiều vòng offset liên tiếp",
    "DRILL": "Khoan peck tại tâm đường tròn hoặc hình kín",
}
OP_ITEMS = (
    ("Cắt ngoài", "OUT", "op_out", "out"),
    ("Cắt trong", "IN", "op_in", "in"),
    ("Trên nét", "ON", "op_on", "on"),
    ("Phay theo nét", "CUT", "op_cut", "cut"),
    ("Khoét lòng", "POCKET", "op_pocket", "pocket"),
    ("Khoan", "DRILL", "op_drill", "drill"),
)
SHAPE_ITEMS = (
    ("Đoạn thẳng", "LINE", "shape_line"),
    ("Hình vuông", "SQUARE", "shape_square"),
    ("Chữ nhật", "RECT", "shape_rect"),
    ("Hình tròn", "CIRCLE", "shape_circle"),
    ("Tam giác", "TRIANGLE", "shape_triangle"),
    ("Lục giác", "HEXAGON", "shape_hexagon"),
)


class MainWindow:
    """Wires the parameter panel, drawing canvas and CAM core together."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Master Router")
        self.root.geometry("1440x880")
        self.root.minsize(1100, 700)
        self._icons: dict[tuple, object] = {}

        self.entities: List[Entity] = []
        self.operations: Dict[int, Operation] = {}
        self.params: Params = machine_defaults()
        self.source_path: str = ""
        self.result: Optional[GenerateResult] = None
        self.current_kind = "ON"
        self.canvas: object | None = None
        self.show_limits = tk.BooleanVar(value=True)
        self.show_toolpath = tk.BooleanVar(value=True)
        self.header_status_var = tk.StringVar(value="Chưa mở bản vẽ")
        self.sel_count_var = tk.StringVar(value="0 nét")
        self.kind_desc_var = tk.StringVar(value=OPS_LABELS["ON"])
        self.offset_status_var = tk.StringVar(value="Chưa set điểm đầu thực tế")
        self.kind_buttons: dict[str, ttk.Button] = {}
        self.shape_buttons: dict[str, ttk.Button] = {}
        self.toolpath_btn: Optional[ttk.Button] = None
        self.pan_btn: Optional[ttk.Button] = None
        self.cancel_mode_btn: Optional[ttk.Button] = None
        self.active_shape_tool: Optional[str] = None
        self.canvas_mode_var = tk.StringVar(value="Chọn nét")
        self.created_count_var = tk.StringVar(value="0 nét")
        self.created_ids: list[int] = []
        self.created_labels: dict[int, str] = {}
        self.shape_defaults: dict[str, dict] = {}

        apply_settings(load_settings())

        apply_theme(root)
        self._build_menu()
        self._build_body()
        self._bind_shortcuts()
        self._update_status()

    # ----------------------------------------------------------------- layout

    def _icon(self, name: str, size: int = 20, color: str | None = None):
        key = (name, size, color or "ink")
        image = self._icons.get(key)
        if image is None:
            image = icon(name, size, color)
            self._icons[key] = image
        return image

    def _build_menu(self) -> None:
        menu = tk.Menu(self.root)
        file_menu = tk.Menu(menu, tearoff=False)
        for label, command in (
            ("Mở bản vẽ DXF/DWG...", self.open_dxf),
            ("Mở dự án...", self.open_project),
            ("Lưu dự án...", self.save_project),
            ("Xuất G-code .nc...", self.export_nc),
        ):
            file_menu.add_command(label=label, command=command)
        file_menu.add_separator()
        file_menu.add_command(label="Thoát", command=self.root.destroy)
        menu.add_cascade(label="Tệp", menu=file_menu)
        tool_menu = tk.Menu(menu, tearoff=False)
        tool_menu.add_command(label="Xem trước toolpath", command=self.preview_now)
        tool_menu.add_command(label="Mô phỏng 3D", command=self.simulate_current)
        tool_menu.add_command(label="Mô phỏng file .nc...", command=self.simulate_file)
        menu.add_cascade(label="Công cụ", menu=tool_menu)
        help_menu = tk.Menu(menu, tearoff=False)
        help_menu.add_command(label="Giả định & an toàn", command=self.show_help)
        help_menu.add_command(label="Giới thiệu chương trình...", command=self.show_about)
        menu.add_cascade(label="Trợ giúp", menu=help_menu)
        self.root.config(menu=menu)

    def _build_header(self, parent: tk.Misc) -> None:
        header = ttk.Frame(parent, style="Header.TFrame", padding=(16, 10))
        header.pack(fill="x")
        from ui.logo import photo_image

        logo = photo_image(header, 40)
        if logo is not None:
            label = ttk.Label(header, image=logo, style="Header.TLabel")
            label.image = logo
            label.pack(side="left", padx=(0, 12))

        title_col = ttk.Frame(header, style="Header.TFrame")
        title_col.pack(side="left", fill="y")
        ttk.Label(
            title_col, text="Master Router", style="Header.TLabel",
            foreground=PALETTE["accent"],
        ).pack(anchor="w")
        ttk.Label(
            title_col, text="CAM Desktop · DXF/DWG → G-code Mach3",
            style="Muted.TLabel",
        ).pack(anchor="w")

        # Badges bên phải header
        badges = ttk.Frame(header, style="Header.TFrame")
        badges.pack(side="right")

        safety_pill = tk.Frame(
            badges,
            bg=PALETTE["warning_bg"],
            highlightthickness=1,
            highlightbackground=PALETTE["warning_border"],
            padx=10,
            pady=5,
        )
        safety_pill.pack(side="right", padx=(8, 0))
        warn_lbl = tk.Label(
            safety_pill, image=self._icon("warning", 15, "warning"),
            bg=PALETTE["warning_bg"],
        )
        warn_lbl.pack(side="left", padx=(0, 5))
        tk.Label(
            safety_pill, text="Z=0 = mặt trên phôi",
            bg=PALETTE["warning_bg"], fg=PALETTE["warning"], font=FONT_BADGE,
        ).pack(side="left")

        status_pill = tk.Frame(
            badges,
            bg=PALETTE["surface"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            padx=10,
            pady=5,
        )
        status_pill.pack(side="right")
        doc_lbl = tk.Label(
            status_pill, image=self._icon("document", 15, "accent"),
            bg=PALETTE["surface"],
        )
        doc_lbl.pack(side="left", padx=(0, 5))
        tk.Label(
            status_pill, textvariable=self.header_status_var,
            bg=PALETTE["surface"], fg=PALETTE["ink"], font=FONT_SMALL,
        ).pack(side="left")

        tk.Frame(parent, bg=PALETTE["border"], height=1).pack(fill="x")

    def _build_toolbar(self, parent: tk.Misc) -> None:
        bar_card = create_card(parent, padding=(10, 6))
        bar_card.pack(fill="x", padx=12, pady=(10, 8))

        def add_group(actions) -> None:
            for name, label, command, tip, color, btn_style in actions:
                image = self._icon(name, 18, color)
                btn = icon_button(
                    bar_card, image, command, tip,
                    style=btn_style, text=label, compound="left",
                )
                btn.pack(side="left", padx=2)

        add_group([
            ("folder_open", "Mở DXF", self.open_dxf,
             "Mở bản vẽ DXF hoặc DWG", "accent", "Toolbar.TButton"),
            ("project", "Dự án", self.open_project,
             "Mở dự án .mrc", "ink", "Toolbar.TButton"),
            ("save", "Lưu", self.save_project,
             "Lưu dự án .mrc", "ink", "Toolbar.TButton"),
        ])
        ttk.Separator(bar_card, orient="vertical").pack(
            side="left", fill="y", padx=8, pady=3
        )

        # Nút CTA chính: Xuất NC
        export_btn = icon_button(
            bar_card, self._icon("bolt", 18, "white"), self.export_nc,
            "Xuất G-code .nc cho Mach3",
            style="Accent.TButton", text="Xuất NC", compound="left",
        )
        export_btn.pack(side="left", padx=2)

        self.toolpath_btn = icon_button(
            bar_card, self._icon("toolpath", 18, "accent"), self._toggle_toolpath_button,
            "Bật/tắt xem trước đường chạy dao",
            style="ToggleOn.TButton", text="Toolpath", compound="left",
        )
        self.toolpath_btn.pack(side="left", padx=(4, 2))

        ttk.Separator(bar_card, orient="vertical").pack(
            side="left", fill="y", padx=8, pady=3
        )
        add_group([
            ("view_in_ar", "Mô phỏng 3D", self.simulate_current,
             "Mô phỏng 3D chương trình hiện tại", "accent", "Toolbar.TButton"),
            ("code", "File NC", self.simulate_file,
             "Mô phỏng file .nc có sẵn", "ink", "Toolbar.TButton"),
        ])

        # Nhóm trợ giúp bên phải
        icon_button(
            bar_card, self._icon("settings", 18, "ink"), self.show_settings,
            "Cài đặt toạ độ HOME và khu vực làm việc",
            style="Toolbar.TButton", text="Cài đặt", compound="left",
        ).pack(side="right", padx=2)
        icon_button(
            bar_card, self._icon("info", 18, "accent"), self.show_about,
            "Giới thiệu chương trình",
            style="Toolbar.TButton", text="Giới thiệu", compound="left",
        ).pack(side="right", padx=2)
        icon_button(
            bar_card, self._icon("help", 18, "warning"), self.show_help,
            "Giả định & quy tắc an toàn",
            style="Toolbar.TButton", text="An toàn", compound="left",
        ).pack(side="right", padx=2)

    def _build_body(self) -> None:
        self._build_header(self.root)
        self._build_toolbar(self.root)

        container = ttk.Frame(self.root, style="TFrame")
        container.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        sidebar = create_card(container, padding=6)
        sidebar.configure(width=410)
        sidebar.pack(side="left", fill="y", padx=(0, 10))
        sidebar.pack_propagate(False)

        tabs = ttk.Notebook(sidebar)
        tabs.pack(fill="both", expand=True)
        self.tabs = tabs

        param_tab = ttk.Frame(tabs, style="Card.TFrame", padding=(2, 6, 2, 2))
        tabs.add(
            param_tab, text=" Thông số",
            image=self._icon("sliders", 16, "accent"), compound="left",
        )
        self.params_panel = ParamsPanel(
            param_tab, on_change=self._params_changed,
            get_toolpath_bounds=self._toolpath_bounds_for_panel,
        )
        self.params_panel.pack(fill="both", expand=True)

        op_tab = ttk.Frame(tabs, style="Card.TFrame", padding=(6, 8))
        tabs.add(
            op_tab, text=" Gia công",
            image=self._icon("cut", 16, "accent"), compound="left",
        )
        self._build_controls(op_tab)

        draw_tab = ttk.Frame(tabs, style="Card.TFrame", padding=(6, 8))
        tabs.add(
            draw_tab, text=" Vẽ hình",
            image=self._icon("draw", 16, "accent"), compound="left",
        )
        self._build_draw_controls(draw_tab)
        self.draw_tab = draw_tab

        right = ttk.Frame(container, style="TFrame")
        right.pack(side="left", fill="both", expand=True)
        self._build_canvas_bar(right)
        canvas_card = create_card(right, padding=2)
        canvas_card.pack(fill="both", expand=True)
        self.anchor_status_var = tk.StringVar(value="Chưa dùng điểm cố định (ốc eto)")
        status_bar = ttk.Frame(right, style="TFrame")
        status_bar.pack(fill="x", pady=(4, 0))
        ttk.Label(
            status_bar, textvariable=self.anchor_status_var,
            style="Muted.TLabel", anchor="w",
        ).pack(fill="x")
        self.canvas = DrawingCanvas(canvas_card)
        self.canvas.show_toolpath = self.show_toolpath.get()
        self.canvas.current_op = self.current_kind
        self.canvas.on_selection_change = self._selection_changed
        self.canvas.on_toolpath_change = self.preview_now
        self.canvas.on_place_click = self._on_canvas_place
        self.canvas.on_pick_segment = self._on_pick_segment
        self.canvas.on_move_entities = self._move_entities
        self.canvas.on_start_point_moved = self._on_start_point_moved
        self.canvas.on_drag_drawing = self._on_drag_drawing
        self.canvas.on_group_changed = self._on_group_changed
        self.canvas.movable_ids = set(self.created_ids)
        tabs.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        self._on_tab_changed()

    def _on_tab_changed(self, _event=None) -> None:
        if self.canvas is None:
            return
        self.canvas.cancel_move()
        self.canvas.draw_only = str(self.tabs.select()) == str(self.draw_tab)

    def _section_title(self, parent: tk.Misc, title: str, icon_name: str, right_var: tk.StringVar | None = None) -> None:
        row = ttk.Frame(parent, style="Surface.TFrame")
        row.pack(fill="x", pady=(0, 6))
        ttk.Label(
            row, image=self._icon(icon_name, 15, "accent"),
            background=PALETTE["surface"],
        ).pack(side="left", padx=(0, 6))
        ttk.Label(
            row, text=title, font=FONT_BADGE,
            foreground=PALETTE["muted"], background=PALETTE["surface"],
        ).pack(side="left")
        if right_var is not None:
            ttk.Label(
                row, textvariable=right_var, font=FONT_BADGE,
                foreground=PALETTE["accent"], background=PALETTE["surface"],
            ).pack(side="right")

    def _build_canvas_bar(self, parent: ttk.Frame) -> None:
        bar = create_card(parent, padding=(8, 4))
        bar.pack(fill="x", pady=(0, 6))

        icon_button(
            bar, self._icon("zoom_in", 17, "ink"), self.canvas_zoom_in,
            "Phóng to bản vẽ (hoặc cuộn chuột lên)",
            style="Toolbar.TButton", text="Phóng to", compound="left",
        ).pack(side="left", padx=2)
        icon_button(
            bar, self._icon("zoom_out", 17, "ink"), self.canvas_zoom_out,
            "Thu nhỏ bản vẽ (hoặc cuộn chuột xuống)",
            style="Toolbar.TButton", text="Thu nhỏ", compound="left",
        ).pack(side="left", padx=2)
        icon_button(
            bar, self._icon("zoom_fit", 17, "accent"), self.canvas_zoom_fit,
            "Thu phóng vừa bản vẽ & khung làm việc",
            style="Toolbar.TButton", text="Vừa khung", compound="left",
        ).pack(side="left", padx=2)

        ttk.Separator(bar, orient="vertical").pack(
            side="left", fill="y", padx=8, pady=3
        )
        self.pan_btn = icon_button(
            bar, self._icon("pan", 17, "muted"), self.toggle_pan_mode,
            "Bật/tắt chế độ kéo di chuyển vùng nhìn (hoặc giữ chuột giữa)",
            style="Toolbar.TButton", text="Kéo xem", compound="left",
        )
        self.pan_btn.pack(side="left", padx=2)

        ttk.Separator(bar, orient="vertical").pack(
            side="left", fill="y", padx=8, pady=3
        )
        self.drag_drawing_btn = icon_button(
            bar, self._icon("rotate", 17, "accent"), self.toggle_drag_drawing_mode,
            "Kéo toàn bộ bản vẽ sao cho góc bao chạm điểm cố định (ốc eto)",
            style="Toolbar.TButton", text="Kéo bản vẽ", compound="left",
        )
        self.drag_drawing_btn.pack(side="left", padx=2)
        self.group_mode_btn = icon_button(
            bar, self._icon("layers", 17, "accent"), self.toggle_group_mode,
            "Bật chế độ kéo khung chọn nhóm hình (Shift+kéo để cộng thêm)",
            style="Toolbar.TButton", text="Chọn nhóm", compound="left",
        )
        self.group_mode_btn.pack(side="left", padx=2)
        self.clear_group_btn = icon_button(
            bar, self._icon("clear", 17, "danger"), self.clear_active_group,
            "Xoá nhóm đang chọn và đưa các hình về vị trí trước khi căn",
            style="Secondary.TButton", text="Bỏ chọn nhóm", compound="left",
        )
        self.clear_group_btn.configure(state="disabled")
        self.clear_group_btn.pack(side="left", padx=2)
        icon_button(
            bar, self._icon("target", 17, "ink"), self.snap_group_to_anchor,
            "Đưa nhóm hình đang chọn vào đúng điểm G",
            style="Toolbar.TButton", text="Căn nhóm vào G", compound="left",
        ).pack(side="left", padx=2)
        icon_button(
            bar, self._icon("target", 17, "ink"), self.snap_drawing_to_anchor,
            "Căn góc bao bản vẽ vào đúng điểm cố định",
            style="Toolbar.TButton", text="Căn vào G", compound="left",
        ).pack(side="left", padx=2)
        icon_button(
            bar, self._icon("reset", 17, "muted"), self.clear_anchor_offset,
            "Bỏ định vị, đưa bản vẽ về toạ độ gốc",
            style="Toolbar.TButton", text="Bỏ neo", compound="left",
        ).pack(side="left", padx=2)

        self.cancel_mode_btn = icon_button(
            bar, self._icon("close", 14, "danger"), self.cancel_canvas_mode,
            "Thoát chế độ đang bật (Esc)",
            style="Secondary.TButton", text="Huỷ", compound="left",
        )

        mode_pill = tk.Frame(
            bar, bg=PALETTE["surface"],
            highlightthickness=1, highlightbackground=PALETTE["border"],
            padx=8, pady=3,
        )
        mode_pill.pack(side="right", padx=(4, 0))
        tk.Label(
            mode_pill, textvariable=self.canvas_mode_var,
            bg=PALETTE["surface"], fg=PALETTE["ink"], font=FONT_SMALL,
        ).pack(side="left")

    def _build_draw_controls(self, parent: ttk.Frame) -> None:
        shape_card = create_card(parent, padding=(10, 8), bg=PALETTE["surface"])
        shape_card.pack(fill="x", pady=(0, 8))
        self._section_title(shape_card, "TẠO NÉT & HÌNH (mm)", "draw")

        grid = ttk.Frame(shape_card, style="Surface.TFrame")
        grid.pack(fill="x")
        self.shape_buttons = {}
        for index, (label, kind, icon_name) in enumerate(SHAPE_ITEMS):
            btn = icon_button(
                grid,
                self._icon(icon_name, 20, "accent"),
                lambda k=kind: self.toggle_shape_tool(k),
                f"Đặt {label.lower()} — click lên bản vẽ để nhập kích thước (mm)",
                style="Op.TButton",
                text=label,
                compound="top",
            )
            btn.grid(row=index // 3, column=index % 3, sticky="ew", padx=3, pady=3)
            self.shape_buttons[kind] = btn
        for col in range(3):
            grid.columnconfigure(col, weight=1)

        icon_button(
            shape_card,
            self._icon("target", 15, "accent"),
            self.place_active_at_center,
            "Mở ngay hộp nhập kích thước và đặt tại tâm khung làm việc",
            style="Secondary.TButton",
            text="Đặt tại tâm khung làm việc...",
            compound="left",
        ).pack(fill="x", pady=(6, 0))

        ttk.Label(
            shape_card,
            text="Chọn hình rồi click lên bản vẽ: hộp nhập kích thước (mm) hiện tại vị trí đặt. "
                 "Giữ chuột trái trên hình đã tạo để kéo; nét đứt và số mm hiện khoảng cách "
                 "tới mép các nét lân cận và tới 4 cạnh khung làm việc.",
            style="SurfaceMuted.TLabel",
            justify="left",
            wraplength=330,
        ).pack(anchor="w", pady=(6, 0))

        # Danh sách & xoá nét đã tạo
        created_card = create_card(parent, padding=(10, 8), bg=PALETTE["surface"])
        created_card.pack(fill="both", expand=True)
        self._section_title(created_card, "NÉT ĐÃ TẠO", "layers", self.created_count_var)

        list_wrap = ttk.Frame(created_card, style="Surface.TFrame")
        list_wrap.pack(fill="both", expand=True, pady=(0, 8))
        sb = ttk.Scrollbar(list_wrap, orient="vertical")
        sb.pack(side="right", fill="y")
        self.created_list = tk.Listbox(
            list_wrap,
            height=6,
            selectmode="extended",
            yscrollcommand=sb.set,
            bg=PALETTE["panel"],
            fg=PALETTE["ink"],
            selectbackground=PALETTE["accent_soft"],
            selectforeground=PALETTE["accent2"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            relief="flat",
            font=FONT_SMALL,
        )
        self.created_list.pack(side="left", fill="both", expand=True)
        sb.config(command=self.created_list.yview)
        self.created_list.bind("<<ListboxSelect>>", self._on_created_list_select)

        del_row = ttk.Frame(created_card, style="Surface.TFrame")
        del_row.pack(fill="x", pady=(0, 6))
        icon_button(
            del_row,
            self._icon("trash", 16, "danger"),
            self.delete_selected_entities,
            "Xoá nét đang chọn trên bản vẽ hoặc trong danh sách (phím Delete)",
            style="Secondary.TButton",
            text="Xoá nét chọn",
            compound="left",
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))
        icon_button(
            del_row,
            self._icon("undo", 16, "ink"),
            self.undo_last_created,
            "Hoàn tác nét vừa vẽ gần nhất",
            style="Secondary.TButton",
            text="Hoàn tác",
            compound="left",
        ).pack(side="left", fill="x", expand=True, padx=(4, 0))

        icon_button(
            created_card,
            self._icon("clear", 15, "danger"),
            self.clear_created_entities,
            "Xoá toàn bộ các nét do bạn đã vẽ (giữ nguyên file DXF gốc)",
            style="Secondary.TButton",
            text="Xoá tất cả nét đã tạo",
            compound="left",
        ).pack(fill="x")

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Escape>", lambda _e: self.cancel_canvas_mode())
        for key in ("<Delete>", "<BackSpace>"):
            self.root.bind(key, self._on_delete_key)

    def _on_delete_key(self, event) -> None:
        widget = getattr(event, "widget", None)
        if widget is not None:
            cls = widget.winfo_class()
            if cls in ("Entry", "TEntry", "TCombobox", "Text", "Spinbox"):
                return
        if self.canvas and (self.canvas.selected_ids() or self.created_list.curselection()):
            self.delete_selected_entities()

    # ----------------------------------------------------------------- zoom & draw actions

    def canvas_zoom_in(self) -> None:
        if self.canvas is not None:
            self.canvas.zoom_in()

    def canvas_zoom_out(self) -> None:
        if self.canvas is not None:
            self.canvas.zoom_out()

    def canvas_zoom_fit(self) -> None:
        if self.canvas is not None:
            self.canvas.zoom_fit()

    def toggle_pan_mode(self) -> None:
        if self.canvas is None:
            return
        next_pan = not self.canvas.pan_mode
        if next_pan:
            self.active_shape_tool = None
            self._refresh_shape_buttons()
        self.canvas.set_pan_mode(next_pan)
        self._sync_canvas_mode_ui()

    # ----------------------------------------------------------------- anchor placement

    def toggle_drag_drawing_mode(self) -> None:
        """Bật/tắt chế độ kéo toàn bộ bản vẽ vào điểm cố định."""
        if self.canvas is None:
            return
        next_mode = not self.canvas.drag_drawing_mode
        if next_mode:
            self.active_shape_tool = None
            self._refresh_shape_buttons()
        self.canvas.set_drag_drawing_mode(next_mode)
        self._sync_canvas_mode_ui()

    def toggle_group_mode(self) -> None:
        """Bật/tắt chế độ kéo khung chọn nhóm hình trên canvas chính."""
        if self.canvas is None:
            return
        next_mode = not self.canvas.group_mode
        if next_mode:
            self.active_shape_tool = None
            self._refresh_shape_buttons()
        self.canvas.set_group_mode(next_mode)
        self._sync_canvas_mode_ui()

    def snap_group_to_anchor(self) -> None:
        """Đưa nhóm hình đang chọn vào đúng điểm cố định (ốc eto)."""
        if self.canvas is None:
            return
        group = self.canvas.active_group_obj()
        if group is None or not group.ids:
            messagebox.showinfo(
                "Chưa có nhóm",
                "Bật nút 'Chọn nhóm' rồi kéo khung bao quanh các hình cần căn.",
            )
            return
        bbox = self.canvas.group_bbox(group)
        if bbox == (0.0, 0.0, 0.0, 0.0):
            messagebox.showinfo("Chưa có nhóm", "Nhóm không còn hình nào hợp lệ.")
            return
        dx, dy = group_anchor_offset(bbox)
        group.offset_x += dx
        group.offset_y += dy
        self.result = None
        self.canvas.set_group_mode(False)
        self._sync_canvas_mode_ui()
        self.canvas.update_entities(self.entities, preserve_view=True)
        if self.show_toolpath.get() and self.operations:
            self.preview_now()
        anchor = get_anchor()
        self.anchor_status_var.set(
            f"Đã căn nhóm {self.canvas.active_group + 1} "
            f"({len(group.ids)} hình) vào G ({anchor.corner}) · "
            f"Δ ({dx:+.2f}, {dy:+.2f}) · đã ẩn viền nhóm"
        )
        self._update_status()

    def clear_groups(self) -> None:
        """Xoá mọi nhóm đã tạo (hoàn vị trí tất cả nhóm)."""
        if self.canvas is None:
            return
        self.canvas.clear_groups()
        self.result = None
        if self.show_toolpath.get() and self.operations:
            self.preview_now()
        self.anchor_status_var.set("Chưa dùng điểm cố định (ốc eto)")
        self._update_status()

    def clear_active_group(self) -> None:
        """Xoá nhóm đang chọn, đưa hình trong nhóm về vị trí trước khi căn."""
        if self.canvas is None or not self.canvas.clear_active_group():
            messagebox.showinfo("Chưa có nhóm", "Chưa có nhóm hình nào đang chọn.")
            return
        self.result = None
        if self.show_toolpath.get() and self.operations:
            self.preview_now()
        group = self.canvas.active_group_obj()
        if group is None:
            self.anchor_status_var.set("Chưa dùng điểm cố định (ốc eto)")
        else:
            self.anchor_status_var.set(
                f"Đã bỏ nhóm trước · nhóm hiện tại: {len(group.ids)} hình "
                f"Δ ({group.offset_x:+.2f}, {group.offset_y:+.2f})"
            )
        self._update_status()

    def _on_group_changed(self) -> None:
        """Nhóm vừa được chọn/đổi: cập nhật nút, preview và trạng thái."""
        self.result = None
        if self.clear_group_btn is not None:
            has_group = bool(self.canvas and self.canvas.active_group_obj())
            self.clear_group_btn.configure(
                state="normal" if has_group else "disabled"
            )
        if self.show_toolpath.get() and self.operations:
            self.preview_now()
        group = self.canvas.active_group_obj() if self.canvas else None
        if group is not None and group.ids:
            self.anchor_status_var.set(
                f"Nhóm {self.canvas.active_group + 1}: {len(group.ids)} hình · "
                f"Δ ({group.offset_x:+.2f}, {group.offset_y:+.2f})"
            )
        else:
            self.anchor_status_var.set("Chưa dùng điểm cố định (ốc eto)")
        self._update_status()

    def _anchor_bbox(self) -> Optional[tuple[float, float, float, float]]:
        if not self.entities:
            return None
        return bounding_box(p for e in self.entities for p in e.points)

    def snap_drawing_to_anchor(self) -> None:
        """Căn góc bao bản vẽ vào đúng điểm cố định (ốc eto)."""
        bbox = self._anchor_bbox()
        if bbox is None:
            messagebox.showinfo("Chưa có bản vẽ", "Hãy mở bản vẽ DXF trước.")
            return
        dx, dy = anchor_offset(bbox)
        self._apply_anchor_offset(dx, dy)
        self._update_anchor_status(snapped=True, distance=0.0)

    def clear_anchor_offset(self) -> None:
        """Bỏ định vị: bản vẽ về toạ độ gốc, tắt cờ dùng điểm neo."""
        self._apply_anchor_offset(0.0, 0.0, use_anchor=False)
        self._update_anchor_status(snapped=False, distance=0.0, active=False)

    def _on_drag_drawing(self, dx: float, dy: float) -> None:
        """Canvas thả bản vẽ ở offset mới (đã tính snap vào điểm neo)."""
        self._apply_anchor_offset(dx, dy)
        bbox = self._anchor_bbox()
        distance = 0.0
        snapped = False
        if bbox is not None:
            corner = bbox_corner(bbox, get_anchor().corner)
            anchor = get_anchor()
            distance = math.hypot(corner[0] + dx - anchor.x, corner[1] + dy - anchor.y)
            snapped = distance <= 1e-6
        self._update_anchor_status(snapped=snapped, distance=distance)

    def _apply_anchor_offset(
        self, dx: float, dy: float, use_anchor: bool = True
    ) -> None:
        """Đồng bộ offset định vị giữa canvas, thông số, toolpath và mô phỏng."""
        if self.canvas is not None:
            self.canvas.set_display_offset(dx, dy)
        self.params_panel.vars["translate_x"].set(f"{dx:.3f}")
        self.params_panel.vars["translate_y"].set(f"{dy:.3f}")
        self.params_panel._manual.discard("translate_x")
        self.params_panel._manual.discard("translate_y")
        self.params_panel.flags["use_anchor"].set(bool(use_anchor))
        if use_anchor:
            self.params_panel.flags["use_start_offset"].set(False)
        self.result = None
        if self.show_toolpath.get() and self.entities and self.operations:
            self.preview_now()
        self._update_status()

    def _update_anchor_status(
        self, snapped: bool, distance: float, active: bool = True
    ) -> None:
        """Cập nhật dòng trạng thái định vị dưới canvas."""
        if not hasattr(self, "anchor_status_var"):
            return
        if not active:
            self.anchor_status_var.set("Chưa dùng điểm cố định (ốc eto)")
            return
        anchor = get_anchor()
        if snapped:
            self.anchor_status_var.set(
                f"Đã khớp điểm G ({anchor.corner}) · "
                f"G X{anchor.x:g} Y{anchor.y:g} · Δ "
                f"{self.params_panel.vars['translate_x'].get()}, "
                f"{self.params_panel.vars['translate_y'].get()}"
            )
        else:
            self.anchor_status_var.set(
                f"Điểm G ({anchor.corner}) chưa khớp: còn {distance:.1f} mm"
            )

    def cancel_canvas_mode(self) -> None:
        self.active_shape_tool = None
        if self.canvas is not None:
            self.canvas.cancel_move()
            self.canvas.set_placement_mode(None)
            self.canvas.set_pan_mode(False)
            self.canvas.set_drag_drawing_mode(False)
            self.canvas.set_group_mode(False)
        self._refresh_shape_buttons()
        self._sync_canvas_mode_ui()

    def toggle_shape_tool(self, shape_kind: str) -> None:
        if self.active_shape_tool == shape_kind:
            self.cancel_canvas_mode()
            return
        self.active_shape_tool = shape_kind
        if self.canvas is not None:
            self.canvas.set_placement_mode(shape_kind)
        self._refresh_shape_buttons()
        self._sync_canvas_mode_ui()

    def _refresh_shape_buttons(self) -> None:
        for kind, btn in self.shape_buttons.items():
            btn.configure(
                style="OpActive.TButton" if kind == self.active_shape_tool else "Op.TButton"
            )

    def _sync_canvas_mode_ui(self) -> None:
        pan_on = bool(self.canvas and self.canvas.pan_mode)
        drag_on = bool(self.canvas and self.canvas.drag_drawing_mode)
        group_on = bool(self.canvas and self.canvas.group_mode)
        if self.pan_btn is not None:
            self.pan_btn.configure(
                style="ToggleOn.TButton" if pan_on else "Toolbar.TButton",
                image=self._icon("pan", 17, "accent" if pan_on else "muted"),
            )
        if self.drag_drawing_btn is not None:
            self.drag_drawing_btn.configure(
                style="ToggleOn.TButton" if drag_on else "Toolbar.TButton",
                image=self._icon("rotate", 17, "accent" if drag_on else "ink"),
            )
        if self.group_mode_btn is not None:
            self.group_mode_btn.configure(
                style="ToggleOn.TButton" if group_on else "Toolbar.TButton",
                image=self._icon("layers", 17, "accent" if group_on else "ink"),
            )
        if self.active_shape_tool:
            title, _ = SHAPE_META[self.active_shape_tool]
            self.canvas_mode_var.set(f"Đặt {title}: click lên bản vẽ (Esc huỷ)")
            if self.cancel_mode_btn is not None:
                self.cancel_mode_btn.pack(side="right", padx=(6, 0))
        elif pan_on:
            self.canvas_mode_var.set("Kéo xem: giữ chuột trái để di chuyển")
            if self.cancel_mode_btn is not None:
                self.cancel_mode_btn.pack(side="right", padx=(6, 0))
        elif drag_on:
            self.canvas_mode_var.set("Kéo bản vẽ vào điểm G (góc bao)")
            if self.cancel_mode_btn is not None:
                self.cancel_mode_btn.pack(side="right", padx=(6, 0))
        elif group_on:
            self.canvas_mode_var.set("Chọn nhóm: kéo khung quanh các hình (Shift+kéo để cộng)")
            if self.cancel_mode_btn is not None:
                self.cancel_mode_btn.pack(side="right", padx=(6, 0))
        else:
            self.canvas_mode_var.set("Chọn nét")
            if self.cancel_mode_btn is not None:
                self.cancel_mode_btn.pack_forget()

    def _on_canvas_place(self, x: float, y: float) -> None:
        if not self.active_shape_tool:
            return
        self.place_shape_at(self.active_shape_tool, (x, y))

    def place_active_at_center(self) -> None:
        kind = self.active_shape_tool or "RECT"
        x0, y0, x1, y1 = work_area_bounds()
        self.place_shape_at(kind, ((x0 + x1) / 2.0, (y0 + y1) / 2.0))

    def place_shape_at(self, shape_kind: str, point: tuple[float, float]) -> Optional[Entity]:
        entity_id = next_entity_id(self.entities)
        res = ask_shape_entity(
            self.root,
            shape_kind,
            point,
            entity_id,
            initial=self.shape_defaults.get(shape_kind),
        )
        if res is None:
            return None
        entity, summary, saved = res
        self.shape_defaults[shape_kind] = saved
        self.entities.append(entity)
        self.created_ids.append(entity.id)
        self.created_labels[entity.id] = summary
        self.result = None
        self.canvas.update_entities(self.entities, preserve_view=True)
        self.canvas.movable_ids = set(self.created_ids)
        self._refresh_layers_dropdown(prefer=entity.layer)
        self._refresh_created_list()
        self._update_status()
        return entity

    def _move_entities(self, ids: List[int], dx: float, dy: float) -> None:
        """Commit một lần kéo hình vẽ tay."""
        movable = set(self.created_ids)
        targets = {entity_id for entity_id in ids if entity_id in movable}
        if not targets:
            return
        self.entities = [
            translate_entities([e], dx, dy)[0] if e.id in targets else e
            for e in self.entities
        ]
        self.result = None
        self.canvas.update_entities(self.entities, preserve_view=True)
        self.canvas.movable_ids = set(self.created_ids)
        if self.show_toolpath.get() and self.operations:
            self.preview_now()
        self._update_status()

    def _refresh_layers_dropdown(self, prefer: Optional[str] = None) -> None:
        layers = sorted({e.layer for e in self.entities})
        self.layer_box["values"] = layers
        if not layers:
            self.layer_var.set("")
        elif self.layer_var.get() not in layers:
            self.layer_var.set(prefer if prefer in layers else layers[0])

    def _refresh_created_list(self) -> None:
        valid = {e.id for e in self.entities}
        self.created_ids = [eid for eid in self.created_ids if eid in valid]
        self.created_count_var.set(f"{len(self.created_ids)} nét")
        self.created_list.delete(0, "end")
        for eid in self.created_ids:
            label = self.created_labels.get(eid, f"Nét #{eid}")
            self.created_list.insert("end", f"#{eid} · {label}")

    def _on_created_list_select(self, _event=None) -> None:
        if self.canvas is None:
            return
        indices = self.created_list.curselection()
        if not indices:
            return
        for idx in indices:
            if 0 <= idx < len(self.created_ids):
                eid = self.created_ids[idx]
                if eid not in self.canvas._selection:
                    self.canvas._selection[eid] = self.current_kind
        self.canvas.refresh_colors()

    def _remove_entities(self, remove_ids: set[int]) -> None:
        if not remove_ids:
            return
        self.entities = [e for e in self.entities if e.id not in remove_ids]
        self.canvas.remove_group_entities(sorted(remove_ids))
        for eid in remove_ids:
            self.operations.pop(eid, None)
            self.created_labels.pop(eid, None)
        self.created_ids = [eid for eid in self.created_ids if eid not in remove_ids]
        self.result = None
        self.canvas.update_entities(self.entities, preserve_view=True)
        self.canvas.movable_ids = set(self.created_ids)
        if not self.show_toolpath.get() or not self.operations:
            self.canvas.clear_preview()
        self._refresh_layers_dropdown()
        self._refresh_created_list()
        self._selection_changed()

    def delete_selected_entities(self) -> None:
        """Xoá các nét đã tạo (hoặc nét đang chọn sau khi xác nhận)."""
        selected_canvas = set(self.canvas.selected_ids()) if self.canvas else set()
        selected_list = {
            self.created_ids[idx]
            for idx in self.created_list.curselection()
            if 0 <= idx < len(self.created_ids)
        }
        target_ids = selected_canvas | selected_list
        if not target_ids:
            messagebox.showinfo(
                "Chưa chọn nét",
                "Hãy chọn nét trên bản vẽ hoặc trong danh sách 'Nét đã tạo' để xoá.",
            )
            return
        created_set = set(self.created_ids)
        non_created = target_ids - created_set
        if non_created:
            only_dxf = target_ids == non_created
            msg = (
                f"Bạn đang chọn {len(non_created)} nét thuộc bản vẽ DXF gốc.\n"
                "Bạn có chắc chắn muốn xoá các nét này khỏi phiên làm việc?"
                if only_dxf
                else f"Trong vùng chọn có {len(non_created)} nét từ DXF gốc và "
                     f"{len(target_ids & created_set)} nét đã tạo.\nXoá tất cả các nét đã chọn?"
            )
            if not messagebox.askyesno("Xác nhận xoá nét", msg):
                target_ids = target_ids & created_set
                if not target_ids:
                    return
        self._remove_entities(target_ids)

    def undo_last_created(self) -> None:
        """Xoá nét vừa tạo gần nhất."""
        if not self.created_ids:
            messagebox.showinfo("Chưa có nét tạo", "Không có nét vẽ tay nào để hoàn tác.")
            return
        self._remove_entities({self.created_ids[-1]})

    def clear_created_entities(self) -> None:
        """Xoá toàn bộ nét đã tạo bằng công cụ vẽ."""
        if not self.created_ids:
            messagebox.showinfo("Trống", "Chưa có nét nào được tạo.")
            return
        if not messagebox.askyesno(
            "Xoá nét đã tạo",
            f"Xoá toàn bộ {len(self.created_ids)} nét bạn đã tạo?",
        ):
            return
        self._remove_entities(set(self.created_ids))

    def _build_controls(self, parent: ttk.Frame) -> None:
        # 1. Kiểu gia công
        op_card = create_card(parent, padding=(10, 8), bg=PALETTE["surface"])
        op_card.pack(fill="x", pady=(0, 8))
        self._section_title(op_card, "KIỂU GIA CÔNG", "cut")

        self.kind_var = tk.StringVar(value="Trên nét (ON)")
        ops_row = ttk.Frame(op_card, style="Surface.TFrame")
        ops_row.pack(fill="x")
        self.kind_buttons = {}
        for index, (text, kind, glyph, color_key) in enumerate(OP_ITEMS):
            style_name = "OpActive.TButton" if kind == self.current_kind else "Op.TButton"
            img = self._icon(glyph, 20, color_key)
            btn = icon_button(
                ops_row, img,
                lambda k=kind: self._set_kind(k),
                OPS_LABELS[kind],
                style=style_name, text=text, compound="top",
            )
            btn.grid(row=index // 3, column=index % 3, sticky="ew", padx=3, pady=3)
            self.kind_buttons[kind] = btn
        for column in range(3):
            ops_row.columnconfigure(column, weight=1)

        desc_box = tk.Frame(
            op_card, bg=PALETTE["panel"],
            highlightthickness=1, highlightbackground=PALETTE["border"],
            padx=8, pady=6,
        )
        desc_box.pack(fill="x", pady=(6, 0))
        ttk.Label(
            desc_box, image=self._icon("info", 14, "accent"),
            background=PALETTE["panel"],
        ).pack(side="left", padx=(0, 6), anchor="n", pady=1)
        ttk.Label(
            desc_box, textvariable=self.kind_desc_var,
            style="Muted.TLabel", justify="left", wraplength=305,
        ).pack(side="left", fill="x", expand=True)

        # 2. Chọn nét & Layer
        sel_card = create_card(parent, padding=(10, 8), bg=PALETTE["surface"])
        sel_card.pack(fill="x", pady=(0, 8))
        self._section_title(sel_card, "CHỌN NÉT & LAYER", "layers", self.sel_count_var)

        layer_row = ttk.Frame(sel_card, style="Surface.TFrame")
        layer_row.pack(fill="x", pady=(0, 6))
        self.layer_var = tk.StringVar()
        self.layer_box = ttk.Combobox(
            layer_row, textvariable=self.layer_var, state="readonly", width=16
        )
        self.layer_box.pack(side="left", fill="x", expand=True, padx=(0, 6))
        icon_button(
            layer_row, self._icon("layers", 16, "accent"), self.select_layer,
            "Chọn tất cả nét thuộc layer đang chọn",
            style="Secondary.TButton", text="Chọn layer", compound="left",
        ).pack(side="right")

        actions = ttk.Frame(sel_card, style="Surface.TFrame")
        actions.pack(fill="x", pady=(0, 6))
        icon_button(
            actions, self._icon("check", 16, "white"), self.apply_op,
            "Gán kiểu gia công cho các nét đang chọn",
            style="Accent.TButton", text="Áp dụng", compound="left",
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))
        icon_button(
            actions, self._icon("clear", 16, "danger"), self.clear_selection,
            "Bỏ chọn tất cả nét vẽ",
            style="Secondary.TButton", text="Bỏ chọn", compound="left",
        ).pack(side="left", fill="x", expand=True, padx=(4, 0))

        for text, var, cmd in (
            ("Hiện toolpath xem trước", self.show_toolpath, self._toggle_toolpath),
            ("Hiện giới hạn vùng làm việc", self.show_limits, self._toggle_limits),
        ):
            tk.Checkbutton(
                sel_card, text=text, variable=var, command=cmd,
                bg=PALETTE["surface"], fg=PALETTE["ink"],
                activebackground=PALETTE["surface"], activeforeground=PALETTE["ink"],
                selectcolor="#ffffff", highlightthickness=0, bd=0, anchor="w",
            ).pack(fill="x", pady=1)

        ttk.Label(
            sel_card,
            text="Chọn kiểu OUT/IN/POCKET rồi click vào hình kín để phay cả hình. "
                 "Chọn ON/CUT rồi click cạnh để tách từng cạnh. Kéo chuột trái để "
                 "chọn khung (Shift+kéo để cộng).",
            style="SurfaceMuted.TLabel", justify="left", wraplength=330,
        ).pack(anchor="w", pady=(6, 0))

        # 2b. Điểm bắt đầu thực tế
        start_card = create_card(parent, padding=(10, 8), bg=PALETTE["surface"])
        start_card.pack(fill="x", pady=(0, 8))
        self._section_title(start_card, "ĐIỂM BẮT ĐẦU THỰC TẾ", "target")

        grid = ttk.Frame(start_card, style="Surface.TFrame")
        grid.pack(fill="x")
        fields = (
            ("X thực tế", "start_x"), ("Y thực tế", "start_y"),
            ("X lập trình", "anchor_x"), ("Y lập trình", "anchor_y"),
        )
        for index, (label, key) in enumerate(fields):
            row, col = divmod(index, 2)
            ttk.Label(grid, text=label, background=PALETTE["surface"]).grid(
                row=row, column=col * 2, sticky="w", pady=3
            )
            ttk.Entry(
                grid, textvariable=self.params_panel.vars[key],
                width=10, justify="right",
            ).grid(row=row, column=col * 2 + 1, sticky="e", padx=(6, 8), pady=3)

        btn_row = ttk.Frame(start_card, style="Surface.TFrame")
        btn_row.pack(fill="x", pady=(6, 0))
        icon_button(
            btn_row, self._icon("target", 15, "white"), self.set_program_start,
            "Lưu điểm đầu thực tế; toàn bộ bản vẽ/NC/mô phỏng dịch theo offset",
            style="Accent.TButton", text="Set điểm bắt đầu", compound="left",
        ).pack(side="left", fill="x", expand=True, padx=(0, 3))
        icon_button(
            btn_row, self._icon("reset", 15, "ink"), self.reset_program_start,
            "Bỏ offset điểm bắt đầu, về toạ độ gốc",
            style="Secondary.TButton", text="Bỏ offset", compound="left",
        ).pack(side="left", fill="x", expand=True, padx=(3, 0))
        icon_button(
            start_card, self._icon("target", 14, "accent"), self.fill_program_start,
            "Điền tự động điểm đầu của toolpath vào ô X/Y lập trình",
            style="Secondary.TButton", text="Lấy từ toolpath", compound="left",
        ).pack(fill="x", pady=(4, 0))
        ttk.Label(
            start_card, textvariable=self.offset_status_var,
            style="SurfaceMuted.TLabel", justify="left", wraplength=330,
        ).pack(anchor="w", pady=(6, 0))
        ttk.Label(
            start_card,
            text="Đo điểm đầu trên phôi, nhập X/Y thực tế rồi Set. Toolpath sẽ bắt đầu "
                 "từ Home đi tới điểm đó và phay theo nét đã lập trình.",
            style="SurfaceMuted.TLabel", justify="left", wraplength=330,
        ).pack(anchor="w", pady=(4, 0))

        # 2c. Vào/ra dao
        lead_card = create_card(parent, padding=(10, 8), bg=PALETTE["surface"])
        lead_card.pack(fill="x", pady=(0, 8))
        self._section_title(lead_card, "VÀO / RA DAO", "cut")

        lead_row = ttk.Frame(lead_card, style="Surface.TFrame")
        lead_row.pack(fill="x")
        for label, key in (
            ("Lead-in", "lead_in"),
            ("Lead-out", "lead_out"),
        ):
            tk.Checkbutton(
                lead_row, text=label,
                variable=self.params_panel.flags[key],
                bg=PALETTE["surface"], fg=PALETTE["ink"],
                activebackground=PALETTE["surface"], selectcolor="#ffffff",
                highlightthickness=0, bd=0, anchor="w",
            ).pack(side="left", padx=(0, 8))

        lead_grid = ttk.Frame(lead_card, style="Surface.TFrame")
        lead_grid.pack(fill="x", pady=(4, 0))
        for col, (label, key) in enumerate((
            ("Dài in", "lead_length"),
            ("Dài out", "lead_out_length"),
        )):
            ttk.Label(lead_grid, text=label,
                      background=PALETTE["surface"]).grid(
                row=0, column=col * 2, sticky="w", padx=(0, 3))
            ttk.Entry(lead_grid, width=6, justify="right",
                      textvariable=self.params_panel.vars[key]).grid(
                row=0, column=col * 2 + 1, sticky="e", padx=(0, 10))

        # 3. Xoay & căn phôi
        rot_card = create_card(parent, padding=(10, 8), bg=PALETTE["surface"])
        rot_card.pack(fill="x")
        self._section_title(rot_card, "XOAY & CĂN PHÔI", "rotate")

        rotate_row = ttk.Frame(rot_card, style="Surface.TFrame")
        rotate_row.pack(fill="x")
        self.rotate_var = tk.StringVar(value="0°")
        ttk.Label(
            rotate_row, text="Góc xoay", background=PALETTE["surface"]
        ).pack(side="left")
        ttk.Combobox(
            rotate_row, textvariable=self.rotate_var,
            values=["0°", "90°"], state="readonly", width=7,
        ).pack(side="left", padx=(8, 0))
        icon_button(
            rotate_row, self._icon("rotate", 16, "accent"), self.apply_rotation,
            "Xoay bản vẽ và tự động căn tâm vào khung làm việc",
            style="Secondary.TButton", text="Áp dụng", compound="left",
        ).pack(side="right")

        self.rotate_hint = tk.StringVar(value="")
        ttk.Label(
            rot_card, textvariable=self.rotate_hint, style="SurfaceMuted.TLabel",
            justify="left", wraplength=330,
        ).pack(anchor="w", pady=(6, 0))

    def _refresh_kind_buttons(self) -> None:
        for kind, btn in self.kind_buttons.items():
            btn.configure(style="OpActive.TButton" if kind == self.current_kind else "Op.TButton")
        self.kind_desc_var.set(OPS_LABELS.get(self.current_kind, ""))

    def _toggle_toolpath_button(self) -> None:
        self.show_toolpath.set(not self.show_toolpath.get())
        self._toggle_toolpath()

    def _program_start_point(self, ignore_offset: bool = True):
        """Điểm đầu lập trình hiện tại từ toolpath (trước offset)."""
        try:
            params = self.params_panel.collect()
        except ValueError:
            return None
        if ignore_offset:
            params.use_start_offset = False
        result = generate(
            self.entities, self.operations, params,
            entity_offsets=self.canvas.group_offsets(),
        )
        if not result.plan.passes:
            return None
        return result.plan.passes[0].ring[0]

    def _anchor_from_start(self, start: tuple[float, float]) -> Optional[tuple[float, float]]:
        """Tìm điểm gốc trên toolpath tương ứng với START thực tế."""
        try:
            params = self.params_panel.collect()
        except ValueError:
            return None
        params.use_start_offset = False
        result = generate(
            self.entities, self.operations, params,
            entity_offsets=self.canvas.group_offsets(),
        )
        if not result.plan.passes:
            return None
        dx, dy = self.canvas.display_offset
        target = (start[0] - dx, start[1] - dy)
        return nearest_point_on_plan(result.plan, target)

    def _apply_start_offset(self) -> None:
        if not self.entities or not self.operations:
            return
        try:
            params = self.params_panel.collect()
        except ValueError:
            return
        if params.use_start_offset:
            self.params_panel.flags["use_anchor"].set(False)
            dx = params.start_x - params.anchor_x
            dy = params.start_y - params.anchor_y
            self.canvas.set_display_offset(dx, dy)
            self.canvas.set_start_point(params.start_x, params.start_y)
            self.offset_status_var.set(
                f"START X {params.start_x:.2f} mm · Y {params.start_y:.2f} mm "
                f"(offset {dx:+.2f}, {dy:+.2f})"
            )
        else:
            self.canvas.set_display_offset(0.0, 0.0)
            self.canvas.set_start_point(None, None)
            self.offset_status_var.set("Chưa set điểm đầu thực tế")
        if self.show_toolpath.get():
            self.preview_now()

    def _on_start_point_moved(self, x: float, y: float) -> None:
        """Kéo marker START: cập nhật anchor/offset/NC realtime."""
        self.params_panel.vars["start_x"].set(f"{x:.3f}")
        self.params_panel.vars["start_y"].set(f"{y:.3f}")
        anchor = self._anchor_from_start((x, y))
        if anchor is None:
            return
        self.params_panel.vars["anchor_x"].set(f"{anchor[0]:.3f}")
        self.params_panel.vars["anchor_y"].set(f"{anchor[1]:.3f}")
        self.params_panel.flags["use_start_offset"].set(True)
        try:
            params = self.params_panel.collect()
        except ValueError:
            return
        dx = params.start_x - params.anchor_x
        dy = params.start_y - params.anchor_y
        self.canvas.set_display_offset(dx, dy)
        self.canvas.set_start_point(x, y)
        self.offset_status_var.set(
            f"START X {params.start_x:.2f} mm · Y {params.start_y:.2f} mm "
            f"(offset {dx:+.2f}, {dy:+.2f})"
        )
        self.result = None
        self.preview_now()
        self._update_status()

    def set_program_start(self) -> None:
        """Lưu START thực tế; tính anchor trên nét gốc và dịch cả bản vẽ/NC."""
        try:
            params_before = self.params_panel.collect()
        except ValueError as exc:
            messagebox.showerror("Lỗi thông số", str(exc))
            return
        if not self.entities or not self.operations:
            messagebox.showinfo("Chưa có toolpath", "Hãy chọn nét cần phay trước.")
            return
        start = (params_before.start_x, params_before.start_y)
        anchor = self._anchor_from_start(start)
        if anchor is None:
            messagebox.showinfo("Chưa có toolpath", "Hãy chọn nét cần phay trước.")
            return
        self.params_panel.vars["anchor_x"].set(f"{anchor[0]:.3f}")
        self.params_panel.vars["anchor_y"].set(f"{anchor[1]:.3f}")
        self.params_panel.flags["use_start_offset"].set(True)
        params = self.params_panel.collect()
        dx = params.start_x - params.anchor_x
        dy = params.start_y - params.anchor_y
        self.result = None
        self.canvas.set_display_offset(dx, dy)
        self.canvas.set_start_point(params.start_x, params.start_y)
        self.offset_status_var.set(
            f"START X {params.start_x:.2f} mm · Y {params.start_y:.2f} mm "
            f"(offset {dx:+.2f}, {dy:+.2f})"
        )
        self.preview_now()
        self._update_status()
        messagebox.showinfo(
            "Đã set điểm bắt đầu",
            f"Toàn bộ bản vẽ và chương trình đã dịch X {dx:+.2f}, Y {dy:+.2f} mm.\n"
            f"Mô phỏng chạy từ Home tới ({params.start_x:.2f}, {params.start_y:.2f}).",
        )

    def fill_program_start(self) -> None:
        point = self._program_start_point()
        if point is None:
            messagebox.showinfo("Chưa có toolpath", "Hãy chọn nét cần phay trước.")
            return
        self.params_panel.vars["anchor_x"].set(f"{point[0]:.3f}")
        self.params_panel.vars["anchor_y"].set(f"{point[1]:.3f}")
        self.params_panel.vars["start_x"].set(f"{point[0]:.3f}")
        self.params_panel.vars["start_y"].set(f"{point[1]:.3f}")

    def reset_program_start(self) -> None:
        self.params_panel.flags["use_start_offset"].set(False)
        self.canvas.set_display_offset(0.0, 0.0)
        self.canvas.set_start_point(None, None)
        self.offset_status_var.set("Chưa set điểm đầu thực tế")
        self.result = None
        self.preview_now()
        self._update_status()

    def apply_rotation(self) -> None:
        """Xoay entities trong bộ nhớ 0°/90° rồi căn vào khung làm việc."""
        if not self.entities:
            messagebox.showinfo("Chưa có bản vẽ", "Hãy mở bản vẽ DXF trước.")
            return
        angle = 90 if "90" in self.rotate_var.get() else 0
        anchor_was_on = bool(self.params_panel.flags["use_anchor"].get())
        self.entities = center_entities_in_work_area(
            rotate_entities(self.entities, angle)
        )
        self.params_panel.vars["translate_x"].set("0")
        self.params_panel.vars["translate_y"].set("0")
        self.params_panel._manual.discard("translate_x")
        self.params_panel._manual.discard("translate_y")
        self.params_panel.flags["use_start_offset"].set(False)
        self.params_panel.flags["use_anchor"].set(False)
        self.canvas.set_start_point(None, None)
        self.offset_status_var.set("Chưa set điểm đầu thực tế")
        self.result = None
        self.canvas.clear_groups()
        self.canvas.set_entities(self.entities)
        for entity_id, kind in self.operations.items():
            if any(entity.id == entity_id for entity in self.entities):
                self.canvas._selection[entity_id] = kind
        self.canvas.refresh_colors()
        self.canvas._auto_scale()
        if anchor_was_on:
            bbox = self._anchor_bbox()
            if bbox is not None:
                dx, dy = anchor_offset(bbox)
                self._apply_anchor_offset(dx, dy)
                self._update_anchor_status(snapped=True, distance=0.0)
        self._params_changed()
        self._update_status()
        if self.show_toolpath.get():
            self.preview_now()
        x0, y0, x1, y1 = work_area_bounds()
        self.rotate_hint.set(
            f"Đã xoay {angle}°, căn tâm vào khung làm việc "
            f"(X[{x0:g},{x1:g}] Y[{y0:g},{y1:g}])."
        )

    def _set_kind(self, kind: str) -> None:
        label = next((k for k, v in OPS.items() if v == kind), "Cắt ngoài (OUT)")
        self.kind_var.set(label)
        self._kind_changed()

    # ----------------------------------------------------------------- params

    def _params_changed(self) -> None:
        try:
            self.params = self.params_panel.collect()
        except ValueError:
            return
        canvas = getattr(self, "canvas", None)
        if canvas is not None and canvas.entities:
            self._update_status()

    def _kind_changed(self) -> None:
        self.current_kind = OPS.get(self.kind_var.get(), "ON")
        if self.canvas is not None:
            self.canvas.current_op = self.current_kind
        self._refresh_kind_buttons()

    # ----------------------------------------------------------------- drawing

    def open_dxf(self) -> None:
        filename = filedialog.askopenfilename(
            title="Mở bản vẽ",
            filetypes=[("Bản vẽ", "*.dxf *.dwg"), ("DXF", "*.dxf"), ("DWG", "*.dwg")],
        )
        if not filename:
            return
        try:
            params = self.params_panel.collect()
        except ValueError as exc:
            messagebox.showerror("Lỗi thông số", str(exc))
            return
        try:
            loaded = load_drawing(
                filename,
                flatten_tol=params.flatten_tol,
                join_tol=params.join_tol,
                translate=(params.translate_x, params.translate_y),
            )
        except Exception as exc:  # noqa: BLE001
            LOGGER.exception("Không đọc được bản vẽ %s", filename)
            messagebox.showerror("Không mở được bản vẽ", str(exc))
            return
        self.entities = center_entities_in_work_area(loaded.entities)
        self.params_panel.vars["translate_x"].set("0")
        self.params_panel.vars["translate_y"].set("0")
        self.params_panel._manual.discard("translate_x")
        self.params_panel._manual.discard("translate_y")
        self.operations = {}
        self.created_ids = []
        self.created_labels = {}
        self.source_path = filename
        self.result = None
        anchor_was_on = bool(self.params_panel.flags["use_anchor"].get())
        self.cancel_canvas_mode()
        self.canvas.clear_groups()
        self.canvas.set_entities(self.entities)
        self.canvas.current_op = self.current_kind
        self.canvas.show_toolpath = self.show_toolpath.get()
        self.canvas.movable_ids = set(self.created_ids)
        self.params_panel.flags["use_start_offset"].set(False)
        self.params_panel.flags["use_anchor"].set(False)
        self.canvas.set_display_offset(0.0, 0.0)
        self.canvas.set_start_point(None, None)
        self.offset_status_var.set("Chưa set điểm đầu thực tế")
        if anchor_was_on:
            bbox = self._anchor_bbox()
            if bbox is not None:
                dx, dy = anchor_offset(bbox)
                self._apply_anchor_offset(dx, dy)
                self._update_anchor_status(snapped=True, distance=0.0)
        self._refresh_layers_dropdown(prefer=self.entities[0].layer if self.entities else None)
        self._refresh_created_list()
        self.root.title(f"Master Router - {Path(filename).name}")
        self._update_status()
        suggested = suggest_rotation(self.entities, params.tool_dia)
        x0, y0, x1, y1 = work_area_bounds()
        self.rotate_hint.set(
            f"Gợi ý: {suggested}° vừa khung làm việc nhất "
            f"(X[{x0:g},{x1:g}] Y[{y0:g},{y1:g}])."
        )
        if loaded.warnings:
            messagebox.showwarning("Cảnh báo đọc bản vẽ", "\n".join(loaded.warnings))

    def _selection_changed(self) -> None:
        self.operations = {
            entity_id: Operation(entity_id, kind)
            for entity_id, kind in self.canvas.selection_map().items()
        }
        self._update_status()

    def _on_pick_segment(self, entity_id: int, segment_index: int) -> None:
        """Click một cạnh: tách hình gộp rồi chọn đúng cạnh đó để phay."""
        entity = next((e for e in self.entities if e.id == entity_id), None)
        if entity is None:
            return
        if not self.current_kind:
            return
        needs_explode = (
            self.current_kind not in ("OUT", "IN", "POCKET")
            and len(entity.points) > 2
            and not entity.is_circle
            and entity.source_type != "ARC"
        )
        if needs_explode:
            segments = explode_entity(entity, next_entity_id(self.entities))
            if not segments:
                return
            start = entity.points[segment_index]
            end = entity.points[segment_index + 1]
            target = next(
                (s for s in segments if s.points[0] == start and s.points[1] == end),
                segments[0],
            )
            rebuilt: List[Entity] = []
            for item in self.entities:
                if item.id == entity_id:
                    rebuilt.extend(segments)
                else:
                    rebuilt.append(item)
            self.entities = rebuilt
            self.canvas.replace_group_entity(
                entity_id, [segment.id for segment in segments]
            )
            self.operations.pop(entity_id, None)
            if entity_id in self.created_ids:
                index = self.created_ids.index(entity_id)
                self.created_ids.pop(index)
                self.created_labels.pop(entity_id, None)
                for segment in segments:
                    self.created_ids.insert(index, segment.id)
                    self.created_labels[segment.id] = f"Cạnh #{segment.id}"
            target_id = target.id
            self.result = None
            self.canvas.update_entities(self.entities, preserve_view=True)
            self.canvas.movable_ids = set(self.created_ids)
            self._refresh_created_list()
            self._selection_changed()
        else:
            target_id = entity_id
        selected = self.canvas.selection_map()
        if target_id != entity_id:
            selected.pop(entity_id, None)
        toggle_selected(selected, target_id, self.current_kind)
        self.canvas._selection = selected
        self.canvas.refresh_colors()
        self._selection_changed()
        self._update_status()

    def apply_op(self) -> None:
        if not self.entities:
            messagebox.showinfo("Chưa có bản vẽ", "Hãy mở bản vẽ DXF trước.")
            return
        kind = OPS.get(self.kind_var.get(), "ON")
        changed = self.canvas.apply_op_to_selected(kind)
        if not changed:
            messagebox.showinfo("Chưa chọn nét",
                                "Hãy click chọn ít nhất một nét vẽ.")
            return
        self._selection_changed()
        self.current_kind = kind
        self.canvas.current_op = kind
        self._refresh_kind_buttons()
        self._update_status()

    def select_layer(self) -> None:
        layer = self.layer_var.get()
        if not layer:
            return
        kind = OPS.get(self.kind_var.get(), "ON")
        changed = self.canvas.select_layer(layer, kind)
        self._selection_changed()
        self._update_status()
        if not changed:
            messagebox.showinfo("Layer", f"Layer '{layer}' không có nét nào.")

    def clear_selection(self) -> None:
        self.canvas.clear_selection()
        self.operations = {}
        self._update_status()

    # ----------------------------------------------------------------- toolpath

    def _update_status(self) -> None:
        selected = len(self.operations)
        total = len(self.entities)
        self.sel_count_var.set(f"{selected}/{total} nét" if total else "0 nét")
        if self.source_path:
            name = Path(self.source_path).name
            self.header_status_var.set(f"{name} · {selected}/{total} nét")
        elif total:
            self.header_status_var.set(f"Bản vẽ · {selected}/{total} nét")
        else:
            self.header_status_var.set("Chưa mở bản vẽ")

    def _toggle_limits(self) -> None:
        self.canvas.set_limits_visible(self.show_limits.get())

    def _toolpath_bounds_for_panel(self):
        """Bbox XY của toolpath hiện tại (dùng để căn tâm theo NC mẫu)."""
        result = getattr(self, "result", None)
        if result is None or not result.ok:
            return None
        pts = [p for pas in result.plan.passes for p in pas.ring]
        if not pts:
            return None
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return min(xs), min(ys), 0.0, max(xs), max(ys), 0.0

    def _build_plan(self) -> Optional[ToolpathPlan]:
        if not self.entities or not self.operations:
            return None
        try:
            params = self.params_panel.collect()
        except ValueError as exc:
            messagebox.showerror("Lỗi thông số", str(exc))
            return None
        self.params = params
        result = generate(
            self.entities, self.operations, params,
            entity_offsets=self.canvas.group_offsets(),
        )
        self.result = result
        warnings = result.warnings
        if params.machine_x > 0 or params.machine_y > 0:
            b = result.plan.bounds()
            if b:
                width, height = b[2] - b[0] + params.tool_dia, b[3] - b[1] + params.tool_dia
                if params.machine_x > 0 and width > params.machine_x:
                    warnings.append(
                        f"Chi tiết rộng {width:.1f} mm vượt hành trình X "
                        f"{params.machine_x:.0f} mm."
                    )
                if params.machine_y > 0 and height > params.machine_y:
                    warnings.append(
                        f"Chi tiết cao {height:.1f} mm vượt hành trình Y "
                        f"{params.machine_y:.0f} mm."
                    )
        points = [p for pas in result.plan.passes for p in pas.ring]
        if points:
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            soft = get_work_limits().violations_xy((
                min(xs), min(ys), 0.0, max(xs), max(ys), 0.0,
            ))
            if soft:
                limits = get_work_limits()
                warnings.append(
                    f"Toolpath vượt vùng làm việc (X {limits.x_min:g}..{limits.x_max:g}, "
                    f"Y {limits.y_min:g}..{limits.y_max:g}): " + "; ".join(soft)
                )
        if params.use_anchor:
            anchor = get_anchor()
            if not (
                get_work_limits().x_min - 1e-6 <= anchor.x <= get_work_limits().x_max + 1e-6
                and get_work_limits().y_min - 1e-6 <= anchor.y <= get_work_limits().y_max + 1e-6
            ):
                warnings.append(
                    f"Điểm cố định G ({anchor.x:g}, {anchor.y:g}) nằm ngoài khung làm việc."
                )
            bbox = self._anchor_bbox()
            if bbox is not None:
                dx, dy = params.translate_x, params.translate_y
                shifted = (bbox[0] + dx, bbox[1] + dy, bbox[2] + dx, bbox[3] + dy)
                corner = bbox_corner(shifted, anchor.corner)
                dist = math.hypot(corner[0] - anchor.x, corner[1] - anchor.y)
                if dist > anchor.snap_tol:
                    warnings.append(
                        f"Góc bao ({anchor.corner}) chưa khớp điểm G: lệch {dist:.2f} mm."
                    )
        if warnings:
            unique_warnings = list(dict.fromkeys(warnings))
            messagebox.showwarning("Cảnh báo", "\n".join(unique_warnings))
        self._update_status()
        return result.plan

    def _toggle_toolpath(self) -> None:
        visible = self.show_toolpath.get()
        if self.toolpath_btn is not None:
            self.toolpath_btn.configure(
                style="ToggleOn.TButton" if visible else "Toolbar.TButton",
                image=self._icon("toolpath", 18, "accent" if visible else "muted"),
            )
        self.canvas.set_toolpath_visible(visible)
        if visible:
            self.preview_now()
        else:
            self.canvas.clear_preview()

    def preview_now(self) -> None:
        if not self.canvas.show_toolpath:
            return
        if not self.entities or not self.operations:
            return
        try:
            params = self.params_panel.collect()
        except ValueError:
            return
        result = generate(
            self.entities, self.operations, params,
            entity_offsets=self.canvas.group_offsets(),
        )
        self.result = result
        self.canvas.set_toolpath_visible(True)
        self.canvas.clear_preview()
        self.canvas.preview_toolpath(
            [p.ring for p in result.plan.passes], color="#111111", style="-"
        )
        rapids: List[List[tuple]] = []
        hx, hy, _ = get_home()
        position = (hx, hy)
        for pass_ in result.plan.passes:
            start = pass_.ring[0]
            rapids.append([position, start])
            position = pass_.ring[-1]
        self.canvas.preview_toolpath(rapids, color="#94a3b8", style="--")

    # ----------------------------------------------------------------- export / project

    def export_nc(self) -> None:
        if not self.entities:
            messagebox.showinfo("Chưa có bản vẽ", "Hãy mở bản vẽ DXF trước.")
            return
        if not self.operations:
            messagebox.showwarning("Chưa chọn nét",
                                   "Hãy chọn ít nhất một nét và gán kiểu gia công.")
            return
        plan = self._build_plan()
        if plan is None or not plan.passes:
            messagebox.showerror("Không xuất được",
                                 "Không có đường chạy dao nào được tạo.")
            return
        answer = messagebox.askyesno(
            "Kiểm tra an toàn",
            "Đã dò Z=0 ở mặt phôi chưa?\nĐã chạy thử không phôi chưa?\n\n"
            "Chỉ tiếp tục khi cả hai câu trả lời là Có.",
        )
        if not answer:
            return
        filename = filedialog.asksaveasfilename(
            title="Lưu G-code",
            defaultextension=".nc",
            filetypes=[("G-code Mach3", "*.nc"), ("Tap", "*.tap"), ("Text", "*.txt")],
        )
        if not filename:
            return
        try:
            write_program(self.result.text, filename, crlf=self.params.crlf)
        except OSError as exc:
            messagebox.showerror("Lỗi ghi file", str(exc))
            return
        self._update_status()
        summary = (
            f"Đã lưu:\n{filename}\n\n"
            f"Đường cắt: {self.result.cut_length:.1f} mm\n"
            f"Thời gian ước tính: {self.result.estimated_time:.2f} phút\n\n"
            "Z=0 là mặt trên phôi. Hãy dò Z lại trên máy trước khi chạy."
        )
        if messagebox.askyesno("Hoàn tất", summary + "\n\nMở mô phỏng 3D?"):
            self._simulate_text(self.result.text)

    def save_project(self) -> None:
        if not self.entities:
            messagebox.showinfo("Chưa có bản vẽ", "Hãy mở bản vẽ DXF trước.")
            return
        try:
            params = self.params_panel.collect()
        except ValueError as exc:
            messagebox.showerror("Lỗi thông số", str(exc))
            return
        filename = filedialog.asksaveasfilename(
            title="Lưu dự án",
            defaultextension=".mrc",
            filetypes=[("Dự án Master Router", "*.mrc")],
        )
        if not filename:
            return
        self._selection_changed()
        project = Project(
            source_path=self.source_path,
            entities=self.entities,
            operations={str(k): v for k, v in self.operations.items()},
            params=params,
            rotate_angle=90 if "90" in self.rotate_var.get() else 0,
            current_kind=self.current_kind,
            created_ids=list(self.created_ids),
            created_labels={str(k): v for k, v in self.created_labels.items()},
            show_toolpath=self.show_toolpath.get(),
            show_limits=self.show_limits.get(),
            groups=[
                Group(
                    ids=[int(i) for i in group.ids],
                    offset_x=float(group.offset_x),
                    offset_y=float(group.offset_y),
                )
                for group in self.canvas.groups
                if group.ids
            ],
        )
        try:
            save_project(filename, project)
        except OSError as exc:
            messagebox.showerror("Lỗi", f"Không lưu được dự án:\n{exc}")
            return
        messagebox.showinfo("Đã lưu", filename)

    def open_project(self) -> None:
        filename = filedialog.askopenfilename(
            title="Mở dự án",
            filetypes=[("Dự án Master Router", "*.mrc"), ("Tất cả", "*.*")],
        )
        if not filename:
            return
        try:
            project = open_project(filename)
        except ValueError as exc:
            messagebox.showerror("Lỗi", str(exc))
            return
        self.entities = project.entities
        restored_operations = {
            int(k): v for k, v in project.operations.items()
            if int(k) in {e.id for e in self.entities}
        }
        self.operations = dict(restored_operations)
        valid_ids = {e.id for e in self.entities}
        self.operations = {k: v for k, v in self.operations.items() if k in valid_ids}
        self.created_ids = [int(i) for i in project.created_ids if int(i) in valid_ids]
        self.created_labels = {
            int(k): v for k, v in project.created_labels.items() if int(k) in valid_ids
        }
        self.source_path = project.source_path
        self.cancel_canvas_mode()
        self.params_panel.apply(project.params)
        self.params = project.params
        self.canvas.set_entities(self.entities)
        self.canvas.current_op = self.current_kind
        self.canvas.set_operations(restored_operations)
        self.canvas.movable_ids = set(self.created_ids)
        self.operations = dict(restored_operations)

        self.current_kind = (
            project.current_kind if project.current_kind in OPS.values() else "ON"
        )
        self.kind_var.set(next(
            (label for label, kind in OPS.items() if kind == self.current_kind),
            "Trên nét (ON)",
        ))
        self.canvas.current_op = self.current_kind
        self._refresh_kind_buttons()
        self.rotate_var.set(f"{project.rotate_angle}°")

        self.show_toolpath.set(bool(project.show_toolpath))
        self.show_limits.set(bool(project.show_limits))
        self.canvas.show_toolpath = self.show_toolpath.get()
        self.canvas.show_limits = self.show_limits.get()
        self._toggle_toolpath()
        self._toggle_limits()
        self.canvas.set_groups(project.groups)
        if self.clear_group_btn is not None:
            self.clear_group_btn.configure(
                state="normal" if self.canvas.active_group_obj() else "disabled"
            )
        if project.groups:
            last = len(project.groups) - 1
            self.canvas.set_active_group(last)
            group = self.canvas.active_group_obj()
            if group is not None:
                self.anchor_status_var.set(
                    f"Đã nạp {len(project.groups)} nhóm · "
                    f"nhóm {last + 1}: {len(group.ids)} hình, "
                    f"Δ ({group.offset_x:+.2f}, {group.offset_y:+.2f})"
                )
        if project.params.use_anchor:
            self.canvas.set_display_offset(
                project.params.translate_x, project.params.translate_y
            )
            bbox = self._anchor_bbox()
            if bbox is not None:
                corner = bbox_corner(
                    (
                        bbox[0] + project.params.translate_x,
                        bbox[1] + project.params.translate_y,
                        bbox[2] + project.params.translate_x,
                        bbox[3] + project.params.translate_y,
                    ),
                    get_anchor().corner,
                )
                anchor = get_anchor()
                dist = math.hypot(corner[0] - anchor.x, corner[1] - anchor.y)
                self._update_anchor_status(
                    snapped=dist <= anchor.snap_tol, distance=dist
                )
        else:
            self._apply_start_offset()

        self._refresh_layers_dropdown(prefer=self.entities[0].layer if self.entities else None)
        self._refresh_created_list()
        self._selection_changed()
        self.root.title(f"Master Router - {Path(filename).name}")
        self._update_status()

    # ----------------------------------------------------------------- simulation

    def simulate_current(self) -> None:
        if not self.operations:
            messagebox.showwarning("Chưa chọn nét", "Hãy chọn nét và gán kiểu gia công.")
            return
        plan = self._build_plan()
        if plan is None or not plan.passes:
            return
        self._simulate_text(self.result.text)

    def simulate_file(self) -> None:
        filename = filedialog.askopenfilename(
            title="Mô phỏng file G-code",
            filetypes=[("G-code", "*.nc *.tap *.txt"), ("Tất cả", "*.*")],
        )
        if not filename:
            return
        try:
            text = Path(filename).read_text(encoding="utf-8", errors="replace")
            program = parse_text(text)
        except Exception as exc:  # noqa: BLE001
            LOGGER.exception("Không đọc được G-code %s", filename)
            messagebox.showerror("Lỗi", f"Không đọc được file G-code:\n{exc}")
            return
        if not program.moves:
            messagebox.showerror("Lỗi", "File không có chuyển động nào.")
            return
        try:
            params = self.params_panel.collect()
        except ValueError as exc:
            messagebox.showerror("Lỗi thông số", str(exc))
            return
        Sim3DWindow(
            self.root, program, params, text=text,
            entities=self._display_entities(params),
        )

    def _display_entities(self, params) -> list[Entity]:
        """Entities đã dịch theo offset toàn cục và offset từng nhóm."""
        if params.use_anchor:
            dx, dy = float(params.translate_x), float(params.translate_y)
        else:
            dx, dy = self.canvas.display_offset
        offsets = self.canvas.group_offsets()
        result: List[Entity] = []
        for entity in self.entities:
            gx, gy = offsets.get(entity.id, (0.0, 0.0))
            tx, ty = dx + gx, dy + gy
            result.append(
                translate_entities([entity], tx, ty)[0]
                if abs(tx) > 1e-12 or abs(ty) > 1e-12 else entity
            )
        return result

    def _simulate_text(self, text: str) -> None:
        if not text:
            messagebox.showwarning("Chưa có G-code", "Hãy xuất hoặc tạo G-code trước.")
            return
        program = parse_text(text)
        if not program.moves:
            messagebox.showerror("Lỗi", "Chương trình không có chuyển động.")
            return
        try:
            params = self.params_panel.collect()
        except ValueError as exc:
            messagebox.showerror("Lỗi thông số", str(exc))
            return
        Sim3DWindow(
            self.root, program, params, text=text,
            entities=self._display_entities(params),
        )

    # ----------------------------------------------------------------- help

    def show_settings(self) -> None:
        """Mở dialog cài đặt HOME/khu vực làm việc và áp dụng ngay."""
        values = ask_settings(self.root, current_settings())
        if values is None:
            return
        save_settings(values)
        apply_settings(values)
        if self.canvas is not None:
            self.canvas.apply_work_limits()
            self.canvas.set_anchor()
        if self.params_panel.flags["use_anchor"].get() and self.entities:
            bbox = self._anchor_bbox()
            if bbox is not None:
                dx, dy = anchor_offset(bbox)
                self._apply_anchor_offset(dx, dy)
                self._update_anchor_status(snapped=True, distance=0.0)
        self.result = None
        if self.show_toolpath.get() and self.entities and self.operations:
            self.preview_now()
        self._update_status()
        messagebox.showinfo(
            "Đã áp dụng",
            "Cài đặt đã được lưu. Mô phỏng sẽ bắt đầu tại toạ độ HOME mới.",
        )

    def show_help(self) -> None:
        dialog = tk.Toplevel(self.root)
        dialog.title("Giả định & an toàn")
        dialog.resizable(False, False)
        dialog.configure(bg=PALETTE["bg"])
        dialog.transient(self.root)
        dialog.grab_set()

        card = create_card(dialog, padding=18)
        card.pack(fill="both", expand=True, padx=14, pady=14)

        head = ttk.Frame(card, style="Card.TFrame")
        head.pack(fill="x", pady=(0, 10))
        ttk.Label(
            head, image=self._icon("warning", 22, "warning"),
            background=PALETTE["panel"],
        ).pack(side="left", padx=(0, 8))
        ttk.Label(head, text="Giả định & Quy tắc an toàn", style="Header.TLabel").pack(side="left")

        rules = [
            "Z=0 luôn là mặt trên phôi.",
            "Luôn dò Z và chạy thử không phôi trước khi cắt thật.",
            "Mô phỏng 3D là 2.5D (dao phẳng), bỏ qua gia tốc máy.",
            "Nét hở chọn OUT/IN/POCKET sẽ tự chuyển thành ON.",
            "File .nc dùng CRLF, định dạng Mastercam/Mach3.",
            f"Preset vật liệu: {', '.join(sorted(load_presets()))}.",
        ]
        for rule in rules:
            row = ttk.Frame(card, style="Card.TFrame")
            row.pack(fill="x", pady=3)
            ttk.Label(
                row, image=self._icon("check", 14, "success"),
                background=PALETTE["panel"],
            ).pack(side="left", padx=(0, 8), anchor="n", pady=2)
            ttk.Label(row, text=rule, wraplength=380, justify="left").pack(side="left", fill="x")

        icon_button(
            card, self._icon("close", 15, "ink"), dialog.destroy, "Đóng",
            style="Secondary.TButton", text="Đóng", compound="left",
        ).pack(pady=(14, 0))

        dialog.update_idletasks()
        x = self.root.winfo_x() + (self.root.winfo_width() - dialog.winfo_width()) // 2
        y = self.root.winfo_y() + (self.root.winfo_height() - dialog.winfo_height()) // 2
        dialog.geometry(f"+{x}+{y}")

    def show_about(self) -> None:
        """Hộp thông tin chương trình và liên hệ tác giả."""
        about = tk.Toplevel(self.root)
        about.title("Giới thiệu chương trình")
        about.resizable(False, False)
        about.configure(bg=PALETTE["bg"])
        about.transient(self.root)
        about.grab_set()

        from ui.logo import photo_image

        card = create_card(about, padding=20)
        card.pack(fill="both", expand=True, padx=14, pady=14)
        logo = photo_image(card, 56)
        if logo is not None:
            logo_label = ttk.Label(card, image=logo, background=PALETTE["panel"])
            logo_label.image = logo
            logo_label.pack(anchor="center", pady=(0, 6))

        ttk.Label(
            card, text="Master Router", style="Header.TLabel",
            foreground=PALETTE["accent"],
        ).pack(anchor="center")
        ttk.Label(
            card, text="CAM Desktop · DXF/DWG → G-code Mach3",
            style="Muted.TLabel",
        ).pack(anchor="center", pady=(0, 12))

        info_box = create_card(card, padding=(12, 8), bg=PALETTE["surface"])
        info_box.pack(fill="x")
        rows = [
            ("Tên chương trình", "Master Router"),
            ("Mô tả", "Phần mềm CAM desktop chuyển bản vẽ DXF/DWG thành G-code Mach3, "
                      "có xem trước toolpath và mô phỏng 3D/2D."),
            ("Tác giả", "Nguyễn Hải Đăng"),
            ("SĐT", "0908799042"),
            ("Email", "haidang34821@gmail.com"),
        ]
        for idx, (label, value) in enumerate(rows):
            if idx > 0:
                tk.Frame(info_box, bg=PALETTE["border"], height=1).pack(fill="x", pady=4)
            row = ttk.Frame(info_box, style="Surface.TFrame")
            row.pack(fill="x", pady=2)
            ttk.Label(
                row, text=label, width=16, anchor="w",
                style="SurfaceMuted.TLabel", font=FONT_BOLD,
            ).pack(side="left", anchor="n")
            ttk.Label(
                row, text=value, wraplength=340,
                justify="left", background=PALETTE["surface"],
            ).pack(side="left", fill="x", expand=True)

        icon_button(
            card, self._icon("close", 15, "ink"), about.destroy, "Đóng",
            style="Secondary.TButton", text="Đóng", compound="left",
        ).pack(pady=(14, 0))

        about.update_idletasks()
        x = self.root.winfo_x() + (self.root.winfo_width() - about.winfo_width()) // 2
        y = self.root.winfo_y() + (self.root.winfo_height() - about.winfo_height()) // 2
        about.geometry(f"+{x}+{y}")
