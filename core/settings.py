"""Cấu hình HOME, khu vực làm việc và điểm cố định lưu tại ~/.masterrouter/settings.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from .coordinates import (
    SoftLimits,
    get_anchor,
    get_work_limits,
    set_anchor,
    set_work_limits,
)
from .machine_state import get_home, set_home

DEFAULT_SETTINGS: Dict[str, Any] = {
    "home_x": -200.0,
    "home_y": 0.0,
    "home_z": 28.0,
    "work_x_min": -200.0,
    "work_x_max": 0.0,
    "work_y_min": -250.0,
    "work_y_max": 0.0,
    "work_z_min": -28.0,
    "work_z_max": 0.0,
    "anchor_x": -200.0,
    "anchor_y": 0.0,
    "anchor_corner": "BL",
    "anchor_visible": True,
    "anchor_snap_tol": 1.5,
    "anchor_size_px": 10.0,
}

ANCHOR_CORNERS = ("BL", "BR", "TL", "TR")
_NUMERIC_KEYS = {
    key for key, value in DEFAULT_SETTINGS.items()
    if isinstance(value, (int, float)) and not isinstance(value, bool)
}


def settings_path() -> Path:
    return Path.home() / ".masterrouter" / "settings.json"


def load_settings() -> Dict[str, Any]:
    """Đọc settings; trả default nếu file thiếu/hỏng."""
    data: Dict[str, Any] = dict(DEFAULT_SETTINGS)
    path = settings_path()
    if not path.exists():
        return data
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return data
    if isinstance(loaded, dict):
        for key, default in DEFAULT_SETTINGS.items():
            if key not in loaded:
                continue
            value = loaded[key]
            if key in _NUMERIC_KEYS:
                try:
                    data[key] = float(value)
                except (TypeError, ValueError):
                    pass
            elif key == "anchor_corner":
                if value in ANCHOR_CORNERS:
                    data[key] = str(value)
            elif isinstance(default, bool):
                data[key] = bool(value)
    return data


def save_settings(values: Dict[str, Any]) -> Path:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    clean: Dict[str, Any] = {}
    for key, default in DEFAULT_SETTINGS.items():
        if key in _NUMERIC_KEYS:
            clean[key] = float(values.get(key, default))
        elif key == "anchor_corner":
            corner = str(values.get(key, default))
            clean[key] = corner if corner in ANCHOR_CORNERS else str(default)
        elif isinstance(default, bool):
            clean[key] = bool(values.get(key, default))
    path.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def apply_settings(values: Dict[str, Any]) -> None:
    """Áp settings vào runtime coordinates."""
    set_home(
        float(values.get("home_x", DEFAULT_SETTINGS["home_x"])),
        float(values.get("home_y", DEFAULT_SETTINGS["home_y"])),
        float(values.get("home_z", DEFAULT_SETTINGS["home_z"])),
    )
    set_work_limits(SoftLimits(
        x_min=float(values.get("work_x_min", DEFAULT_SETTINGS["work_x_min"])),
        x_max=float(values.get("work_x_max", DEFAULT_SETTINGS["work_x_max"])),
        y_min=float(values.get("work_y_min", DEFAULT_SETTINGS["work_y_min"])),
        y_max=float(values.get("work_y_max", DEFAULT_SETTINGS["work_y_max"])),
        z_min=float(values.get("work_z_min", DEFAULT_SETTINGS["work_z_min"])),
        z_max=float(values.get("work_z_max", DEFAULT_SETTINGS["work_z_max"])),
    ))
    corner = str(values.get("anchor_corner", DEFAULT_SETTINGS["anchor_corner"]))
    set_anchor(
        float(values.get("anchor_x", DEFAULT_SETTINGS["anchor_x"])),
        float(values.get("anchor_y", DEFAULT_SETTINGS["anchor_y"])),
        corner if corner in ANCHOR_CORNERS else "BL",
        visible=bool(values.get("anchor_visible", DEFAULT_SETTINGS["anchor_visible"])),
        snap_tol=max(0.0, float(values.get(
            "anchor_snap_tol", DEFAULT_SETTINGS["anchor_snap_tol"]))),
        size_px=max(3.0, float(values.get(
            "anchor_size_px", DEFAULT_SETTINGS["anchor_size_px"]))),
    )


def current_settings() -> Dict[str, Any]:
    """Trả settings hiện tại từ runtime coordinates."""
    hx, hy, hz = get_home()
    work = get_work_limits()
    anchor = get_anchor()
    return {
        "home_x": hx, "home_y": hy, "home_z": hz,
        "work_x_min": work.x_min, "work_x_max": work.x_max,
        "work_y_min": work.y_min, "work_y_max": work.y_max,
        "work_z_min": work.z_min, "work_z_max": work.z_max,
        "anchor_x": anchor.x, "anchor_y": anchor.y,
        "anchor_corner": anchor.corner,
        "anchor_visible": anchor.visible,
        "anchor_snap_tol": anchor.snap_tol,
        "anchor_size_px": anchor.size_px,
    }
