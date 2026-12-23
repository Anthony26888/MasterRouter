"""Hộp thoại Cài đặt toạ độ HOME và khu vực làm việc."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Dict

from core.settings import DEFAULT_SETTINGS
from ui.icons import icon
from ui.theme import FONT_BADGE, PALETTE, create_card, icon_button


class SettingsDialog(tk.Toplevel):
    """Chỉnh HOME X/Y/Z và phạm vi làm việc X/Y/Z (mm)."""

    def __init__(self, master: tk.Misc, values: Dict[str, float]):
        super().__init__(master)
        self.title("Cài đặt toạ độ & khu vực làm việc")
        self.resizable(False, False)
        self.configure(bg=PALETTE["bg"])
        self.transient(master)
        self.grab_set()
        self.result: Dict[str, float] | None = None
        self.vars: Dict[str, tk.StringVar] = {
            key: tk.StringVar(value=f"{values.get(key, default):g}")
            for key, default in DEFAULT_SETTINGS.items()
        }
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
        work_card.pack(fill="x")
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
            values = {key: float(var.get()) for key, var in self.vars.items()}
        except ValueError:
            messagebox.showerror("Lỗi", "Các ô toạ độ phải là số hợp lệ.", parent=self)
            return
        for axis in ("x", "y", "z"):
            if values[f"work_{axis}_min"] >= values[f"work_{axis}_max"]:
                messagebox.showerror(
                    "Lỗi", f"Khu vực {axis.upper()} phải có min < max.", parent=self
                )
                return
        self.result = values
        self.destroy()


def ask_settings(master: tk.Misc, values: Dict[str, float]) -> Dict[str, float] | None:
    dialog = SettingsDialog(master, values)
    master.wait_window(dialog)
    return dialog.result
