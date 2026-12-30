"""Hộp thoại nhập kích thước (mm) khi đặt đường thẳng hoặc hình học lên bản vẽ."""

from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk
from typing import Dict, Optional, Tuple

from core.models import Entity, Point
from core.shapes import (
    make_circle,
    make_hexagon,
    make_line,
    make_rectangle,
    make_square,
    make_triangle,
)
from ui.icons import icon
from ui.theme import FONT_BADGE, FONT_SMALL, PALETTE, create_card, icon_button

SHAPE_META = {
    "LINE": ("Đoạn thẳng (LINE)", "shape_line"),
    "SQUARE": ("Hình vuông", "shape_square"),
    "RECT": ("Hình chữ nhật", "shape_rect"),
    "CIRCLE": ("Hình tròn", "shape_circle"),
    "TRIANGLE": ("Hình tam giác", "shape_triangle"),
    "HEXAGON": ("Hình lục giác", "shape_hexagon"),
}

_ANCHOR_LABELS = [
    "Tâm hình",
    "Trái dưới",
    "Trái trên",
    "Phải trên",
    "Phải dưới",
]
_ANCHOR_MODES = {
    "Tâm hình": "center",
    "Trái dưới": "bottom_left",
    "Trái trên": "top_left",
    "Phải trên": "top_right",
    "Phải dưới": "bottom_right",
    "Góc dưới-trái": "bottom_left",
}
_MODE_LABELS = {
    "center": "Tâm hình",
    "corner": "Trái dưới",
    "bottom_left": "Trái dưới",
    "top_left": "Trái trên",
    "top_right": "Phải trên",
    "bottom_right": "Phải dưới",
}


def _anchor_mode_label(saved: str) -> str:
    """Ánh xạ giá trị đã lưu sang nhãn hiển thị hợp lệ."""
    if saved in _ANCHOR_MODES:
        return saved
    return _MODE_LABELS.get(saved, "Tâm hình")


_DEFAULT_VALUES: Dict[str, dict] = {
    "LINE": {"length": "50", "angle": "0"},
    "SQUARE": {"side": "40", "anchor_mode": "Tâm hình"},
    "RECT": {"width": "60", "height": "40", "anchor_mode": "Tâm hình"},
    "CIRCLE": {"diameter": "30"},
    "TRIANGLE": {"base": "40", "height": f"{40 * math.sqrt(3) / 2:.2f}", "equilateral": True, "anchor_mode": "Tâm hình"},
    "HEXAGON": {"side": "25", "orientation": "Cạnh ngang"},
}


