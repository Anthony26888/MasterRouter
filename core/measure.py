"""Khoảng cách mm từ một hình đang kéo tới khung làm việc và hình lân cận."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

from .coordinates import WORK_LIMITS, SoftLimits

BBox = Tuple[float, float, float, float]  # x0, y0, x1, y1
GuideDirection = str  # "left" | "right" | "top" | "bottom"


@dataclass(frozen=True)
class Guide:
    """Một đường đo nét đứt theo một hướng."""

    direction: GuideDirection
    distance: float
    start: Tuple[float, float]
    end: Tuple[float, float]
    target_id: Optional[int] = None

    @property
    def outside(self) -> bool:
        """True khi hình đang tràn ra ngoài mốc (khoảng cách âm)."""
        return self.distance < -1e-6


def _overlap(a0: float, a1: float, b0: float, b1: float) -> bool:
    return min(a1, b1) - max(a0, b0) > 1e-6


def neighbor_guides(
    bbox: BBox,
    others: Dict[int, BBox],
) -> Dict[GuideDirection, Guide]:
    """Tìm hình gần nhất theo từng hướng khi dải chiều vuông góc chồng lấn."""
    x0, y0, x1, y1 = bbox
    result: Dict[GuideDirection, Guide] = {}
    for entity_id, (bx0, by0, bx1, by1) in others.items():
        if _overlap(y0, y1, by0, by1):
            if bx1 <= x0 + 1e-6:
                distance = x0 - bx1
                guide = Guide(
                    "left", distance, (bx1, (max(y0, by0) + min(y1, by1)) / 2.0),
                    (x0, (max(y0, by0) + min(y1, by1)) / 2.0), entity_id,
                )
                current = result.get("left")
                if current is None or distance < current.distance:
                    result["left"] = guide
            elif bx0 >= x1 - 1e-6:
                distance = bx0 - x1
                guide = Guide(
                    "right", distance, (x1, (max(y0, by0) + min(y1, by1)) / 2.0),
                    (bx0, (max(y0, by0) + min(y1, by1)) / 2.0), entity_id,
                )
                current = result.get("right")
                if current is None or distance < current.distance:
                    result["right"] = guide
        if _overlap(x0, x1, bx0, bx1):
            if by1 <= y0 + 1e-6:
                distance = y0 - by1
                guide = Guide(
                    "bottom", distance, ((max(x0, bx0) + min(x1, bx1)) / 2.0, by1),
                    ((max(x0, bx0) + min(x1, bx1)) / 2.0, y0), entity_id,
                )
                current = result.get("bottom")
                if current is None or distance < current.distance:
                    result["bottom"] = guide
            elif by0 >= y1 - 1e-6:
                distance = by0 - y1
                guide = Guide(
                    "top", distance, ((max(x0, bx0) + min(x1, bx1)) / 2.0, y1),
                    ((max(x0, bx0) + min(x1, bx1)) / 2.0, by0), entity_id,
                )
                current = result.get("top")
                if current is None or distance < current.distance:
                    result["top"] = guide
    return result


def frame_guides(
    bbox: BBox,
    limits: SoftLimits = WORK_LIMITS,
) -> Dict[GuideDirection, Guide]:
    """Khoảng cách từ bbox tới 4 cạnh khung làm việc; âm nếu tràn ra ngoài."""
    x0, y0, x1, y1 = bbox
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    return {
        "left": Guide("left", x0 - limits.x_min, (limits.x_min, cy), (x0, cy)),
        "right": Guide("right", limits.x_max - x1, (x1, cy), (limits.x_max, cy)),
        "bottom": Guide("bottom", y0 - limits.y_min, (cx, limits.y_min), (cx, y0)),
        "top": Guide("top", limits.y_max - y1, (cx, y1), (cx, limits.y_max)),
    }


def measure_guides(
    bbox: BBox,
    others: Iterable[Tuple[int, BBox]],
    limits: SoftLimits = WORK_LIMITS,
) -> List[Guide]:
    """Đủ tối đa 4 guide: ưu tiên hình lân cận, fallback về khung làm việc."""
    neighbors = neighbor_guides(bbox, dict(others))
    frame = frame_guides(bbox, limits)
    return [neighbors.get(direction, frame[direction])
            for direction in ("left", "right", "top", "bottom")]
