"""Light Slate theme dùng chung cho màn hình chính và cửa sổ mô phỏng."""

from __future__ import annotations

import sys
import tkinter as tk
from tkinter import ttk

PALETTE = {
    "bg": "#f1f5f9",
    "panel": "#ffffff",
    "surface": "#f8fafc",
    "surface2": "#e2e8f0",
    "border": "#e2e8f0",
    "line": "#cbd5e1",
    "ink": "#111827",
    "muted": "#64748b",
    "accent": "#2563eb",
    "accent2": "#1d4ed8",
    "accent_soft": "#eff6ff",
    "accent_border": "#93c5fd",
    "success": "#16a34a",
    "success_soft": "#f0fdf4",
    "danger": "#dc2626",
    "danger_soft": "#fef2f2",
    "warning": "#b45309",
    "warning_bg": "#fef3c7",
    "warning_border": "#fcd34d",
}


def _ui_family() -> str:
    if sys.platform == "darwin":
        return "SF Pro Text"
    if sys.platform.startswith("win"):
        return "Segoe UI"
    return "DejaVu Sans"


def _mono_family() -> str:
    if sys.platform == "darwin":
        return "Menlo"
    if sys.platform.startswith("win"):
        return "Consolas"
    return "DejaVu Sans Mono"


_UI_FONT = _ui_family()
_MONO_FONT = _mono_family()

FONT = (_UI_FONT, 10)
FONT_SMALL = (_UI_FONT, 9)
FONT_BOLD = (_UI_FONT, 10, "bold")
FONT_TITLE = (_UI_FONT, 14, "bold")
FONT_SUBTITLE = (_UI_FONT, 10, "bold")
FONT_BADGE = (_UI_FONT, 9, "bold")
MONO = (_MONO_FONT, 10)


def create_card(master: tk.Misc, padding: int | tuple[int, int] = 0, bg: str | None = None) -> tk.Frame:
    """Tạo khung card nền sáng có viền mảnh 1px rõ nét trên mọi nền."""
    if isinstance(padding, tuple):
        padx, pady = padding
    else:
        padx = pady = padding
    return tk.Frame(
        master,
        bg=bg or PALETTE["panel"],
        highlightthickness=1,
        highlightbackground=PALETTE["border"],
        highlightcolor=PALETTE["border"],
        bd=0,
        padx=padx,
        pady=pady,
    )


