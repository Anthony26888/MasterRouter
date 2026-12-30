"""Pure geometry builders for user-created CAD shapes (mm)."""

from __future__ import annotations

import math
from typing import Optional, Sequence

from .models import Entity, Point

DEFAULT_DRAW_LAYER = "VE_TAY"


def next_entity_id(entities: Sequence[Entity]) -> int:
    """Return a unique positive integer id not used by ``entities``."""
    return max((entity.id for entity in entities), default=0) + 1


def _require_positive(value: float, label: str) -> float:
    num = float(value)
    if not math.isfinite(num) or num <= 0.0:
        raise ValueError(f"{label} phải lớn hơn 0.")
    return num


def make_line(
    entity_id: int,
    start: Point,
    length_mm: float,
    angle_deg: float = 0.0,
    layer: str = DEFAULT_DRAW_LAYER,
) -> Entity:
    """Create an open straight ``LINE`` entity from ``start``, length (mm) and angle (deg)."""
    length = _require_positive(length_mm, "Chiều dài")
    rad = math.radians(float(angle_deg))
    x0, y0 = float(start[0]), float(start[1])
    x1 = x0 + length * math.cos(rad)
    y1 = y0 + length * math.sin(rad)
    return Entity(
        id=entity_id,
        layer=layer,
        points=[(x0, y0), (x1, y1)],
        closed=False,
        source_type="LINE",
        group_id=entity_id,
    )


def _corner_origin(
    anchor: Point, width: float, height: float, anchor_mode: str
) -> Point:
    """Trả góc dưới-trái của bbox ứng với góc/điểm neo được chọn."""
    ax, ay = float(anchor[0]), float(anchor[1])
    if anchor_mode in ("corner", "bottom_left"):
        return ax, ay
    if anchor_mode == "top_left":
        return ax, ay - height
    if anchor_mode == "top_right":
        return ax - width, ay - height
    if anchor_mode == "bottom_right":
        return ax - width, ay
    return ax - width / 2.0, ay - height / 2.0


def make_rectangle(
    entity_id: int,
    anchor: Point,
    width_mm: float,
    height_mm: float,
    anchor_mode: str = "center",
    layer: str = DEFAULT_DRAW_LAYER,
) -> Entity:
    """Create a closed axis-aligned rectangle entity (mm)."""
    width = _require_positive(width_mm, "Chiều rộng")
    height = _require_positive(height_mm, "Chiều cao")
    x0, y0 = _corner_origin(anchor, width, height, anchor_mode)
    x1, y1 = x0 + width, y0 + height
    points: list[Point] = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    return Entity(
        id=entity_id,
        layer=layer,
        points=points,
        closed=True,
        source_type="LWPOLYLINE",
        group_id=entity_id,
    )


def make_square(
    entity_id: int,
    anchor: Point,
    side_mm: float,
    anchor_mode: str = "center",
    layer: str = DEFAULT_DRAW_LAYER,
) -> Entity:
    """Create a closed square entity of side ``side_mm``."""
    side = _require_positive(side_mm, "Cạnh hình vuông")
    return make_rectangle(
        entity_id, anchor, side, side, anchor_mode=anchor_mode, layer=layer
    )


def make_circle(
    entity_id: int,
    center: Point,
    diameter_mm: float,
    flatten_tol: float = 0.02,
    layer: str = DEFAULT_DRAW_LAYER,
) -> Entity:
    """Create a closed ``CIRCLE`` entity preserving center/radius for G2/G3 and drill."""
    diameter = _require_positive(diameter_mm, "Đường kính")
    radius = diameter / 2.0
    cx, cy = float(center[0]), float(center[1])
    tol = max(1e-4, min(float(flatten_tol), radius * 0.5))
    cos_arg = max(-1.0, min(1.0, 1.0 - tol / radius))
    step = 2.0 * math.acos(cos_arg) if radius > tol else math.pi / 12.0
    segments = max(48, min(720, int(math.ceil(2.0 * math.pi / max(step, 1e-4)))))
    points: list[Point] = []
    for index in range(segments):
        ang = 2.0 * math.pi * index / segments
        points.append((cx + radius * math.cos(ang), cy + radius * math.sin(ang)))
    points.append(points[0])
    return Entity(
        id=entity_id,
        layer=layer,
        points=points,
        closed=True,
        source_type="CIRCLE",
        center=(cx, cy),
        radius=radius,
        start_angle=0.0,
        end_angle=360.0,
        is_circle=True,
        group_id=entity_id,
    )


def make_triangle(
    entity_id: int,
    anchor: Point,
    base_mm: float,
    height_mm: Optional[float] = None,
    anchor_mode: str = "center",
    layer: str = DEFAULT_DRAW_LAYER,
) -> Entity:
    """Create a closed triangle (equilateral by default when ``height_mm`` is None)."""
    base = _require_positive(base_mm, "Cạnh đáy")
    if height_mm is None:
        height = base * math.sqrt(3.0) / 2.0
    else:
        height = _require_positive(height_mm, "Chiều cao")
    ax, ay = float(anchor[0]), float(anchor[1])
    if anchor_mode in ("corner", "bottom_left"):
        x0, y0 = ax, ay
    elif anchor_mode == "top_left":
        x0, y0 = ax, ay - height
    elif anchor_mode == "top_right":
        x0, y0 = ax - base, ay - height
    elif anchor_mode == "bottom_right":
        x0, y0 = ax - base, ay
    else:
        x0, y0 = ax - base / 2.0, ay - height / 3.0
    p0 = (x0, y0)
    p1 = (x0 + base, y0)
    p2 = (x0 + base / 2.0, y0 + height)
    return Entity(
        id=entity_id,
        layer=layer,
        points=[p0, p1, p2, p0],
        closed=True,
        source_type="LWPOLYLINE",
        group_id=entity_id,
    )


def make_hexagon(
    entity_id: int,
    center: Point,
    side_mm: float,
    flat_top: bool = True,
    layer: str = DEFAULT_DRAW_LAYER,
) -> Entity:
    """Create a closed regular hexagon centered at ``center`` with side ``side_mm``."""
    side = _require_positive(side_mm, "Cạnh lục giác")
    cx, cy = float(center[0]), float(center[1])
    offset_deg = 0.0 if flat_top else 30.0
    points: list[Point] = []
    for index in range(6):
        ang = math.radians(offset_deg + 60.0 * index)
        points.append((cx + side * math.cos(ang), cy + side * math.sin(ang)))
    points.append(points[0])
    return Entity(
        id=entity_id,
        layer=layer,
        points=points,
        closed=True,
        source_type="LWPOLYLINE",
        group_id=entity_id,
    )
