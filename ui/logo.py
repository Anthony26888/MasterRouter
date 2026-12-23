"""Truy xuất logo Master Router cho cửa sổ Tk (source và PyInstaller)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional


def logo_path() -> Optional[Path]:
    """Trả về đường dẫn file PNG, hoặc None nếu không tìm thấy."""
    candidates = [
        Path(getattr(sys, "_MEIPASS", "")) / "ui" / "assets" / "logo_mr.png",
        Path(sys.argv[0]).resolve().parent / "ui" / "assets" / "logo_mr.png",
        Path(__file__).resolve().parent / "assets" / "logo_mr.png",
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


def photo_image(master, size: int = 48):
    """Tạo PhotoImage từ logo; trả None nếu thiếu PIL/file."""
    path = logo_path()
    if path is None:
        return None
    try:
        from PIL import Image, ImageTk

        image = Image.open(path).convert("RGBA")
        image = image.resize((size, size), Image.LANCZOS)
        return ImageTk.PhotoImage(image)
    except Exception:  # pragma: no cover - lỗi asset không làm crash app
        return None
