"""Cấu hình HOME và khung làm việc lưu tại ~/.masterrouter/settings.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from .coordinates import SoftLimits, get_work_limits, set_work_limits
from .machine_state import get_home, set_home

DEFAULT_SETTINGS: Dict[str, float] = {
    "home_x": -200.0,
    "home_y": 0.0,
    "home_z": 28.0,
    "work_x_min": -200.0,
    "work_x_max": 0.0,
    "work_y_min": -250.0,
    "work_y_max": 0.0,
    "work_z_min": -28.0,
    "work_z_max": 0.0,
}


def settings_path() -> Path:
    return Path.home() / ".masterrouter" / "settings.json"


def load_settings() -> Dict[str, float]:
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
        for key in DEFAULT_SETTINGS:
            try:
                data[key] = float(loaded[key])
            except (KeyError, TypeError, ValueError):
                pass
    return data


def save_settings(values: Dict[str, float]) -> Path:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    clean = {key: float(values.get(key, default))
             for key, default in DEFAULT_SETTINGS.items()}
    path.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def apply_settings(values: Dict[str, float]) -> None:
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


def current_settings() -> Dict[str, float]:
    """Trả settings hiện tại từ runtime coordinates."""
    hx, hy, hz = get_home()
    work = get_work_limits()
    return {
        "home_x": hx, "home_y": hy, "home_z": hz,
        "work_x_min": work.x_min, "work_x_max": work.x_max,
        "work_y_min": work.y_min, "work_y_max": work.y_max,
        "work_z_min": work.z_min, "work_z_max": work.z_max,
    }