class ShapeInputDialog(tk.Toplevel):
    """Modal nhập kích thước bằng mm cho hình đang đặt trên canvas."""

    def __init__(
        self,
        master: tk.Misc,
        shape_kind: str,
        anchor: Point,
        entity_id: int,
        initial: Optional[dict] = None,
    ):
        super().__init__(master)
        self.shape_kind = shape_kind
        self.entity_id = entity_id
        self.result_entity: Optional[Entity] = None
        self.result_summary: str = ""
        self.saved_values: dict = dict(_DEFAULT_VALUES.get(shape_kind, {}))
        if initial:
            self.saved_values.update(initial)

        title, icon_name = SHAPE_META[shape_kind]
        self.title(f"Nhập kích thước — {title}")
        self.resizable(False, False)
        self.configure(bg=PALETTE["bg"])
        self.transient(master)
        self.grab_set()

        self._icons: dict[tuple, object] = {}
        self.vars: Dict[str, tk.StringVar] = {}
        self.equilateral_var = tk.BooleanVar(
            value=bool(self.saved_values.get("equilateral", True))
        )
        self.error_var = tk.StringVar(value="")
        self.info_var = tk.StringVar(value="")
        self._syncing_tri = False
        self._first_entry: Optional[ttk.Entry] = None

        self._build_ui(title, icon_name, anchor)
        self.bind("<Return>", lambda _e: self._confirm())
        self.bind("<Escape>", lambda _e: self.destroy())
        self._center_on(master)
        if self._first_entry is not None:
            self._first_entry.focus_set()
            self._first_entry.select_range(0, "end")

    def _icon(self, name: str, size: int = 18, color: str = "accent"):
        key = (name, size, color)
        img = self._icons.get(key)
        if img is None:
            img = icon(name, size, color)
            self._icons[key] = img
        return img

    def _build_ui(self, title: str, icon_name: str, anchor: Point) -> None:
        card = create_card(self, padding=16)
        card.pack(fill="both", expand=True, padx=12, pady=12)

        head = ttk.Frame(card, style="Card.TFrame")
        head.pack(fill="x", pady=(0, 10))
        ttk.Label(
            head, image=self._icon(icon_name, 22, "accent"),
            background=PALETTE["panel"],
        ).pack(side="left", padx=(0, 8))
        ttk.Label(head, text=title, style="Header.TLabel").pack(side="left")

        # Tọa độ đặt (mm)
        pos_card = create_card(card, padding=(10, 8), bg=PALETTE["surface"])
        pos_card.pack(fill="x", pady=(0, 8))
        pos_title = "ĐIỂM BẮT ĐẦU (mm)" if self.shape_kind == "LINE" else "VỊ TRÍ ĐẶT (mm)"
        ttk.Label(
            pos_card, text=pos_title, font=FONT_BADGE,
            foreground=PALETTE["muted"], background=PALETTE["surface"],
        ).pack(anchor="w", pady=(0, 6))
        pos_row = ttk.Frame(pos_card, style="Surface.TFrame")
        pos_row.pack(fill="x")
        for col, (label, key, val) in enumerate((
            ("X", "x", f"{anchor[0]:.2f}"),
            ("Y", "y", f"{anchor[1]:.2f}"),
        )):
            ttk.Label(pos_row, text=f"{label}:", background=PALETTE["surface"]).pack(
                side="left", padx=(0 if col == 0 else 10, 4)
            )
            var = tk.StringVar(value=val)
            self.vars[key] = var
            ttk.Entry(pos_row, textvariable=var, width=10, justify="right").pack(side="left")
            ttk.Label(pos_row, text="mm", style="SurfaceMuted.TLabel").pack(
                side="left", padx=(4, 0)
            )

        # Kích thước (mm)
        dim_card = create_card(card, padding=(10, 8), bg=PALETTE["surface"])
        dim_card.pack(fill="x", pady=(0, 8))
        ttk.Label(
            dim_card, text="KÍCH THƯỚC", font=FONT_BADGE,
            foreground=PALETTE["muted"], background=PALETTE["surface"],
        ).pack(anchor="w", pady=(0, 6))

        grid = ttk.Frame(dim_card, style="Surface.TFrame")
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=1)

        row = 0
        if self.shape_kind == "LINE":
            row = self._add_num_field(grid, row, "Chiều dài", "length", "mm", focus=True)
            row = self._add_num_field(grid, row, "Góc xoay", "angle", "độ")
            quick = ttk.Frame(dim_card, style="Surface.TFrame")
            quick.pack(fill="x", pady=(4, 0))
            ttk.Label(quick, text="Góc nhanh:", style="SurfaceMuted.TLabel").pack(side="left", padx=(0, 6))
            for deg in ("0", "45", "90", "180"):
                ttk.Button(
                    quick, text=f"{deg}°", style="Secondary.TButton",
                    command=lambda d=deg: self.vars["angle"].set(d),
                ).pack(side="left", padx=2)
        elif self.shape_kind == "SQUARE":
            row = self._add_num_field(grid, row, "Cạnh hình vuông", "side", "mm", focus=True)
            row = self._add_combo_field(grid, row, "Điểm đặt", "anchor_mode", _ANCHOR_LABELS)
        elif self.shape_kind == "RECT":
            row = self._add_num_field(grid, row, "Chiều rộng (X)", "width", "mm", focus=True)
            row = self._add_num_field(grid, row, "Chiều cao (Y)", "height", "mm")
            row = self._add_combo_field(grid, row, "Điểm đặt", "anchor_mode", _ANCHOR_LABELS)
        elif self.shape_kind == "CIRCLE":
            row = self._add_num_field(grid, row, "Đường kính Ø", "diameter", "mm", focus=True)
            self.vars["diameter"].trace_add("write", lambda *_: self._update_live_info())
        elif self.shape_kind == "TRIANGLE":
            row = self._add_num_field(grid, row, "Cạnh đáy", "base", "mm", focus=True)
            self.height_entry_row = row
            row = self._add_num_field(grid, row, "Chiều cao", "height", "mm")
            cb = tk.Checkbutton(
                dim_card, text="Tam giác đều (tự tính chiều cao)",
                variable=self.equilateral_var, command=self._on_equilateral_toggle,
                bg=PALETTE["surface"], fg=PALETTE["ink"],
                activebackground=PALETTE["surface"], selectcolor="#ffffff",
                highlightthickness=0, bd=0, anchor="w",
            )
            cb.pack(fill="x", pady=(4, 2))
            grid2 = ttk.Frame(dim_card, style="Surface.TFrame")
            grid2.pack(fill="x", pady=(2, 0))
            grid2.columnconfigure(0, weight=1)
            self._add_combo_field(grid2, 0, "Điểm đặt", "anchor_mode", _ANCHOR_LABELS)
            self.vars["base"].trace_add("write", lambda *_: self._sync_triangle_height())
            self._on_equilateral_toggle()
        elif self.shape_kind == "HEXAGON":
            row = self._add_num_field(grid, row, "Cạnh lục giác", "side", "mm", focus=True)
            row = self._add_combo_field(grid, row, "Hướng đặt", "orientation", ["Cạnh ngang", "Đỉnh trên"])
            self.vars["side"].trace_add("write", lambda *_: self._update_live_info())

        self._update_live_info()
        ttk.Label(
            dim_card, textvariable=self.info_var, style="SurfaceMuted.TLabel"
        ).pack(anchor="w", pady=(6, 0))

        ttk.Label(
            card, textvariable=self.error_var, foreground=PALETTE["danger"],
            background=PALETTE["panel"], font=FONT_SMALL,
        ).pack(anchor="w", pady=(0, 6))

        btn_row = ttk.Frame(card, style="Card.TFrame")
        btn_row.pack(fill="x")
        icon_button(
            btn_row, self._icon("close", 15, "ink"), self.destroy, "Huỷ bỏ",
            style="Secondary.TButton", text="Huỷ", compound="left",
        ).pack(side="right")
        icon_button(
            btn_row, self._icon("check", 15, "white"), self._confirm, "Tạo nét lên bản vẽ",
            style="Accent.TButton", text="Tạo nét", compound="left",
        ).pack(side="right", padx=(0, 8))

    def _add_num_field(
        self, parent: ttk.Frame, row: int, label: str, key: str, unit: str, focus: bool = False
    ) -> int:
        ttk.Label(parent, text=label, background=PALETTE["surface"]).grid(
            row=row, column=0, sticky="w", pady=3
        )
        var = tk.StringVar(value=str(self.saved_values.get(key, "")))
        self.vars[key] = var
        entry = ttk.Entry(parent, textvariable=var, width=11, justify="right")
        entry.grid(row=row, column=1, sticky="e", padx=(8, 4), pady=3)
        if focus and self._first_entry is None:
            self._first_entry = entry
        self._entries_ref = getattr(self, "_entries_ref", {})
        self._entries_ref[key] = entry
        ttk.Label(parent, text=unit, width=4, style="SurfaceMuted.TLabel").grid(
            row=row, column=2, sticky="w", pady=3
        )
        return row + 1

    def _add_combo_field(
        self, parent: ttk.Frame, row: int, label: str, key: str, values: list[str]
    ) -> int:
        ttk.Label(parent, text=label, background=PALETTE["surface"]).grid(
            row=row, column=0, sticky="w", pady=3
        )
        saved = str(self.saved_values.get(key, values[0]))
        if key == "anchor_mode":
            saved = _anchor_mode_label(saved)
        var = tk.StringVar(value=saved)
        self.vars[key] = var
        ttk.Combobox(
            parent, textvariable=var, values=values, state="readonly", width=13
        ).grid(row=row, column=1, columnspan=2, sticky="e", padx=(8, 0), pady=3)
        return row + 1

    def _on_equilateral_toggle(self) -> None:
        entries = getattr(self, "_entries_ref", {})
        h_entry = entries.get("height")
        if h_entry is not None:
            h_entry.configure(state="disabled" if self.equilateral_var.get() else "normal")
        self._sync_triangle_height()

    def _sync_triangle_height(self) -> None:
        if not self.equilateral_var.get() or self._syncing_tri:
            return
        try:
            base = float(self.vars["base"].get())
        except (ValueError, KeyError):
            return
        if base > 0:
            self._syncing_tri = True
            self.vars["height"].set(f"{base * math.sqrt(3) / 2:.2f}")
            self._syncing_tri = False

    def _update_live_info(self) -> None:
        if self.shape_kind == "CIRCLE":
            try:
                d = float(self.vars["diameter"].get())
                self.info_var.set(f"Bán kính R = {d / 2:.2f} mm" if d > 0 else "")
            except ValueError:
                self.info_var.set("")
        elif self.shape_kind == "HEXAGON":
            try:
                a = float(self.vars["side"].get())
                if a > 0:
                    self.info_var.set(
                        f"Phủ bì: 2 cạnh = {a * math.sqrt(3):.2f} mm · 2 đỉnh = {2 * a:.2f} mm"
                    )
                else:
                    self.info_var.set("")
            except ValueError:
                self.info_var.set("")

    def _num(self, key: str, label: str) -> float:
        try:
            val = float(self.vars[key].get())
        except ValueError as exc:
            raise ValueError(f"{label} phải là số hợp lệ.") from exc
        if not math.isfinite(val):
            raise ValueError(f"{label} không hợp lệ.")
        return val

    def _confirm(self) -> None:
        try:
            x = self._num("x", "Tọa độ X")
            y = self._num("y", "Tọa độ Y")
            anchor = (x, y)
            if self.shape_kind == "LINE":
                length = self._num("length", "Chiều dài")
                angle = self._num("angle", "Góc xoay")
                entity = make_line(self.entity_id, anchor, length, angle)
                summary = f"Đoạn thẳng {length:g} mm ({angle:g}°)"
                self.saved_values = {"length": f"{length:g}", "angle": f"{angle:g}"}
            elif self.shape_kind == "SQUARE":
                side = self._num("side", "Cạnh")
                mode = _ANCHOR_MODES.get(self.vars["anchor_mode"].get(), "center")
                entity = make_square(self.entity_id, anchor, side, anchor_mode=mode)
                summary = f"Hình vuông {side:g}×{side:g} mm"
                self.saved_values = {"side": f"{side:g}", "anchor_mode": self.vars["anchor_mode"].get()}
            elif self.shape_kind == "RECT":
                w = self._num("width", "Chiều rộng")
                h = self._num("height", "Chiều cao")
                mode = _ANCHOR_MODES.get(self.vars["anchor_mode"].get(), "center")
                entity = make_rectangle(self.entity_id, anchor, w, h, anchor_mode=mode)
                summary = f"Hình chữ nhật {w:g}×{h:g} mm"
                self.saved_values = {"width": f"{w:g}", "height": f"{h:g}", "anchor_mode": self.vars["anchor_mode"].get()}
            elif self.shape_kind == "CIRCLE":
                dia = self._num("diameter", "Đường kính")
                entity = make_circle(self.entity_id, anchor, dia)
                summary = f"Hình tròn Ø{dia:g} mm"
                self.saved_values = {"diameter": f"{dia:g}"}
            elif self.shape_kind == "TRIANGLE":
                base = self._num("base", "Cạnh đáy")
                eq = self.equilateral_var.get()
                h = None if eq else self._num("height", "Chiều cao")
                mode = _ANCHOR_MODES.get(self.vars["anchor_mode"].get(), "center")
                entity = make_triangle(self.entity_id, anchor, base, h, anchor_mode=mode)
                h_disp = base * math.sqrt(3) / 2 if eq else h
                summary = f"Tam giác {base:g}×{h_disp:.1f} mm"
                self.saved_values = {
                    "base": f"{base:g}",
                    "height": self.vars["height"].get(),
                    "equilateral": eq,
                    "anchor_mode": self.vars["anchor_mode"].get(),
                }
            elif self.shape_kind == "HEXAGON":
                side = self._num("side", "Cạnh lục giác")
                flat = "ngang" in self.vars["orientation"].get()
                entity = make_hexagon(self.entity_id, anchor, side, flat_top=flat)
                summary = f"Lục giác cạnh {side:g} mm"
                self.saved_values = {"side": f"{side:g}", "orientation": self.vars["orientation"].get()}
            else:
                raise ValueError("Loại hình không hợp lệ.")
        except ValueError as exc:
            self.error_var.set(str(exc))
            return

        self.result_entity = entity
        self.result_summary = summary
        self.destroy()

    def _center_on(self, master: tk.Misc) -> None:
        self.update_idletasks()
        x = master.winfo_rootx() + max(0, (master.winfo_width() - self.winfo_width()) // 2)
        y = master.winfo_rooty() + max(0, (master.winfo_height() - self.winfo_height()) // 2)
        self.geometry(f"+{x}+{y}")


def ask_shape_entity(
    master: tk.Misc,
    shape_kind: str,
    anchor: Point,
    entity_id: int,
    initial: Optional[dict] = None,
) -> Optional[Tuple[Entity, str, dict]]:
    """Open modal dimension dialog and return ``(entity, summary, saved_values)``."""
    dialog = ShapeInputDialog(master, shape_kind, anchor, entity_id, initial=initial)
    master.wait_window(dialog)
    if dialog.result_entity is None:
        return None
    return dialog.result_entity, dialog.result_summary, dialog.saved_values
