"""Bộ icon vector khử răng cưa (4x SSAA) render bằng Pillow.

Mỗi hàm trả về ``tk.PhotoImage`` có nền trong suốt để hòa hợp với mọi nền nút
(bình thường, hover, active, nút nhấn màu xanh). Cache theo ``(tên, kích_thước, màu)``.
"""

from __future__ import annotations

import math
from typing import Callable, Optional

try:
    import tkinter as tk
except Exception:  # pragma: no cover - chỉ dùng khi không có Tk.
    tk = None  # type: ignore[assignment]

try:
    from PIL import Image, ImageDraw
except Exception:  # pragma: no cover - Pillow là phụ thuộc bắt buộc.
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]

SCALE = 4
_RESAMPLE = (
    getattr(Image, "Resampling", Image).LANCZOS if Image is not None else None
)

_COLORS = {
    "ink": "#111827",
    "muted": "#64748b",
    "accent": "#2563eb",
    "success": "#16a34a",
    "danger": "#dc2626",
    "warning": "#d97706",
    "surface": "#ffffff",
    "white": "#ffffff",
    "out": "#e03131",
    "in": "#1971c2",
    "on": "#2f9e44",
    "cut": "#0f766e",
    "pocket": "#f08c00",
    "drill": "#9c36b5",
}

_ICON_CACHE: dict[tuple, object] = {}


def reset_icon_cache() -> None:
    """Xoá cache PhotoImage (gắn với Tk interpreter cũ, ví dụ trong test)."""
    _ICON_CACHE.clear()


def _color(name: str, color: Optional[str]) -> str:
    if color:
        return _COLORS.get(color, color)
    return _COLORS.get(name, "#111827")


def _tk_image(img: "Image.Image"):
    if tk is None:  # pragma: no cover
        return img
    from PIL import ImageTk

    return ImageTk.PhotoImage(img)


def _render_ssaa(size: int, color: str, draw_fn: Callable) -> "Image.Image":
    s = max(16, size * SCALE)
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    stroke = max(4, round(s * 0.085))
    draw_fn(d, s, color, stroke)
    if _RESAMPLE is not None:
        return img.resize((size, size), _RESAMPLE)
    return img.resize((size, size))


def _get_icon(func: Callable, size: int, color: str):
    root_id = id(getattr(tk, "_default_root", None)) if tk is not None else 0
    key = (root_id, func.__name__, size, color)
    hit = _ICON_CACHE.get(key)
    if hit is not None:
        return hit
    img = _render_ssaa(size, color, func)
    photo = _tk_image(img)
    _ICON_CACHE[key] = photo
    return photo


def _cap_line(d: "ImageDraw.ImageDraw", pts: list[tuple[float, float]], color: str, w: int) -> None:
    """Vẽ polyline có đầu tròn mịn ở mỗi đỉnh."""
    d.line(pts, fill=color, width=w, joint="curve")
    r = w / 2.0
    for x, y in pts:
        d.ellipse([x - r, y - r, x + r, y + r], fill=color)


def _arrow_head(
    d: "ImageDraw.ImageDraw",
    tip: tuple[float, float],
    angle_rad: float,
    length: float,
    color: str,
) -> None:
    """Vẽ đầu mũi tên tam giác cân hướng theo ``angle_rad``."""
    spread = 0.58
    x, y = tip
    p1 = (x - length * math.cos(angle_rad - spread), y - length * math.sin(angle_rad - spread))
    p2 = (x - length * math.cos(angle_rad + spread), y - length * math.sin(angle_rad + spread))
    d.polygon([tip, p1, p2], fill=color)


# ------------------------------------------------------------------ file & app


def _folder_open(d, s, color, w):
    d.rounded_rectangle(
        [s * 0.10, s * 0.20, s * 0.90, s * 0.84],
        radius=s * 0.08,
        outline=color,
        width=w,
    )
    # Tab thư mục phía trên trái
    d.polygon(
        [
            (s * 0.12, s * 0.34),
            (s * 0.12, s * 0.20),
            (s * 0.42, s * 0.20),
            (s * 0.50, s * 0.30),
            (s * 0.88, s * 0.30),
            (s * 0.88, s * 0.34),
        ],
        fill=None,
    )
    _cap_line(d, [(s * 0.12, s * 0.34), (s * 0.44, s * 0.34), (s * 0.52, s * 0.24), (s * 0.88, s * 0.24)], color, max(3, w - 1))
    # Nắp mở phía trước
    _cap_line(d, [(s * 0.10, s * 0.82), (s * 0.22, s * 0.46), (s * 0.92, s * 0.46), (s * 0.82, s * 0.82)], color, w)


