"""Shared fixtures for building small DXF files in tests."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence, Tuple

import ezdxf

from core.models import Params
from core.presets import machine_defaults

Point = Tuple[float, float]


def basic_params() -> Params:
    """Parameters matching the known-good machine file."""
    return machine_defaults()


def write_dxf(path: Path, segments: Sequence[Sequence[Point]]) -> Path:
    """Write a DXF with one LWPOLYLINE per supplied point sequence."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    for index, points in enumerate(segments):
        msp.add_lwpolyline(list(points), close=_is_closed(points), dxfattribs={"layer": str(index)})
    doc.saveas(str(path))
    return path


def _is_closed(points: Sequence[Point]) -> bool:
    from math import dist

    return len(points) > 2 and dist(points[0], points[-1]) < 1e-6


def rectangle(x0: float, y0: float, x1: float, y1: float):
    """Return a closed rectangle point sequence."""
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


def circle_points(cx: float, cy: float, radius: float, count: int = 64):
    """Return a closed polygon approximation of a circle."""
    import math

    return [
        (cx + radius * math.cos(2 * math.pi * i / count),
         cy + radius * math.sin(2 * math.pi * i / count))
        for i in range(count + 1)
    ]
