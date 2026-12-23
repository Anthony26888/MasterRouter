"""Tiện ích căn tâm/gốc toolpath theo một file NC Mastercam tham chiếu."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Sequence, Tuple

from .gcode_parser import Move, parse_file
from .geometry import entities_bbox
from .machine_state import reset_home
from .models import Entity, Point

Bounds = Tuple[float, float, float, float, float, float]  # x0,y0,z0,x1,y1,z1


@dataclass(frozen=True)
class SoftLimits:
    """Phạm vi chuyển động suy từ file Mastercam gốc (mm)."""

    x_min: float = -115.0
    x_max: float = 0.0
    y_min: float = -250.0
    y_max: float = 0.0
    z_min: float = -28.0
    z_max: float = 10.0  # G0 lùi dao Z10 là hợp lệ theo file gốc.

    def violations(self, bounds: Bounds) -> list[str]:
        x0, y0, z0, x1, y1, z1 = bounds
        messages = []
        if x0 < self.x_min - 1e-6 or x1 > self.x_max + 1e-6:
            messages.append(
                f"X {x0:.2f}..{x1:.2f} ngoài [{self.x_min:g}, {self.x_max:g}]"
            )
        if y0 < self.y_min - 1e-6 or y1 > self.y_max + 1e-6:
            messages.append(
                f"Y {y0:.2f}..{y1:.2f} ngoài [{self.y_min:g}, {self.y_max:g}]"
            )
        if z0 < self.z_min - 1e-6 or z1 > self.z_max + 1e-6:
            messages.append(
                f"Z {z0:.2f}..{z1:.2f} ngoài [{self.z_min:g}, {self.z_max:g}]"
            )
        return messages

    def violations_xy(self, bounds: Bounds) -> list[str]:
        """Chỉ kiểm tra X/Y; bỏ qua Z (ví dụ chiều cao lùi dao G0)."""
        x0, y0, _, x1, y1, _ = bounds
        messages = []
        if x0 < self.x_min - 1e-6 or x1 > self.x_max + 1e-6:
            messages.append(
                f"X {x0:.2f}..{x1:.2f} ngoài [{self.x_min:g}, {self.x_max:g}]"
            )
        if y0 < self.y_min - 1e-6 or y1 > self.y_max + 1e-6:
            messages.append(
                f"Y {y0:.2f}..{y1:.2f} ngoài [{self.y_min:g}, {self.y_max:g}]"
            )
        return messages


# Khung làm việc mặc định; có thể đổi runtime qua dialog Cài đặt.
_DEFAULT_WORK = SoftLimits(
    x_min=-200.0, x_max=0.0,
    y_min=-250.0, y_max=0.0,
    z_min=-28.0, z_max=0.0,
)
_WORK = _DEFAULT_WORK


def get_work_limits() -> SoftLimits:
    """Trả khung làm việc hiện tại."""
    return _WORK


def set_work_limits(limits: SoftLimits) -> None:
    """Cập nhật khung làm việc dùng cho canvas/cảnh báo/mô phỏng."""
    global _WORK
    _WORK = limits


def reset_coordinates() -> None:
    """Đưa HOME/khung về mặc định (hữu ích trong test)."""
    global _WORK
    reset_home()
    _WORK = _DEFAULT_WORK


HOME_X, HOME_Y, HOME_Z = (-200.0, 0.0, 28.0)
MASTERCAM_LIMITS = SoftLimits()
WORK_LIMITS = _DEFAULT_WORK


def work_area_bounds(limits: SoftLimits | None = None):
    """Bbox XY của khung làm việc hiện tại."""
    limits = limits or get_work_limits()
    return limits.x_min, limits.y_min, limits.x_max, limits.y_max


def center_entities_in_work_area(entities: Sequence[Entity],
                                 limits: SoftLimits | None = None) -> List[Entity]:
    """Trả bản sao entities đã dịch để bbox nằm đúng tâm khung làm việc."""
    limits = limits or get_work_limits()
    if not entities:
        return list(entities)
    dx, dy = center_work_area_offset(entities, limits)
    result: List[Entity] = []
    for entity in entities:
        center = None
        if entity.center is not None:
            center = (entity.center[0] + dx, entity.center[1] + dy)
        result.append(
            Entity(
                id=entity.id, layer=entity.layer,
                points=[(p[0] + dx, p[1] + dy) for p in entity.points],
                closed=entity.closed, source_type=entity.source_type,
                center=center, radius=entity.radius,
                start_angle=entity.start_angle, end_angle=entity.end_angle,
                is_circle=entity.is_circle, group_id=entity.group_id,
            )
        )
    return result


def moves_bounds(moves: Iterable[Move]) -> Bounds | None:
    """Bbox (X,Y,Z) của toàn bộ moves, hoặc None nếu rỗng."""
    points: list[Point] = []
    for move in moves:
        points.extend((move.start, move.end))
    if not points:
        return None
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    zs = [p[2] for p in points]
    return min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)


def nc_bounds(path: str | Path) -> Bounds | None:
    """Bbox của một file NC (dùng file Mastercam gốc làm chuẩn)."""
    program = parse_file(path)
    return moves_bounds(program.moves)


def center_offset(current: Bounds, reference: Bounds) -> Tuple[float, float]:
    """Trả (dx, dy) để đưa tâm XY hiện tại về đúng tâm XY tham chiếu."""
    cur_cx = (current[0] + current[3]) / 2.0
    cur_cy = (current[1] + current[4]) / 2.0
    ref_cx = (reference[0] + reference[3]) / 2.0
    ref_cy = (reference[1] + reference[4]) / 2.0
    return ref_cx - cur_cx, ref_cy - cur_cy


def work_area_center(limits: SoftLimits = MASTERCAM_LIMITS) -> Point:
    """Tâm của khung làm việc Mastercam."""
    return ((limits.x_min + limits.x_max) / 2.0,
            (limits.y_min + limits.y_max) / 2.0)


def center_work_area_offset(entities: Sequence[Entity],
                            limits: SoftLimits = MASTERCAM_LIMITS) -> Tuple[float, float]:
    """Offset đưa bbox bản vẽ về đúng tâm khung làm việc."""
    x0, y0, x1, y1 = entities_bbox(entities)
    cx, cy = work_area_center(limits)
    return cx - (x0 + x1) / 2.0, cy - (y0 + y1) / 2.0


def suggest_rotation(entities: Sequence[Entity], tool_dia: float = 5.0,
                     limits: SoftLimits = MASTERCAM_LIMITS) -> int:
    """Gợi ý 0 hoặc 90 độ để bbox (gồm bù dao) vừa khung làm việc nhất.

    Chỉ dùng để gợi ý trong UI; người dùng vẫn tự chọn góc áp dụng.
    """
    width = limits.x_max - limits.x_min
    height = limits.y_max - limits.y_min
    if width <= 0 or height <= 0:
        return 0

    def fits(bbox: Tuple[float, float, float, float]) -> bool:
        x0, y0, x1, y1 = bbox
        pad = max(0.0, tool_dia) / 2.0
        return ((x1 - x0) + 2 * pad <= width + 1e-6
                and (y1 - y0) + 2 * pad <= height + 1e-6)

    current = entities_bbox(entities)
    if fits(current):
        return 0
    x0, y0, x1, y1 = current
    rotated = (y0, x0, y1, x1)  # bbox sau khi xoay 90° quanh tâm
    return 90 if fits(rotated) else 0