def _document(d, s, color, w):
    pts = [
        (s * 0.22, s * 0.12),
        (s * 0.62, s * 0.12),
        (s * 0.80, s * 0.30),
        (s * 0.80, s * 0.88),
        (s * 0.22, s * 0.88),
        (s * 0.22, s * 0.12),
    ]
    _cap_line(d, pts, color, w)
    _cap_line(d, [(s * 0.60, s * 0.12), (s * 0.60, s * 0.32), (s * 0.80, s * 0.32)], color, max(3, w - 1))
    _cap_line(d, [(s * 0.34, s * 0.48), (s * 0.68, s * 0.48)], color, max(3, w - 1))
    _cap_line(d, [(s * 0.34, s * 0.64), (s * 0.68, s * 0.64)], color, max(3, w - 1))
    _cap_line(d, [(s * 0.34, s * 0.78), (s * 0.54, s * 0.78)], color, max(3, w - 1))


def _download(d, s, color, w):
    # Mũi tên xuống
    _cap_line(d, [(s * 0.50, s * 0.14), (s * 0.50, s * 0.62)], color, w)
    _cap_line(d, [(s * 0.32, s * 0.46), (s * 0.50, s * 0.65), (s * 0.68, s * 0.46)], color, w)
    # Khay nhận
    _cap_line(d, [(s * 0.16, s * 0.64), (s * 0.16, s * 0.84), (s * 0.84, s * 0.84), (s * 0.84, s * 0.64)], color, w)


def _save_preset(d, s, color, w):
    # Đĩa lưu / preset
    pts = [
        (s * 0.16, s * 0.14),
        (s * 0.70, s * 0.14),
        (s * 0.86, s * 0.30),
        (s * 0.86, s * 0.86),
        (s * 0.16, s * 0.86),
        (s * 0.16, s * 0.14),
    ]
    _cap_line(d, pts, color, w)
    d.rounded_rectangle([s * 0.30, s * 0.14, s * 0.64, s * 0.40], radius=s * 0.03, outline=color, width=max(3, w - 1))
    d.rounded_rectangle([s * 0.28, s * 0.56, s * 0.74, s * 0.86], radius=s * 0.03, outline=color, width=max(3, w - 1))


def _bolt(d, s, color, w):
    pts = [
        (s * 0.56, s * 0.08),
        (s * 0.22, s * 0.54),
        (s * 0.48, s * 0.54),
        (s * 0.42, s * 0.92),
        (s * 0.78, s * 0.44),
        (s * 0.52, s * 0.44),
    ]
    d.polygon(pts, fill=color)


def _toolpath(d, s, color, w):
    # Đường chạy dao CNC: biên ngoài + đường vào giữa + mũi dao
    d.rounded_rectangle([s * 0.14, s * 0.16, s * 0.86, s * 0.84], radius=s * 0.10, outline=color, width=w)
    _cap_line(d, [(s * 0.32, s * 0.66), (s * 0.32, s * 0.34), (s * 0.68, s * 0.34), (s * 0.68, s * 0.66)], color, max(3, w - 1))
    r = s * 0.09
    d.ellipse([s * 0.68 - r, s * 0.66 - r, s * 0.68 + r, s * 0.66 + r], fill=color)


def _view_in_ar(d, s, color, w):
    # Khối lập phương 3D isometric chuẩn
    cx, cy = s * 0.50, s * 0.50
    r = s * 0.40
    top = (cx, cy - r)
    tr = (cx + r * 0.866, cy - r * 0.5)
    br = (cx + r * 0.866, cy + r * 0.5)
    bot = (cx, cy + r)
    bl = (cx - r * 0.866, cy + r * 0.5)
    tl = (cx - r * 0.866, cy - r * 0.5)
    _cap_line(d, [top, tr, br, bot, bl, tl, top], color, w)
    _cap_line(d, [tl, (cx, cy), tr], color, max(3, w - 1))
    _cap_line(d, [(cx, cy), bot], color, max(3, w - 1))


