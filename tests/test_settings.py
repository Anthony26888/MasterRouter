"""Tests cho cấu hình HOME/khu vực làm việc lưu bằng dialog Cài đặt."""

from __future__ import annotations

from pathlib import Path

from core import settings as settings_module
from core.coordinates import get_anchor, get_work_limits, reset_coordinates
from core.machine_state import get_home, set_home
from core.models import Operation, Params
from core.posts.mach3 import Mach3Post
from core.shapes import make_rectangle
from core.toolpath import plan_toolpaths


def test_settings_roundtrip_and_apply(tmp_path: Path, monkeypatch):
    path = tmp_path / "settings.json"
    monkeypatch.setattr(settings_module, "settings_path", lambda: path)
    values = dict(settings_module.DEFAULT_SETTINGS)
    values.update({
        "home_x": -111.0, "home_y": 22.0, "home_z": 28.0,
        "work_x_min": -300.0, "work_x_max": 10.0,
    })
    settings_module.save_settings(values)
    loaded = settings_module.load_settings()
    assert loaded["home_x"] == -111.0
    assert loaded["work_x_min"] == -300.0

    try:
        settings_module.apply_settings(loaded)
        assert get_home() == (-111.0, 22.0, 28.0)
        assert get_work_limits().x_min == -300.0
        assert settings_module.current_settings()["home_x"] == -111.0
    finally:
        reset_coordinates()


def test_mach3_footer_uses_runtime_home():
    original = get_home()
    try:
        set_home(-88.0, 12.0, 28.0)
        entity = make_rectangle(1, (-50.0, -50.0), 20.0, 20.0)
        plan = plan_toolpaths([entity], {1: Operation(1, "ON")}, Params())
        text = Mach3Post(Params()).render(plan)
        assert "G28 X-88. Y12." in text
    finally:
        set_home(*original)


def test_anchor_settings_roundtrip(tmp_path: Path, monkeypatch):
    path = tmp_path / "settings.json"
    monkeypatch.setattr(settings_module, "settings_path", lambda: path)
    values = dict(settings_module.DEFAULT_SETTINGS)
    values.update({
        "anchor_x": -42.5, "anchor_y": 8.25, "anchor_corner": "TR",
        "anchor_visible": False, "anchor_snap_tol": 2.0, "anchor_size_px": 8.0,
    })
    settings_module.save_settings(values)
    loaded = settings_module.load_settings()
    assert loaded["anchor_corner"] == "TR"
    assert loaded["anchor_visible"] is False
    try:
        settings_module.apply_settings(loaded)
        anchor = get_anchor()
        assert (anchor.x, anchor.y) == (-42.5, 8.25)
        assert anchor.corner == "TR"
        assert anchor.visible is False
        assert anchor.snap_tol == 2.0
        assert anchor.size_px == 8.0
        assert settings_module.current_settings()["anchor_corner"] == "TR"
    finally:
        reset_coordinates()
