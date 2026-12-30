"""Bảng nhập thông số cắt theo nhóm trực quan, hỗ trợ cuộn và preset vật liệu."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Callable, Dict, List, Tuple

from core.coordinates import center_offset, nc_bounds
from core.models import Params
from core.presets import load_presets, save_presets
from ui.icons import icon
from ui.theme import FONT_BADGE, FONT_SMALL, PALETTE, _tooltip, create_card, icon_button

INTEGER_KEYS = {"spindle_rpm", "tool_number", "tab_count"}
TEXT_KEYS = {"program_name", "material"}

# Các nhóm thông số nhanh xuất hiện trực tiếp trong G-code.
QUICK_GROUPS: List[Tuple[str, str, List[Tuple[str, str, str, float | str, str]]]] = [
    (
        "CHƯƠNG TRÌNH & DAO",
        "cut",
        [
            ("Tên O0000(...)", "program_name", "text", "DXF2NC", ""),
            ("Vật liệu", "material", "text", "", ""),
            ("Số dao T", "tool_number", "int", 2, ""),
            ("Ø dao", "tool_dia", "float", 5.0, "mm"),
            ("Tốc độ trục S", "spindle_rpm", "int", 3500, "v/ph"),
        ],
    ),
    (
        "ĐỘ SÂU & AN TOÀN Z",
        "layers",
        [
            ("Z lùi dao (G43)", "safe_z", "float", 10.0, "mm"),
            ("Z tiếp cận", "clear_z", "float", 0.5, "mm"),
            ("Tổng sâu Z+", "total_depth", "float", 1.2, "mm"),
            ("Bước xuống / lượt", "step_down", "float", 1.2, "mm"),
        ],
    ),
    (
        "TỐC ĐỘ TIẾN DAO",
        "bolt",
        [
            ("F cắt", "feed", "float", 500.0, "mm/ph"),
            ("F đâm Z", "plunge_feed", "float", 400.0, "mm/ph"),
        ],
    ),
]

ADVANCED_NUMERIC: List[Tuple[str, str, str]] = [
    ("Bước ngang pocket", "stepover", "mm"),
    ("Chiều dày phôi", "stock_thickness", "mm"),
    ("Bàn máy X (0=tắt)", "machine_x", "mm"),
    ("Bàn máy Y (0=tắt)", "machine_y", "mm"),
    ("Dịch gốc X", "translate_x", "mm"),
    ("Dịch gốc Y", "translate_y", "mm"),
    ("Điểm đầu thực X", "start_x", "mm"),
    ("Điểm đầu thực Y", "start_y", "mm"),
    ("Điểm đầu lập trình X", "anchor_x", "mm"),
    ("Điểm đầu lập trình Y", "anchor_y", "mm"),
    ("Góc ramp", "ramp_angle", "độ"),
    ("Dài lead-in", "lead_length", "mm"),
    ("Dài lead-out", "lead_out_length", "mm"),
    ("Rộng tab", "tab_width", "mm"),
    ("Cao tab", "tab_height", "mm"),
    ("Số tab", "tab_count", "tab"),
    ("Lượng dư cắt tinh", "finish_allowance", "mm"),
    ("Ô mô phỏng", "sim_cell", "mm"),
    ("Tốc độ G0", "rapid_rate", "mm/ph"),
]

ADVANCED_FLAGS: List[Tuple[str, str]] = [
    ("Dùng điểm cố định (ốc eto)", "use_anchor"),
    ("Dùng offset điểm đầu", "use_start_offset"),
    ("Đổi dao T..M6 + G43 H..", "toolchange"),
    ("Thêm trục A0.", "a0"),
    ("Về HOME G28 khi kết thúc", "home"),
    ("Xuống dòng CRLF", "crlf"),
    ("Cắt climb (ngoài CCW, trong CW)", "climb"),
    ("Khoét từ ngoài vào trong", "pocket_outside_in"),
    ("Ramp xuống dần", "ramp"),
    ("Khoan peck nhiều lượt (theo bước xuống)", "drill_peck"),
    ("Lead-in đầu nét", "lead_in"),
    ("Lead-out cuối nét", "lead_out"),
    ("Tab giữ chi tiết", "tabs"),
    ("Cắt thô + tinh", "roughing"),
]

HINTS = {
    "tool_dia": "Ø dao: máy dùng bán kính dao để bù đường chạy (dao/2).",
    "spindle_rpm": "S3500: số vòng quay trục chính trong dòng G0 ... S3500 M3.",
    "safe_z": "Z10: độ cao lùi dao giữa các nét, phải lớn hơn Z tiếp cận.",
    "clear_z": "Z.5: độ cao tiến dao nhanh sát mặt phôi, thường 0.3–0.5 mm.",
    "total_depth": "Z+1.2, tổng độ sâu tính từ mặt phôi Z0 theo chiều dương.",
    "step_down": "Mỗi lượt hạ dao theo chiều Z+ bao nhiêu mm; không nên lớn hơn Ø dao.",
    "feed": "F500: tốc độ chạy dao khi cắt.",
    "plunge_feed": "F400: tốc độ đâm xuống theo trục Z.",
    "drill_peck": "Mặc định tắt: khoan 1 lần xuống tổng chiều sâu. "
                  "Bật để chia nhiều lượt theo bước xuống (peck).",
}

FIELD_ERROR: Dict[str, str] = {}


class ParamsPanel(ttk.Frame):
    """Panel nhập nhanh có cuộn + phần nâng cao ẩn; vẫn trả về Params đầy đủ."""

    def __init__(
        self,
        master: tk.Misc,
        on_change: Callable[[], None] | None = None,
        get_toolpath_bounds: Callable[[], tuple | None] | None = None,
    ):
        super().__init__(master, style="Card.TFrame")
        self.on_change = on_change
        self.get_toolpath_bounds = get_toolpath_bounds
        self.vars: Dict[str, tk.StringVar] = {}
        self.flags: Dict[str, tk.BooleanVar] = {}
        self._entries: Dict[str, ttk.Entry] = {}
        self._defaults: Dict[str, str] = {}
        self._manual: set[str] = set()
        self._icons: dict[tuple, object] = {}
        self.curve = tk.StringVar(value="Chỉ G1")
        self.preset_name = tk.StringVar(value="MDF")
        self.advanced_visible = tk.BooleanVar(value=False)
        self.error_var = tk.StringVar(value="")
        self._ready = False

        self._build_scroll_container()
        self._build_preset_row()
        self._build_quick()
        self._build_advanced()
        self._apply_preset("MDF", force=True, notify=False)
        self._set_defaults_to_current()
        self._ready = True

    def _icon(self, name: str, size: int = 16, color: str = "ink"):
        key = (name, size, color)
        img = self._icons.get(key)
        if img is None:
            img = icon(name, size, color)
            self._icons[key] = img
        return img

    def _build_scroll_container(self) -> None:
        self._scroll_canvas = tk.Canvas(
            self,
            bg=PALETTE["panel"],
            highlightthickness=0,
            bd=0,
            width=320,
        )
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self._scroll_canvas.yview)
        self._scroll_canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self._scroll_canvas.pack(side="left", fill="both", expand=True)

        self._body = ttk.Frame(self._scroll_canvas, style="Card.TFrame", padding=(6, 6, 8, 8))
        self._window_id = self._scroll_canvas.create_window(
            (0, 0), window=self._body, anchor="nw"
        )
        self._body.bind("<Configure>", self._on_body_configure)
        self._scroll_canvas.bind("<Configure>", self._on_canvas_configure)
        self._scroll_canvas.bind("<Enter>", self._bind_mousewheel)
        self._scroll_canvas.bind("<Leave>", self._unbind_mousewheel)

    def _on_body_configure(self, _event=None) -> None:
        self._scroll_canvas.configure(scrollregion=self._scroll_canvas.bbox("all"))

    def _on_canvas_configure(self, event) -> None:
        self._scroll_canvas.itemconfigure(self._window_id, width=event.width)

    def _bind_mousewheel(self, _event=None) -> None:
        self._scroll_canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self._scroll_canvas.bind_all("<Button-4>", self._on_mousewheel_linux)
        self._scroll_canvas.bind_all("<Button-5>", self._on_mousewheel_linux)

    def _unbind_mousewheel(self, _event=None) -> None:
        self._scroll_canvas.unbind_all("<MouseWheel>")
        self._scroll_canvas.unbind_all("<Button-4>")
        self._scroll_canvas.unbind_all("<Button-5>")

    def _on_mousewheel(self, event) -> None:
        delta = -1 if event.delta > 0 else 1
        if abs(event.delta) >= 120:
            delta = int(-event.delta / 120)
        self._scroll_canvas.yview_scroll(delta, "units")

    def _on_mousewheel_linux(self, event) -> None:
        self._scroll_canvas.yview_scroll(-1 if event.num == 4 else 1, "units")

    # ------------------------------------------------------------------ build

    def _section_header(self, parent: tk.Misc, title: str, icon_name: str) -> ttk.Frame:
        row = ttk.Frame(parent, style="Surface.TFrame")
        row.pack(fill="x", pady=(0, 6))
        lbl_icon = ttk.Label(
            row, image=self._icon(icon_name, 15, "accent"),
            background=PALETTE["surface"],
        )
        lbl_icon.pack(side="left", padx=(0, 6))
        ttk.Label(
            row, text=title, font=FONT_BADGE,
            foreground=PALETTE["muted"], background=PALETTE["surface"],
        ).pack(side="left")
        return row

    def _build_preset_row(self) -> None:
        card = create_card(self._body, padding=(10, 8), bg=PALETTE["surface"])
        card.pack(fill="x", pady=(0, 8))
        self._section_header(card, "VẬT LIỆU & PRESET", "sliders")

        row = ttk.Frame(card, style="Surface.TFrame")
        row.pack(fill="x")
        names = sorted(load_presets())
        self.preset_combo = ttk.Combobox(
            row, textvariable=self.preset_name, values=names, state="readonly", width=11
        )
        self.preset_combo.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.preset_combo.bind("<<ComboboxSelected>>", self._on_preset_selected)

        icon_button(
            row, self._icon("reset", 15, "ink"), self._use_defaults,
            "Khôi phục toàn bộ thông số theo preset vật liệu",
            style="Secondary.TButton", text="Đề xuất", compound="left",
        ).pack(side="left", padx=(0, 4))
        icon_button(
            row, self._icon("save_preset", 15, "accent"), self.save_preset,
            "Lưu bộ thông số hiện tại thành preset mới",
            style="Secondary.TButton", text="Lưu", compound="left",
        ).pack(side="left")

    def _build_quick(self) -> None:
        for title, icon_name, fields in QUICK_GROUPS:
            card = create_card(self._body, padding=(10, 8), bg=PALETTE["surface"])
            card.pack(fill="x", pady=(0, 8))
            self._section_header(card, title, icon_name)

            grid = ttk.Frame(card, style="Surface.TFrame")
            grid.pack(fill="x")
            grid.columnconfigure(0, weight=1)

            for row_idx, (label, key, _kind, default, unit) in enumerate(fields):
                ttk.Label(
                    grid, text=label, anchor="w", background=PALETTE["surface"]
                ).grid(row=row_idx, column=0, sticky="w", pady=3)

                var = tk.StringVar(value=str(default))
                var.trace_add("write", lambda *_args, k=key: self._on_field_changed(k))
                self.vars[key] = var
                self._defaults[key] = str(default)

                entry = ttk.Entry(grid, textvariable=var, width=10, justify="right")
                entry.grid(row=row_idx, column=1, sticky="e", padx=(6, 4), pady=3)
                self._entries[key] = entry

                ttk.Label(
                    grid, text=unit, width=5, anchor="w",
                    style="SurfaceMuted.TLabel",
                ).grid(row=row_idx, column=2, sticky="w", pady=3)

                if key in HINTS:
                    hint = HINTS[key]
                    info_lbl = ttk.Label(
                        grid, image=self._icon("info", 14, "muted"),
                        background=PALETTE["surface"], cursor="question_arrow",
                    )
                    info_lbl.grid(row=row_idx, column=3, sticky="e", padx=(2, 0))
                    _tooltip(info_lbl, hint)
                    _tooltip(entry, hint)

        self._error_label = ttk.Label(
            self._body, textvariable=self.error_var,
            foreground=PALETTE["danger"], background=PALETTE["panel"],
            font=FONT_SMALL, wraplength=320, justify="left",
        )
        self._error_label.pack(anchor="w", pady=(0, 4))

    def _build_advanced(self) -> None:
        toggle_row = ttk.Frame(self._body, style="Card.TFrame")
        toggle_row.pack(fill="x", pady=(2, 4))
        self._adv_button = icon_button(
            toggle_row,
            self._icon("settings", 16, "accent"),
            self._toggle_advanced_click,
            "Mở rộng hoặc thu gọn các thông số nâng cao",
            style="Secondary.TButton",
            text="Tùy chọn nâng cao ▾",
            compound="left",
        )
        self._adv_button.pack(fill="x")

        self.advanced = create_card(self._body, padding=(10, 8), bg=PALETTE["surface"])

        num_grid = ttk.Frame(self.advanced, style="Surface.TFrame")
        num_grid.pack(fill="x")
        num_grid.columnconfigure(0, weight=1)
        defaults = Params.from_dict({}).to_dict()
        for row, (label, key, unit) in enumerate(ADVANCED_NUMERIC):
            ttk.Label(
                num_grid, text=label, anchor="w", background=PALETTE["surface"]
            ).grid(row=row, column=0, sticky="w", pady=2)
            var = tk.StringVar(value=str(defaults.get(key, 0)))
            var.trace_add("write", lambda *_args, k=key: self._on_field_changed(k))
            self.vars[key] = var
            entry = ttk.Entry(num_grid, textvariable=var, width=9, justify="right")
            entry.grid(row=row, column=1, sticky="e", padx=(4, 4), pady=2)
            self._entries[key] = entry
            ttk.Label(
                num_grid, text=unit, width=5, anchor="w",
                style="SurfaceMuted.TLabel",
            ).grid(row=row, column=2, sticky="w", pady=2)

        ttk.Separator(self.advanced).pack(fill="x", pady=8)

        flags_box = ttk.Frame(self.advanced, style="Surface.TFrame")
        flags_box.pack(fill="x")
        for label, key in ADVANCED_FLAGS:
            var = tk.BooleanVar(value=bool(defaults.get(key, False)))
            self.flags[key] = var
            cb = tk.Checkbutton(
                flags_box, text=label, variable=var, command=self._changed,
                bg=PALETTE["surface"], fg=PALETTE["ink"],
                activebackground=PALETTE["surface"], activeforeground=PALETTE["ink"],
                selectcolor="#ffffff", highlightthickness=0, bd=0, anchor="w",
            )
            cb.pack(fill="x", pady=1)

        curve_row = ttk.Frame(self.advanced, style="Surface.TFrame")
        curve_row.pack(fill="x", pady=(8, 6))
        ttk.Label(curve_row, text="Xuất cung", background=PALETTE["surface"]).pack(side="left")
        ttk.Combobox(
            curve_row, textvariable=self.curve, state="readonly",
            values=["Chỉ G1", "G2/G3 (I,J)"], width=13,
        ).pack(side="right")
        self.curve.trace_add("write", lambda *_: self._changed())

        icon_button(
            self.advanced,
            self._icon("target", 16, "accent"),
            self.center_to_reference,
            "Dịch toolpath để tâm khớp với file NC Mastercam tham chiếu",
            style="Secondary.TButton",
            text="Căn tâm theo file NC mẫu...",
            compound="left",
        ).pack(fill="x", pady=(2, 0))

    def _toggle_advanced_click(self) -> None:
        self.advanced_visible.set(not self.advanced_visible.get())
        self._toggle_advanced()

    def center_to_reference(self) -> None:
        """Dịch toolpath để tâm XY khớp tâm file NC Mastercam tham chiếu."""
        filename = filedialog.askopenfilename(
            title="Chọn file NC Mastercam mẫu",
            filetypes=[("G-code", "*.nc *.tap *.txt"), ("Tất cả", "*.*")],
        )
        if not filename:
            return
        try:
            reference = nc_bounds(filename)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Lỗi", f"Không đọc được file NC mẫu:\n{exc}")
            return
        current = self.get_toolpath_bounds() if self.get_toolpath_bounds else None
        if reference is None or current is None:
            messagebox.showinfo("Chưa có toolpath", "Hãy tạo toolpath trước khi căn tâm.")
            return
        dx, dy = center_offset(current, reference)
        for key, value in (("translate_x", dx), ("translate_y", dy)):
            self.vars[key].set(f"{value:.3f}")
            self._manual.add(key)
        self._validate_live()
        self._changed()
        messagebox.showinfo(
            "Đã căn tâm",
            f"Dịch X {dx:+.2f} mm, Y {dy:+.2f} mm để khớp tâm file mẫu.\n"
            f"Tâm mẫu: X {(reference[0] + reference[3]) / 2:.2f}, "
            f"Y {(reference[1] + reference[4]) / 2:.2f} mm.",
        )

    # ------------------------------------------------------------------ behavior

    def _toggle_advanced(self) -> None:
        opened = self.advanced_visible.get()
        if opened:
            self.advanced.pack(fill="x", pady=(2, 6))
            self._adv_button.configure(text="Tùy chọn nâng cao ▴")
        else:
            self.advanced.pack_forget()
            self._adv_button.configure(text="Tùy chọn nâng cao ▾")
        self._changed()

    def _on_field_changed(self, key: str) -> None:
        if key in self._defaults and self.vars[key].get() != self._defaults[key]:
            self._manual.add(key)
        self._validate_live()
        self._changed()

    def _validate_live(self) -> None:
        try:
            params = self.collect()
        except ValueError as exc:
            self.error_var.set(str(exc).splitlines()[0])
        else:
            self.error_var.set("")
            _ = params

    def _set_defaults_to_current(self) -> None:
        for key, var in self.vars.items():
            self._defaults[key] = var.get()

    def _apply_preset(self, name: str, force: bool = False,
                      notify: bool = True) -> None:
        preset = load_presets().get(name, {})
        for key, value in preset.items():
            if key in self.vars and (force or key not in self._manual):
                self.vars[key].set(str(value))
        if force:
            self._manual.clear()
            self._set_defaults_to_current()
        if notify:
            self._changed()

    def _on_preset_selected(self, *_args) -> None:
        self._apply_preset(self.preset_name.get())
        self.vars["material"].set(self.preset_name.get().upper())

    def _use_defaults(self) -> None:
        self._apply_preset(self.preset_name.get(), force=True)

    def load_preset(self) -> None:
        """Apply the currently selected preset (kept for external callers)."""
        self._on_preset_selected()

    def save_preset(self) -> None:
        """Save current parameters as a named material preset."""
        try:
            params = self.collect()
        except ValueError as exc:
            messagebox.showerror("Lỗi thông số", str(exc))
            return
        name = simpledialog.askstring("Lưu preset", "Tên preset (vd: Nhựa ABS):")
        if not name:
            return
        presets = load_presets()
        presets[name] = params.to_dict()
        try:
            save_presets(presets)
        except OSError as exc:
            messagebox.showerror("Lỗi", f"Không lưu được preset:\n{exc}")
            return
        values = sorted(presets)
        self.preset_combo.configure(values=values)
        self.preset_name.set(name)
        self._set_defaults_to_current()

    # ------------------------------------------------------------------ public API

    def _changed(self) -> None:
        if self._ready and self.on_change:
            self.on_change()

    @staticmethod
    def _parse(key: str, text: str) -> float | int | str:
        if key in TEXT_KEYS:
            return text.strip()
        try:
            return int(float(text)) if key in INTEGER_KEYS else float(text)
        except ValueError as exc:
            raise ValueError(f"'{text}' không phải là số hợp lệ.") from exc

    def collect(self) -> Params:
        """Read all fields and validate; raise ValueError on bad input."""
        values = {key: self._parse(key, var.get()) for key, var in self.vars.items()}
        values.update({key: var.get() for key, var in self.flags.items()})
        values["curve_mode"] = "arc" if "G2" in self.curve.get() else "linear"
        params = Params.from_dict(values)
        errors = params.validate()
        if errors:
            raise ValueError("\n".join(errors))
        return params

    def apply(self, params: Params) -> None:
        """Populate the form from a Params instance."""
        data = params.to_dict()
        for key, var in self.vars.items():
            if key in data:
                var.set(str(data[key]))
        for key, var in self.flags.items():
            if key in data:
                var.set(bool(data[key]))
        self.curve.set("G2/G3 (I,J)" if params.curve_mode == "arc" else "Chỉ G1")
        self._set_defaults_to_current()
        self._manual.clear()
        self._validate_live()