def _view_2d(d, s, color, w):
    # Mặt phẳng 2D với trục XY
    d.rounded_rectangle([s * 0.24, s * 0.16, s * 0.84, s * 0.76], radius=s * 0.06, outline=color, width=w)
    _cap_line(d, [(s * 0.14, s * 0.16), (s * 0.14, s * 0.86), (s * 0.84, s * 0.86)], color, w)


def _top_view(d, s, color, w):
    # Nhìn thẳng từ trên xuống: khung vuông + vòng tròn tâm
    d.rounded_rectangle([s * 0.16, s * 0.16, s * 0.84, s * 0.84], radius=s * 0.08, outline=color, width=w)
    d.ellipse([s * 0.34, s * 0.34, s * 0.66, s * 0.66], outline=color, width=max(3, w - 1))
    r = s * 0.06
    d.ellipse([s * 0.5 - r, s * 0.5 - r, s * 0.5 + r, s * 0.5 + r], fill=color)


def _follow_tool(d, s, color, w):
    # Tâm ngắm bám dao
    d.ellipse([s * 0.22, s * 0.22, s * 0.78, s * 0.78], outline=color, width=w)
    r = s * 0.08
    d.ellipse([s * 0.5 - r, s * 0.5 - r, s * 0.5 + r, s * 0.5 + r], fill=color)
    _cap_line(d, [(s * 0.50, s * 0.08), (s * 0.50, s * 0.26)], color, w)
    _cap_line(d, [(s * 0.50, s * 0.74), (s * 0.50, s * 0.92)], color, w)
    _cap_line(d, [(s * 0.08, s * 0.50), (s * 0.26, s * 0.50)], color, w)
    _cap_line(d, [(s * 0.74, s * 0.50), (s * 0.92, s * 0.50)], color, w)


def _paths(d, s, color, w):
    # Đường dao gấp khúc có điểm nút
    pts = [(s * 0.16, s * 0.76), (s * 0.38, s * 0.28), (s * 0.64, s * 0.68), (s * 0.84, s * 0.24)]
    _cap_line(d, pts, color, w)
    r = s * 0.075
    for px, py in (pts[0], pts[-1]):
        d.ellipse([px - r, py - r, px + r, py + r], fill=color)


def _code(d, s, color, w):
    # Biểu tượng </> G-code
    _cap_line(d, [(s * 0.34, s * 0.30), (s * 0.14, s * 0.50), (s * 0.34, s * 0.70)], color, w)
    _cap_line(d, [(s * 0.66, s * 0.30), (s * 0.86, s * 0.50), (s * 0.66, s * 0.70)], color, w)
    _cap_line(d, [(s * 0.56, s * 0.22), (s * 0.44, s * 0.78)], color, max(3, w - 1))


def _settings(d, s, color, w):
    # Bánh răng 8 răng
    cx = cy = s * 0.50
    r_in = s * 0.15
    r_mid = s * 0.31
    r_out = s * 0.42
    d.ellipse([cx - r_in, cy - r_in, cx + r_in, cy + r_in], outline=color, width=w)
    d.ellipse([cx - r_mid, cy - r_mid, cx + r_mid, cy + r_mid], outline=color, width=w)
    for i in range(8):
        ang = i * math.pi / 4.0
        x1 = cx + (r_mid - w * 0.3) * math.cos(ang)
        y1 = cy + (r_mid - w * 0.3) * math.sin(ang)
        x2 = cx + r_out * math.cos(ang)
        y2 = cy + r_out * math.sin(ang)
        _cap_line(d, [(x1, y1), (x2, y2)], color, max(w, round(s * 0.11)))


def _sliders(d, s, color, w):
    # 3 thanh trượt cho tab Thông số
    rows = [(0.26, 0.36), (0.50, 0.66), (0.74, 0.44)]
    r = s * 0.085
    for y, kx in rows:
        _cap_line(d, [(s * 0.14, s * y), (s * 0.86, s * y)], color, max(3, w - 1))
        d.ellipse([s * kx - r, s * y - r, s * kx + r, s * y + r], fill=color)