def apply(root: tk.Misc) -> None:
    """Cài palette Light Slate và style ttk; gọi sau khi tạo root."""
    try:
        root.configure(bg=PALETTE["bg"])  # type: ignore[attr-defined]
    except Exception:
        pass
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure("TFrame", background=PALETTE["bg"])
    style.configure("TLabel", background=PALETTE["panel"], foreground=PALETTE["ink"], font=FONT)
    style.configure("Bg.TLabel", background=PALETTE["bg"], foreground=PALETTE["ink"], font=FONT)
    style.configure("Panel.TFrame", background=PALETTE["panel"])
    style.configure("Card.TFrame", background=PALETTE["panel"], relief="flat")
    style.configure("Surface.TFrame", background=PALETTE["surface"], relief="flat")
    style.configure("Toolbar.TFrame", background=PALETTE["panel"])
    style.configure("Header.TFrame", background=PALETTE["panel"])

    style.configure(
        "Header.TLabel", background=PALETTE["panel"],
        foreground=PALETTE["ink"], font=FONT_TITLE,
    )
    style.configure(
        "Subtitle.TLabel", background=PALETTE["panel"],
        foreground=PALETTE["ink"], font=FONT_SUBTITLE,
    )
    style.configure(
        "Section.TLabel", background=PALETTE["panel"],
        foreground=PALETTE["muted"], font=FONT_BADGE,
    )
    style.configure(
        "Muted.TLabel", background=PALETTE["panel"],
        foreground=PALETTE["muted"], font=FONT_SMALL,
    )
    style.configure(
        "SurfaceMuted.TLabel", background=PALETTE["surface"],
        foreground=PALETTE["muted"], font=FONT_SMALL,
    )
    style.configure(
        "Accent.TLabel", background=PALETTE["panel"],
        foreground=PALETTE["accent"], font=FONT,
    )

    # Default / secondary buttons
    style.configure(
        "TButton",
        background=PALETTE["surface"],
        foreground=PALETTE["ink"],
        bordercolor=PALETTE["line"],
        lightcolor=PALETTE["surface"],
        darkcolor=PALETTE["surface"],
        borderwidth=1,
        relief="solid",
        padding=(10, 6),
        font=FONT,
        focusthickness=0,
    )
    style.map(
        "TButton",
        background=[("active", PALETTE["surface2"]), ("pressed", PALETTE["line"])],
        foreground=[("active", PALETTE["ink"]), ("disabled", PALETTE["muted"])],
        bordercolor=[("active", PALETTE["muted"])],
    )

    style.configure(
        "Secondary.TButton",
        background=PALETTE["surface"],
        foreground=PALETTE["ink"],
        bordercolor=PALETTE["line"],
        borderwidth=1,
        relief="solid",
        padding=(10, 6),
        font=FONT,
        focusthickness=0,
    )
    style.map(
        "Secondary.TButton",
        background=[("active", PALETTE["accent_soft"]), ("pressed", PALETTE["surface2"])],
        foreground=[("active", PALETTE["accent2"]), ("disabled", PALETTE["muted"])],
        bordercolor=[("active", PALETTE["accent_border"])],
    )

    style.configure(
        "Accent.TButton",
        background=PALETTE["accent"],
        foreground="#ffffff",
        bordercolor=PALETTE["accent"],
        borderwidth=1,
        relief="solid",
        padding=(12, 6),
        font=FONT_BOLD,
        focusthickness=0,
    )
    style.map(
        "Accent.TButton",
        background=[("active", PALETTE["accent2"]), ("pressed", "#1e40af")],
        foreground=[("active", "#ffffff"), ("disabled", "#cbd5e1")],
        bordercolor=[("active", PALETTE["accent2"])],
    )

    style.configure(
        "Toolbar.TButton",
        background=PALETTE["panel"],
        foreground=PALETTE["ink"],
        bordercolor=PALETTE["panel"],
        borderwidth=1,
        relief="flat",
        padding=(8, 6),
        font=FONT,
        focusthickness=0,
    )
    style.map(
        "Toolbar.TButton",
        background=[("active", PALETTE["surface2"]), ("pressed", PALETTE["border"])],
        foreground=[("active", PALETTE["accent"]), ("disabled", PALETTE["muted"])],
    )

    style.configure(
        "ToggleOn.TButton",
        background=PALETTE["accent_soft"],
        foreground=PALETTE["accent2"],
        bordercolor=PALETTE["accent_border"],
        borderwidth=1,
        relief="solid",
        padding=(8, 6),
        font=FONT_BOLD,
        focusthickness=0,
    )
    style.map(
        "ToggleOn.TButton",
        background=[("active", "#dbeafe")],
        foreground=[("active", PALETTE["accent2"])],
    )

    style.configure(
        "Op.TButton",
        background=PALETTE["surface"],
        foreground=PALETTE["ink"],
        bordercolor=PALETTE["border"],
        borderwidth=1,
        relief="solid",
        padding=(6, 7),
        font=FONT_SMALL,
        focusthickness=0,
    )
    style.map(
        "Op.TButton",
        background=[("active", PALETTE["accent_soft"])],
        foreground=[("active", PALETTE["accent2"])],
        bordercolor=[("active", PALETTE["accent_border"])],
    )

    style.configure(
        "OpActive.TButton",
        background=PALETTE["accent_soft"],
        foreground=PALETTE["accent2"],
        bordercolor=PALETTE["accent"],
        borderwidth=1,
        relief="solid",
        padding=(6, 7),
        font=FONT_BADGE,
        focusthickness=0,
    )
    style.map(
        "OpActive.TButton",
        background=[("active", "#dbeafe")],
        foreground=[("active", PALETTE["accent2"])],
    )

    style.configure(
        "Icon.TButton",
        background=PALETTE["panel"],
        foreground=PALETTE["ink"],
        bordercolor=PALETTE["panel"],
        borderwidth=1,
        relief="flat",
        padding=(6, 5),
        font=FONT,
        focusthickness=0,
    )
    style.map(
        "Icon.TButton",
        background=[("active", PALETTE["surface2"]), ("pressed", PALETTE["border"])],
        foreground=[("active", PALETTE["accent"]), ("disabled", PALETTE["muted"])],
    )

    style.configure(
        "TEntry",
        fieldbackground="#ffffff",
        foreground=PALETTE["ink"],
        insertcolor=PALETTE["ink"],
        bordercolor=PALETTE["line"],
        lightcolor=PALETTE["line"],
        darkcolor=PALETTE["line"],
        padding=(7, 4),
    )
    style.map(
        "TEntry",
        bordercolor=[("focus", PALETTE["accent"])],
        lightcolor=[("focus", PALETTE["accent"])],
    )

    style.configure(
        "TCombobox",
        fieldbackground="#ffffff",
        background=PALETTE["surface"],
        foreground=PALETTE["ink"],
        bordercolor=PALETTE["line"],
        arrowcolor=PALETTE["muted"],
        padding=(7, 4),
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", "#ffffff")],
        bordercolor=[("focus", PALETTE["accent"])],
    )

    style.configure(
        "TCheckbutton",
        background=PALETTE["panel"],
        foreground=PALETTE["ink"],
        font=FONT,
        focusthickness=0,
    )
    style.map(
        "TCheckbutton",
        background=[("active", PALETTE["panel"])],
    )

    style.configure(
        "TNotebook",
        background=PALETTE["panel"],
        borderwidth=0,
        tabmargins=(2, 2, 2, 0),
    )
    style.configure(
        "TNotebook.Tab",
        background=PALETTE["surface"],
        foreground=PALETTE["muted"],
        padding=(12, 7),
        font=FONT_BOLD,
        borderwidth=0,
        focusthickness=0,
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", PALETTE["panel"]), ("active", PALETTE["surface2"])],
        foreground=[("selected", PALETTE["accent"]), ("active", PALETTE["ink"])],
    )

    style.configure("TSeparator", background=PALETTE["border"])
    style.configure(
        "Vertical.TScrollbar",
        background=PALETTE["surface2"],
        troughcolor=PALETTE["surface"],
        borderwidth=0,
        arrowcolor=PALETTE["muted"],
    )
    style.configure(
        "Horizontal.TScale",
        background=PALETTE["panel"],
        troughcolor=PALETTE["surface2"],
    )
    style.configure(
        "TProgressbar",
        background=PALETTE["accent"],
        troughcolor=PALETTE["surface2"],
        borderwidth=0,
    )
    style.configure(
        "Card.TLabelframe",
        background=PALETTE["panel"],
        bordercolor=PALETTE["border"],
    )
    style.configure(
        "Card.TLabelframe.Label",
        background=PALETTE["panel"],
        foreground=PALETTE["ink"],
        font=FONT_BOLD,
    )


