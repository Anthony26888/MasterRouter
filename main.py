"""Entry point: python main.py (works on macOS, Windows and Linux)."""

from __future__ import annotations

import logging
import sys
import traceback
from pathlib import Path

import matplotlib

matplotlib.use("TkAgg")

import tkinter as tk  # noqa: E402
from tkinter import messagebox  # noqa: E402

from ui.main_window import MainWindow  # noqa: E402


def setup_logging() -> None:
    """Ghi lỗi bất ngờ ra masterrouter.log cạnh ứng dụng."""
    path = Path(sys.argv[0]).resolve().parent / "masterrouter.log"
    logging.basicConfig(
        filename=str(path),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        encoding="utf-8",
    )


def _apply_logo(root: tk.Tk) -> None:
    """Gắn logo Master Router cho cửa sổ và taskbar."""
    path = None
    try:
        from ui.logo import logo_path

        path = logo_path()
    except Exception:  # pragma: no cover
        path = None
    if path is None:
        return
    try:
        from PIL import Image, ImageTk

        icon_image = ImageTk.PhotoImage(Image.open(path).resize((64, 64)))
        root.iconphoto(True, icon_image)
        root._logo_image = icon_image  # giữ tham chiếu tránh bị GC
    except Exception:  # pragma: no cover
        pass


def main() -> None:
    """Start the Tkinter event loop."""
    setup_logging()
    root = tk.Tk()
    root.title("Master Router")
    _apply_logo(root)
    try:
        MainWindow(root)
    except Exception as exc:  # noqa: BLE001
        logging.exception("Lỗi khởi động giao diện")
        messagebox.showerror("Lỗi khởi động", f"Không thể khởi động giao diện:\n{exc}")
        raise
    try:
        root.mainloop()
    except Exception:  # noqa: BLE001
        logging.error("Lỗi trong vòng lặp giao diện\n%s", traceback.format_exc())
        raise


if __name__ == "__main__":
    main()