def _cut(d, s, color, w):
    # Mũi phay CNC đang cắt đường phẳng
    _cap_line(d, [(s * 0.34, s * 0.14), (s * 0.66, s * 0.14), (s * 0.66, s * 0.54), (s * 0.50, s * 0.72), (s * 0.34, s * 0.54), (s * 0.34, s * 0.14)], color, w)
    _cap_line(d, [(s * 0.36, s * 0.32), (s * 0.64, s * 0.44)], color, max(3, w - 1))
    _cap_line(d, [(s * 0.14, s * 0.84), (s * 0.86, s * 0.84)], color, w)


# ------------------------------------------------------------------ CNC operations


def _op_out(d, s, color, w):
    # Hình vuông trong + vòng offset ngoài
    d.rounded_rectangle([s * 0.30, s * 0.30, s * 0.70, s * 0.70], radius=s * 0.04, outline=color, width=max(3, w - 2))
    d.rounded_rectangle([s * 0.14, s * 0.14, s * 0.86, s * 0.86], radius=s * 0.10, outline=color, width=w)


def _op_in(d, s, color, w):
    # Khung ngoài + vòng offset cắt trong
    d.rounded_rectangle([s * 0.14, s * 0.14, s * 0.86, s * 0.86], radius=s * 0.06, outline=color, width=max(3, w - 2))
    d.rounded_rectangle([s * 0.31, s * 0.31, s * 0.69, s * 0.69], radius=s * 0.08, outline=color, width=w)


def _op_on(d, s, color, w):
    # Chạy đúng trên đường nét
    _cap_line(d, [(s * 0.14, s * 0.78), (s * 0.50, s * 0.24), (s * 0.86, s * 0.78)], color, w)
    r = s * 0.10
    d.ellipse([s * 0.50 - r, s * 0.24 - r, s * 0.50 + r, s * 0.24 + r], fill=color)


def _op_cut(d, s, color, w):
    # Mũi phay hạ một lần rồi chạy liên tục theo nét
    _cap_line(d, [(s * 0.14, s * 0.72), (s * 0.34, s * 0.52), (s * 0.50, s * 0.34),
                  (s * 0.66, s * 0.52), (s * 0.86, s * 0.72)], color, w)
    r = s * 0.08
    d.ellipse([s * 0.14 - r, s * 0.72 - r, s * 0.14 + r, s * 0.72 + r], fill=color)
    _cap_line(d, [(s * 0.50, s * 0.20), (s * 0.50, s * 0.10)], color, max(3, w - 1))


def _op_pocket(d, s, color, w):
    # Các vòng lồng nhau khoét lòng
    d.rounded_rectangle([s * 0.14, s * 0.14, s * 0.86, s * 0.86], radius=s * 0.08, outline=color, width=w)
    d.rounded_rectangle([s * 0.29, s * 0.29, s * 0.71, s * 0.71], radius=s * 0.06, outline=color, width=max(3, w - 2))
    d.rounded_rectangle([s * 0.43, s * 0.43, s * 0.57, s * 0.57], radius=s * 0.03, fill=color)


def _op_drill(d, s, color, w):
    # Tâm khoan
    d.ellipse([s * 0.22, s * 0.22, s * 0.78, s * 0.78], outline=color, width=w)
    r = s * 0.12
    d.ellipse([s * 0.50 - r, s * 0.50 - r, s * 0.50 + r, s * 0.50 + r], fill=color)
    _cap_line(d, [(s * 0.50, s * 0.08), (s * 0.50, s * 0.22)], color, w)
    _cap_line(d, [(s * 0.50, s * 0.78), (s * 0.50, s * 0.92)], color, w)
    _cap_line(d, [(s * 0.08, s * 0.50), (s * 0.22, s * 0.50)], color, w)
    _cap_line(d, [(s * 0.78, s * 0.50), (s * 0.92, s * 0.50)], color, w)


# ------------------------------------------------------------------ actions & playback


def _layers(d, s, color, w):
    # 3 lớp xếp chồng
    top = [(s * 0.50, s * 0.14), (s * 0.86, s * 0.34), (s * 0.50, s * 0.54), (s * 0.14, s * 0.34), (s * 0.50, s * 0.14)]
    _cap_line(d, top, color, w)
    _cap_line(d, [(s * 0.14, s * 0.52), (s * 0.50, s * 0.72), (s * 0.86, s * 0.52)], color, w)
    _cap_line(d, [(s * 0.14, s * 0.70), (s * 0.50, s * 0.90), (s * 0.86, s * 0.70)], color, w)


