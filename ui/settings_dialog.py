"""Hộp thoại Cài đặt toạ độ HOME, khu vực làm việc và điểm cố định (ốc eto)."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any, Dict

from core.settings import ANCHOR_CORNERS, DEFAULT_SETTINGS
from ui.icons import icon
from ui.theme import FONT_BADGE, PALETTE, create_card, icon_button

CORNER_LABELS = {
    "BL": "Trái dưới (BL)",
    "BR": "Phải dưới (BR)",
    "TL": "Trái trên (TL)",
    "TR": "Phải trên (TR)",
}


class SettingsDialog(tk.Toplevel):
    """Chỉnh HOME X/Y/Z, phạm vi làm việc và điểm neo cố định."""

    def __init__(self, master: tk.Misc, values: Dict[str, Any]):
        super().__init__(master)
        self.title("Cài đặt toạ độ & khu vực làm việc")
        self.resizable(False, False)
        self.configure(bg=PALETTE["bg"])
        self.transient(master)
        self.grab_set()
        self.result: Dict[str, Any] | None = None
        self.vars: Dict[str, tk.StringVar] = {}
        for key, default in DEFAULT_SETTINGS.items():
            if key == "anchor_corner":
                self.vars[key] = tk.StringVar(
                    value=str(values.get(key, default) or default)
                )
            elif isinstance(default, bool):
                self.vars[key] = tk.StringVar(
                    value="1" if bool(values.get(key, default)) else "0"
                )
            else:
                self.vars[key] = tk.StringVar(value=f"{values.get(key, default):g}")
        self._icons: dict[tuple, object] = {}

        card = create_card(self, padding=16)
        card.pack(fill="both", expand=True, padx=12, pady=12)

        head = ttk.Frame(card, style="Card.TFrame")
        head.pack(fill="x", pady=(0, 10))
        label = ttk.Label(head, image=self._icon("settings", 22, "accent"))
        label.image = self._icon("settings", 22, "accent")
        label.pack(side="left", padx=(0, 8))
        ttk.Label(head, text="CÀI ĐẶT TOẠ ĐỘ", style="Header.TLabel").pack(side="left")

        home_card = create_card(card, padding=(10, 8), bg=PALETTE["surface"])
        home_card.pack(fill="x", pady=(0, 8))
        ttk.Label(home_card, text="TOẠ ĐỘ HOME (mm)", font=FONT_BADGE,
                  foreground=PALETTE["muted"], background=PALETTE["surface"]).pack(
            anchor="w", pady=(0, 6))
        row = ttk.Frame(home_card, style="Surface.TFrame")
        row.pack(fill="x")
        for col, key in enumerate(("home_x", "home_y", "home_z")):
            ttk.Label(row, text=key.replace("home_", "Home ").upper(),
                      background=PALETTE["surface"]).grid(
                row=0, column=col * 2, sticky="w", padx=(0, 4))
            ttk.Entry(row, textvariable=self.vars[key], width=10,
                      justify="right").grid(row=0, column=col * 2 + 1, padx=(0, 10))

        work_card = create_card(card, padding=(10, 8), bg=PALETTE["surface"])
        work_card.pack(fill="x", pady=(0, 8))
        ttk.Label(work_card, text="KHU VỰC LÀM VIỆC (mm)", font=FONT_BADGE,
                  foreground=PALETTE["muted"], background=PALETTE["surface"]).pack(
            anchor="w", pady=(0, 6))
        grid = ttk.Frame(work_card, style="Surface.TFrame")
        grid.pack(fill="x")
        for index, key in enumerate((
            "work_x_min", "work_x_max", "work_y_min",
            "work_y_max", "work_z_min", "work_z_max",
        )):
            r, c = divmod(index, 2)
            ttk.Label(grid, text=key.replace("work_", "").upper(),
                      background=PALETTE["surface"]).grid(
                row=r, column=c * 2, sticky="w", padx=(0, 4), pady=3)
            ttk.Entry(grid, textvariable=self.vars[key], width=10,
                      justify="right").grid(row=r, column=c * 2 + 1, padx=(0, 10), pady=3)

        anchor_card = create_card(card, padding=(10, 8), bg=PALETTE["surface"])
        anchor_card.pack(fill="x")
        ttk.Label(anchor_card, text="ĐIỂM CỐ ĐỊNH (ỐC ETO)", font=FONT_BADGE,
                  foreground=PALETTE["muted"], background=PALETTE["surface"]).pack(
            anchor="w", pady=(0, 6))
        arow = ttk.Frame(anchor_card, style="Surface.TFrame")
        arow.pack(fill="x")
        for col, key in enumerate(("anchor_x", "anchor_y")):
            ttk.Label(arow, text=("X điểm G" if col == 0 else "Y điểm G"),
                      background=PALETTE["surface"]).grid(
                row=0, column=col * 2, sticky="w", padx=(0, 4))
            ttk.Entry(arow, textvariable=self.vars[key], width=10,
                      justify="right").grid(row=0, column=col * 2 + 1, padx=(0, 10))
        ttk.Label(arow, text="Góc bbox vào G", background=PALETTE["surface"]).grid(
            row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Combobox(
            arow, textvariable=self.vars["anchor_corner"],
            values=[CORNER_LABELS[k] for k in ANCHOR_CORNERS],
            state="readonly", width=16,
        ).grid(row=1, column=1, columnspan=3, sticky="w", pady=(6, 0))
        self.vars["anchor_corner"].set(
            CORNER_LABELS.get(self.vars["anchor_corner"].get(), CORNER_LABELS["BL"])
        )
        opt_row = ttk.Frame(anchor_card, style="Surface.TFrame")
        opt_row.pack(fill="x", pady=(6, 0))
        tk.Checkbutton(
            opt_row, text="Hiện dấu góc vuông",
            variable=self.vars["anchor_visible"],
            bg=PALETTE["surface"], fg=PALETTE["ink"],
            activebackground=PALETTE["surface"], selectcolor="#ffffff",
            highlightthickness=0, bd=0, anchor="w",
        ).pack(side="left", padx=(0, 10))
        ttk.Label(opt_row, text="Hít mm",
                  background=PALETTE["surface"]).pack(side="left", padx=(0, 4))
        ttk.Entry(opt_row, textvariable=self.vars["anchor_snap_tol"], width=5,
                  justify="right").pack(side="left", padx=(0, 10))
        ttk.Label(opt_row, text="Dấu px",
                  background=PALETTE["surface"]).pack(side="left", padx=(0, 4))
        ttk.Entry(opt_row, textvariable=self.vars["anchor_size_px"], width=5,
                  justify="right").pack(side="left")

        btn_row = ttk.Frame(card, style="Card.TFrame")
        btn_row.pack(fill="x", pady=(12, 0))
        icon_button(btn_row, self._icon("close", 15, "ink"), self.destroy,
                    "Huỷ", style="Secondary.TButton", text="Huỷ", compound="left"
                    ).pack(side="right")
        icon_button(btn_row, self._icon("check", 15, "white"), self._apply,
                    "Áp dụng cài đặt", style="Accent.TButton",
                    text="Áp dụng", compound="left").pack(side="right", padx=(0, 8))

        self.bind("<Escape>", lambda _e: self.destroy())
        self._center(master)

    def _icon(self, name: str, size: int, color: str):
        key = (name, size, color)
        img = self._icons.get(key)
        if img is None:
            img = icon(name, size, color)
            self._icons[key] = img
        return img

    def _center(self, master: tk.Misc) -> None:
        self.update_idletasks()
        x = master.winfo_rootx() + max(0, (master.winfo_width() - self.winfo_width()) // 2)
        y = master.winfo_rooty() + max(0, (master.winfo_height() - self.winfo_height()) // 2)
        self.geometry(f"+{x}+{y}")

    def _apply(self) -> None:
        try:
            values: Dict[str, Any] = {}
            for key, var in self.vars.items():
                if key == "anchor_corner":
                    continue
                if isinstance(DEFAULT_SETTINGS[key], bool):
                    values[key] = bool(int(float(var.get())))
                else:
                    values[key] = float(var.get())
            label = self.vars["anchor_corner"].get()
            values["anchor_corner"] = next(
                (k for k, text in CORNER_LABELS.items() if text == label), "BL"
            )
        except ValueError:
            messagebox.showerror("Lỗi", "Các ô toạ độ phải là số hợp lệ.", parent=self)
            return
        for axis in ("x", "y", "z"):
            if values[f"work_{axis}_min"] >= values[f"work_{axis}_max"]:
                messagebox.showerror(
                    "Lỗi", f"Khu vực {axis.upper()} phải có min < max.", parent=self
                )
                return
        if values["anchor_snap_tol"] < 0 or values["anchor_size_px"] <= 0:
            messagebox.showerror(
                "Lỗi", "Ngưỡng hít và kích thước dấu phải không âm / lớn hơn 0.", parent=self
            )
            return
        self.result = values
        self.destroy()


def ask_settings(master: tk.Misc, values: Dict[str, Any]) -> Dict[str, Any] | None:
    dialog = SettingsDialog(master, values)
    master.wait_window(dialog)
    return dialog.result