def style_matplotlib_toolbar(toolbar, palette: dict | None = None) -> None:
    """Áp palette Light cho NavigationToolbar2Tk (widget tk thuần, không phải ttk)."""
    colors = palette or PALETTE
    bg = colors["panel"]
    fg = colors["ink"]
    active = colors["surface2"]
    border = colors["line"]
    for widget in toolbar.winfo_children():
        try:
            kind = widget.winfo_class()
            options = {
                "bg": bg,
                "activebackground": active,
                "highlightbackground": border,
            }
            if kind in ("Button", "Label", "Checkbutton"):
                options["fg"] = fg
                options["activeforeground"] = fg
            if kind == "Checkbutton":
                options["selectcolor"] = "#ffffff"
            widget.configure(**options)
        except (tk.TclError, AttributeError):
            continue


def simplify_matplotlib_toolbar(toolbar) -> None:
    """Ẩn các nút không cần: Save/Config/Back/Forward/Subplots; giữ Home/Pan/Zoom."""
    hidden = {"back", "forward", "subplots", "save", "configure", "customize"}
    for widget in toolbar.winfo_children():
        try:
            text = str(widget.cget("text")).strip().lower()
        except tk.TclError:
            continue
        if text in hidden:
            widget.pack_forget()


def icon_button(
    master: tk.Misc,
    image,
    command,
    tooltip: str = "",
    style: str = "Icon.TButton",
    **kwargs,
) -> ttk.Button:
    """Tạo button có icon và tooltip mượt."""
    btn = ttk.Button(master, image=image, command=command, style=style, **kwargs)
    btn._icon_ref = image  # giữ tham chiếu PhotoImage tránh bị GC
    if tooltip:
        _tooltip(btn, tooltip)
    return btn


def _tooltip(widget: tk.Misc, text: str) -> None:
    tip: dict[str, object] = {}

    def _create_window() -> None:
        tip.pop("after_id", None)
        if tip.get("window") is not None or not widget.winfo_exists():
            return
        window = tk.Toplevel(widget)
        window.wm_overrideredirect(True)
        window.configure(bg="#0f172a")
        label = tk.Label(
            window,
            text=text,
            background="#0f172a",
            foreground="#f8fafc",
            font=FONT_SMALL,
            padx=9,
            pady=5,
            relief="flat",
        )
        label.pack()
        window.update_idletasks()
        x = widget.winfo_rootx() + 6
        y = widget.winfo_rooty() + widget.winfo_height() + 6
        max_x = max(0, widget.winfo_screenwidth() - window.winfo_reqwidth() - 8)
        x = min(max(4, x), max_x)
        window.wm_geometry(f"+{x}+{y}")
        tip["window"] = window

    def show(_event=None) -> None:
        hide()
        tip["after_id"] = widget.after(250, _create_window)

    def hide(_event=None) -> None:
        after_id = tip.pop("after_id", None)
        if after_id is not None:
            try:
                widget.after_cancel(after_id)
            except tk.TclError:
                pass
        window = tip.pop("window", None)
        if window is not None:
            try:
                window.destroy()
            except tk.TclError:
                pass

    widget.bind("<Enter>", show, add="+")
    widget.bind("<Leave>", hide, add="+")
    widget.bind("<ButtonPress>", hide, add="+")