def _check(d, s, color, w):
    _cap_line(d, [(s * 0.18, s * 0.52), (s * 0.40, s * 0.74), (s * 0.84, s * 0.26)], color, w)


def _clear(d, s, color, w):
    d.rounded_rectangle([s * 0.16, s * 0.16, s * 0.84, s * 0.84], radius=s * 0.08, outline=color, width=max(3, w - 1))
    _cap_line(d, [(s * 0.36, s * 0.36), (s * 0.64, s * 0.64)], color, w)
    _cap_line(d, [(s * 0.64, s * 0.36), (s * 0.36, s * 0.64)], color, w)


def _rotate(d, s, color, w):
    box = [s * 0.18, s * 0.18, s * 0.82, s * 0.82]
    d.arc(box, start=-60, end=230, fill=color, width=w)
    tip = (s * 0.78, s * 0.36)
    _arrow_head(d, tip, math.radians(65), s * 0.20, color)


def _reset(d, s, color, w):
    box = [s * 0.18, s * 0.18, s * 0.82, s * 0.82]
    d.arc(box, start=-45, end=245, fill=color, width=w)
    tip = (s * 0.24, s * 0.36)
    _arrow_head(d, tip, math.radians(125), s * 0.20, color)


def _target(d, s, color, w):
    d.ellipse([s * 0.20, s * 0.20, s * 0.80, s * 0.80], outline=color, width=w)
    d.ellipse([s * 0.36, s * 0.36, s * 0.64, s * 0.64], outline=color, width=max(3, w - 1))
    _cap_line(d, [(s * 0.50, s * 0.08), (s * 0.50, s * 0.30)], color, w)
    _cap_line(d, [(s * 0.50, s * 0.70), (s * 0.50, s * 0.92)], color, w)
    _cap_line(d, [(s * 0.08, s * 0.50), (s * 0.30, s * 0.50)], color, w)
    _cap_line(d, [(s * 0.70, s * 0.50), (s * 0.92, s * 0.50)], color, w)


def _play_arrow(d, s, color, w):
    d.polygon([(s * 0.28, s * 0.18), (s * 0.28, s * 0.82), (s * 0.82, s * 0.50)], fill=color)


def _pause(d, s, color, w):
    d.rounded_rectangle([s * 0.24, s * 0.20, s * 0.42, s * 0.80], radius=s * 0.04, fill=color)
    d.rounded_rectangle([s * 0.58, s * 0.20, s * 0.76, s * 0.80], radius=s * 0.04, fill=color)


def _prev_step(d, s, color, w):
    _cap_line(d, [(s * 0.24, s * 0.22), (s * 0.24, s * 0.78)], color, w)
    d.polygon([(s * 0.76, s * 0.22), (s * 0.76, s * 0.78), (s * 0.36, s * 0.50)], fill=color)


def _next_step(d, s, color, w):
    d.polygon([(s * 0.24, s * 0.22), (s * 0.24, s * 0.78), (s * 0.64, s * 0.50)], fill=color)
    _cap_line(d, [(s * 0.76, s * 0.22), (s * 0.76, s * 0.78)], color, w)


def _restart_alt(d, s, color, w):
    box = [s * 0.18, s * 0.18, s * 0.82, s * 0.82]
    d.arc(box, start=0, end=270, fill=color, width=w)
    tip = (s * 0.76, s * 0.30)
    _arrow_head(d, tip, math.radians(35), s * 0.20, color)


def _help(d, s, color, w):
    d.ellipse([s * 0.12, s * 0.12, s * 0.88, s * 0.88], outline=color, width=w)
    d.arc([s * 0.36, s * 0.26, s * 0.64, s * 0.52], start=180, end=30, fill=color, width=max(3, w - 1))
    _cap_line(d, [(s * 0.50, s * 0.50), (s * 0.50, s * 0.60)], color, max(3, w - 1))
    r = max(3, w * 0.65)
    d.ellipse([s * 0.50 - r, s * 0.72 - r, s * 0.50 + r, s * 0.72 + r], fill=color)


