"""Trạng thái máy dùng chung, không import module khác để tránh circular import."""

from __future__ import annotations

_DEFAULT_HOME = (-200.0, 0.0, 28.0)
_HOME = list(_DEFAULT_HOME)


def get_home() -> tuple[float, float, float]:
    return float(_HOME[0]), float(_HOME[1]), float(_HOME[2])


def set_home(x: float, y: float, z: float) -> None:
    _HOME[0], _HOME[1], _HOME[2] = float(x), float(y), float(z)


def reset_home() -> None:
    _HOME[:] = _DEFAULT_HOME