def _info(d, s, color, w):
    d.ellipse([s * 0.12, s * 0.12, s * 0.88, s * 0.88], outline=color, width=w)
    r = max(3, w * 0.65)
    d.ellipse([s * 0.50 - r, s * 0.30 - r, s * 0.50 + r, s * 0.30 + r], fill=color)
    _cap_line(d, [(s * 0.50, s * 0.45), (s * 0.50, s * 0.72)], color, w)


def _warning(d, s, color, w):
    _cap_line(d, [(s * 0.50, s * 0.14), (s * 0.88, s * 0.84), (s * 0.12, s * 0.84), (s * 0.50, s * 0.14)], color, w)
    _cap_line(d, [(s * 0.50, s * 0.38), (s * 0.50, s * 0.58)], color, max(3, w - 1))
    r = max(3, w * 0.60)
    d.ellipse([s * 0.50 - r, s * 0.71 - r, s * 0.50 + r, s * 0.71 + r], fill=color)


def _home(d, s, color, w):
    _cap_line(d, [(s * 0.14, s * 0.48), (s * 0.50, s * 0.16), (s * 0.86, s * 0.48)], color, w)
    _cap_line(d, [(s * 0.24, s * 0.42), (s * 0.24, s * 0.84), (s * 0.76, s * 0.84), (s * 0.76, s * 0.42)], color, w)


def _search(d, s, color, w):
    d.ellipse([s * 0.16, s * 0.16, s * 0.66, s * 0.66], outline=color, width=w)
    _cap_line(d, [(s * 0.60, s * 0.60), (s * 0.86, s * 0.86)], color, w)


def _close(d, s, color, w):
    _cap_line(d, [(s * 0.24, s * 0.24), (s * 0.76, s * 0.76)], color, w)
    _cap_line(d, [(s * 0.76, s * 0.24), (s * 0.24, s * 0.76)], color, w)


def _grid_view(d, s, color, w):
    d.rounded_rectangle([s * 0.14, s * 0.14, s * 0.44, s * 0.44], radius=s * 0.05, outline=color, width=w)
    d.rounded_rectangle([s * 0.56, s * 0.14, s * 0.86, s * 0.44], radius=s * 0.05, outline=color, width=w)
    d.rounded_rectangle([s * 0.14, s * 0.56, s * 0.44, s * 0.86], radius=s * 0.05, outline=color, width=w)
    d.rounded_rectangle([s * 0.56, s * 0.56, s * 0.86, s * 0.86], radius=s * 0.05, outline=color, width=w)


def _map(d, s, color, w):
    pts = [
        (s * 0.14, s * 0.24),
        (s * 0.38, s * 0.16),
        (s * 0.62, s * 0.24),
        (s * 0.86, s * 0.16),
        (s * 0.86, s * 0.76),
        (s * 0.62, s * 0.84),
        (s * 0.38, s * 0.76),
        (s * 0.14, s * 0.84),
        (s * 0.14, s * 0.24),
    ]
    _cap_line(d, pts, color, w)
    _cap_line(d, [(s * 0.38, s * 0.16), (s * 0.38, s * 0.76)], color, max(3, w - 1))
    _cap_line(d, [(s * 0.62, s * 0.24), (s * 0.62, s * 0.84)], color, max(3, w - 1))


def _chevron_down(d, s, color, w):
    _cap_line(d, [(s * 0.22, s * 0.36), (s * 0.50, s * 0.66), (s * 0.78, s * 0.36)], color, w)


def _chevron_up(d, s, color, w):
    _cap_line(d, [(s * 0.22, s * 0.64), (s * 0.50, s * 0.34), (s * 0.78, s * 0.64)], color, w)


def _zoom_in(d, s, color, w):
    d.ellipse([s * 0.14, s * 0.14, s * 0.68, s * 0.68], outline=color, width=w)
    _cap_line(d, [(s * 0.61, s * 0.61), (s * 0.86, s * 0.86)], color, w)
    _cap_line(d, [(s * 0.41, s * 0.28), (s * 0.41, s * 0.54)], color, max(3, w - 1))
    _cap_line(d, [(s * 0.28, s * 0.41), (s * 0.54, s * 0.41)], color, max(3, w - 1))


def _zoom_out(d, s, color, w):
    d.ellipse([s * 0.14, s * 0.14, s * 0.68, s * 0.68], outline=color, width=w)
    _cap_line(d, [(s * 0.61, s * 0.61), (s * 0.86, s * 0.86)], color, w)
    _cap_line(d, [(s * 0.28, s * 0.41), (s * 0.54, s * 0.41)], color, max(3, w - 1))


def _zoom_fit(d, s, color, w):
    # Bốn góc thu phóng vừa khung
    _cap_line(d, [(s * 0.16, s * 0.34), (s * 0.16, s * 0.16), (s * 0.34, s * 0.16)], color, w)
    _cap_line(d, [(s * 0.66, s * 0.16), (s * 0.84, s * 0.16), (s * 0.84, s * 0.34)], color, w)
    _cap_line(d, [(s * 0.16, s * 0.66), (s * 0.16, s * 0.84), (s * 0.34, s * 0.84)], color, w)
    _cap_line(d, [(s * 0.66, s * 0.84), (s * 0.84, s * 0.84), (s * 0.84, s * 0.66)], color, w)
    d.rounded_rectangle([s * 0.35, s * 0.35, s * 0.65, s * 0.65], radius=s * 0.04, outline=color, width=max(3, w - 1))


def _pan(d, s, color, w):
    _cap_line(d, [(s * 0.50, s * 0.14), (s * 0.50, s * 0.86)], color, max(3, w - 1))
    _cap_line(d, [(s * 0.14, s * 0.50), (s * 0.86, s * 0.50)], color, max(3, w - 1))
    _cap_line(d, [(s * 0.38, s * 0.24), (s * 0.50, s * 0.12), (s * 0.62, s * 0.24)], color, max(3, w - 1))
    _cap_line(d, [(s * 0.38, s * 0.76), (s * 0.50, s * 0.88), (s * 0.62, s * 0.76)], color, max(3, w - 1))
    _cap_line(d, [(s * 0.24, s * 0.38), (s * 0.12, s * 0.50), (s * 0.24, s * 0.62)], color, max(3, w - 1))
    _cap_line(d, [(s * 0.76, s * 0.38), (s * 0.88, s * 0.50), (s * 0.76, s * 0.62)], color, max(3, w - 1))


def _draw_pen(d, s, color, w):
    _cap_line(d, [(s * 0.20, s * 0.80), (s * 0.28, s * 0.56), (s * 0.70, s * 0.14), (s * 0.86, s * 0.30), (s * 0.44, s * 0.72), (s * 0.20, s * 0.80)], color, w)
    _cap_line(d, [(s * 0.60, s * 0.24), (s * 0.76, s * 0.40)], color, max(3, w - 1))


def _shape_line(d, s, color, w):
    _cap_line(d, [(s * 0.20, s * 0.80), (s * 0.80, s * 0.20)], color, w)
    r = s * 0.09
    d.ellipse([s * 0.20 - r, s * 0.80 - r, s * 0.20 + r, s * 0.80 + r], fill=color)
    d.ellipse([s * 0.80 - r, s * 0.20 - r, s * 0.80 + r, s * 0.20 + r], fill=color)


def _shape_square(d, s, color, w):
    d.rounded_rectangle([s * 0.18, s * 0.18, s * 0.82, s * 0.82], radius=s * 0.05, outline=color, width=w)


def _shape_rect(d, s, color, w):
    d.rounded_rectangle([s * 0.12, s * 0.26, s * 0.88, s * 0.74], radius=s * 0.05, outline=color, width=w)


def _shape_circle(d, s, color, w):
    d.ellipse([s * 0.16, s * 0.16, s * 0.84, s * 0.84], outline=color, width=w)
    r = s * 0.06
    d.ellipse([s * 0.50 - r, s * 0.50 - r, s * 0.50 + r, s * 0.50 + r], fill=color)


def _shape_triangle(d, s, color, w):
    pts = [(s * 0.50, s * 0.16), (s * 0.86, s * 0.82), (s * 0.14, s * 0.82), (s * 0.50, s * 0.16)]
    _cap_line(d, pts, color, w)


def _shape_hexagon(d, s, color, w):
    cx = cy = s * 0.50
    r = s * 0.37
    pts = [(cx + r * math.cos(math.radians(60 * i)), cy + r * math.sin(math.radians(60 * i))) for i in range(7)]
    _cap_line(d, pts, color, w)


def _trash(d, s, color, w):
    _cap_line(d, [(s * 0.18, s * 0.26), (s * 0.82, s * 0.26)], color, w)
    _cap_line(d, [(s * 0.38, s * 0.26), (s * 0.38, s * 0.14), (s * 0.62, s * 0.14), (s * 0.62, s * 0.26)], color, max(3, w - 1))
    _cap_line(d, [(s * 0.26, s * 0.26), (s * 0.30, s * 0.86), (s * 0.70, s * 0.86), (s * 0.74, s * 0.26)], color, w)
    _cap_line(d, [(s * 0.43, s * 0.42), (s * 0.43, s * 0.72)], color, max(3, w - 1))
    _cap_line(d, [(s * 0.57, s * 0.42), (s * 0.57, s * 0.72)], color, max(3, w - 1))


def _undo(d, s, color, w):
    box = [s * 0.20, s * 0.24, s * 0.82, s * 0.84]
    d.arc(box, start=-145, end=90, fill=color, width=w)
    tip = (s * 0.20, s * 0.42)
    _arrow_head(d, tip, math.radians(150), s * 0.20, color)


_ICONS: dict[str, Callable] = {
    "folder": _folder_open,
    "folder_open": _folder_open,
    "document": _document,
    "project": _document,
    "download": _download,
    "save": _download,
    "save_preset": _save_preset,
    "bolt": _bolt,
    "export_nc": _bolt,
    "toolpath": _toolpath,
    "preview": _toolpath,
    "view_in_ar": _view_in_ar,
    "view_3d": _view_in_ar,
    "view_2d": _view_2d,
    "top_view": _top_view,
    "follow_tool": _follow_tool,
    "paths": _paths,
    "code": _code,
    "settings": _settings,
    "sliders": _sliders,
    "cut": _cut,
    "op_out": _op_out,
    "op_in": _op_in,
    "op_on": _op_on,
    "op_cut": _op_cut,
    "op_pocket": _op_pocket,
    "op_drill": _op_drill,
    "layers": _layers,
    "check": _check,
    "clear": _clear,
    "rotate": _rotate,
    "reset": _reset,
    "target": _target,
    "play_arrow": _play_arrow,
    "play": _play_arrow,
    "pause": _pause,
    "prev_step": _prev_step,
    "next_step": _next_step,
    "restart_alt": _restart_alt,
    "restart": _restart_alt,
    "replay": _restart_alt,
    "help": _help,
    "info": _info,
    "warning": _warning,
    "home": _home,
    "search": _search,
    "close": _close,
    "grid_view": _grid_view,
    "map": _map,
    "chevron_down": _chevron_down,
    "chevron_up": _chevron_up,
    "zoom_in": _zoom_in,
    "zoom_out": _zoom_out,
    "zoom_fit": _zoom_fit,
    "pan": _pan,
    "draw": _draw_pen,
    "shape_line": _shape_line,
    "shape_square": _shape_square,
    "shape_rect": _shape_rect,
    "shape_circle": _shape_circle,
    "shape_triangle": _shape_triangle,
    "shape_hexagon": _shape_hexagon,
    "trash": _trash,
    "undo": _undo,
}


def icon(name: str, size: int = 20, color: Optional[str] = None):
    """Trả về PhotoImage cho icon ``name``, size và màu.

    Nếu tên không tồn tại, trả về icon tài liệu mặc định (tránh crash UI).
    """
    resolved = _color("ink", color)
    func = _ICONS.get(name, _ICONS["document"])
    return _get_icon(func, size, resolved)


if __name__ == "__main__":  # pragma: no cover - xem nhanh icon khi chạy file.
    root = tk.Tk()
    root.title("Icons preview")
    names = list(_ICONS)
    for index, name in enumerate(names):
        photo = icon(name, 24)
        btn = tk.Button(root, image=photo, text=name, compound="top", width=84, height=64)
        btn.image = photo
        btn.grid(row=index // 7, column=index % 7, padx=4, pady=4)
    root.mainloop()
