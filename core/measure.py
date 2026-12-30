"""Khoảng cách mm từ một hình đang kéo tới khung làm việc và hình lân cận."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from shapely.geometry import LineString, MultiPolygon, Polygon
from shapely.geometry import Point as ShapelyPoint
from shapely.ops import nearest_points

from .coordinates import WORK_LIMITS, SoftLimits
from .models import Entity, Point

BBox = Tuple[float, float, float, float]  # x0, y0, x1, y1
GuideDirection = str  # "left" | "right" | "top" | "bottom"


@dataclass(frozen=True)
class GapGuide:
    """Khoảng cách hở giữa mép hình đang kéo và mép nét lân cận.

    Hai điểm ``start``/``end`` nằm trên **mặt thật** của nét (bám theo cung tròn,
    không dùng bbox) nên số mm đúng với hình cong. ``inside=True`` khi nét
    lân cận bao quanh hình đang kéo (đó là "nét ngoài", ví dụ biên bao lỗ).
    """

    distance: float
    start: Tuple[float, float]
    end: Tuple[float, float]
    target_id: Optional[int] = None
    direction: GuideDirection = "left"
    inside: bool = False

    @property
    def outside(self) -> bool:
        """True khi hình đang kéo tràn ra ngoài mép nét lân cận."""
        return self.distance < -1e-6


def entity_polygon(entity: Entity) -> Optional[Polygon]:
    """Dựng polygon từ nét **khép kín**; None nếu nét hở hoặc diện tích ~ 0."""
    if not entity.closed:
        return None
    points = [(float(p[0]), float(p[1])) for p in entity.points]
    if len(points) < 3:
        return None
    if points[0] != points[-1]:
        points = points + [points[0]]
    polygon = Polygon(points)
    if not polygon.is_valid:
        polygon = polygon.buffer(0)
    if polygon.is_empty or not isinstance(polygon, Polygon):
        return None
    if polygon.area <= 1e-6:
        return None
    return polygon


def entity_lines(entity: Entity) -> List[LineString]:
    """Các đoạn thẳng của nét **hở** (dùng đo khoảng cách tới cạnh đã tách)."""
    if entity.closed:
        return []
    points = [(float(p[0]), float(p[1])) for p in entity.points]
    result: List[LineString] = []
    for start, end in zip(points, points[1:]):
        if start == end:
            continue
        result.append(LineString([start, end]))
    return result


def closed_polygons(
    entities: Sequence[Entity],
) -> List[Tuple[int, Polygon]]:
    """Danh sách (id, polygon) của các nét khép kín dùng để đo khe hở."""
    result: List[Tuple[int, Polygon]] = []
    for entity in entities:
        polygon = entity_polygon(entity)
        if polygon is not None:
            result.append((entity.id, polygon))
    return result


def _direction_between(a: Point, b: Point) -> GuideDirection:
    """Hướng chính giữa 2 điểm đo."""
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    if abs(dx) >= abs(dy):
        return "right" if dx > 0 else "left"
    return "top" if dy > 0 else "bottom"


def _nearest_pair(
    moving: Polygon, other,
) -> Tuple[float, Point, Point]:
    """Khoảng cách tối thiểu và 2 điểm gần nhất trên mặt thật.

    Với nét khép kín đo tới **biên** của nét: nếu hình đang kéo nằm trong lỗ
    của nét ngoài thì khoảng cách chính là bề dày tường còn lại.
    """
    target = other.boundary if isinstance(other, Polygon) else other
    first, second = nearest_points(moving, target)
    distance = first.distance(second)
    return (
        distance,
        (float(first.x), float(first.y)),
        (float(second.x), float(second.y)),
    )


def directional_gaps(
    moving: Polygon, target, entity_id: Optional[int] = None,
    inside: bool = False, ray_length: float = 1000.0,
) -> List[GapGuide]:
    """Khe hở theo **4 hướng** từ trung điểm cạnh hình đang kéo ra ngoài.

    Mỗi hướng phóng một tia vuông góc từ trung điểm cạnh tương ứng; khoảng
    cách = độ dài tia tới điểm giao đầu tiên với mép nét lân cận. Hướng không
    có giao thì bỏ qua (nét lân cận nằm hẳn sang bên kia).
    """
    x0, y0, x1, y1 = moving.bounds
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    probes = (
        ("left", (x0, cy), (-1.0, 0.0)),
        ("right", (x1, cy), (1.0, 0.0)),
        ("bottom", (cx, y0), (0.0, -1.0)),
        ("top", (cx, y1), (0.0, 1.0)),
    )
    result: List[GapGuide] = []
    for direction, (px, py), (ux, uy) in probes:
        ray = LineString([
            (px, py), (px + ux * ray_length, py + uy * ray_length),
        ])
        intersection = ray.intersection(target)
        if intersection.is_empty:
            continue
        parts = list(getattr(intersection, "geoms", [intersection]))
        origin = ShapelyPoint(px, py)
        hit = min(parts, key=lambda geom: geom.distance(origin))
        result.append(GapGuide(
            distance=origin.distance(hit),
            start=(px, py),
            end=(float(hit.x), float(hit.y)),
            target_id=entity_id,
            direction=direction,
            inside=inside,
        ))
    return result


def gap_guides(
    moving: Sequence[Polygon],
    others: Sequence[Tuple[int, Polygon]],
    open_others: Sequence[Tuple[int, Sequence[LineString]]] = (),
) -> List[GapGuide]:
    """Khe hở giữa hình đang kéo và **từng** nét lân cận (bám theo mặt thật).

    ``others`` là nét khép kín (đo tới biên), ``open_others`` là nét hở (đo tới
    đường thẳng). Nét lân cận **bao quanh** hình đang kéo ⇒ đo **4 hướng**
    (trái/phải/trên/dưới) nên thấy được khoảng cách tới cả 4 cạnh; nét không
    bao quanh ⇒ đo khoảng cách tối thiểu cộng thêm các hướng có tia giao.
    """
    if not moving:
        return []
    result: List[GapGuide] = []

    def best_for(entity_id: int, target, inside: bool) -> Optional[GapGuide]:
        best: Optional[GapGuide] = None
        for shape in moving:
            distance, start, end = _nearest_pair(shape, target)
            guide = GapGuide(
                distance=distance,
                start=start,
                end=end,
                target_id=entity_id,
                direction=_direction_between(start, end),
                inside=inside,
            )
            if best is None or guide.distance < best.distance:
                best = guide
        return best

    for entity_id, other in others:
        inside = bool(other.contains(moving[0]))
        if inside:
            # Nét bao quanh: 4 hướng từ trung điểm mỗi cạnh của hình đang kéo.
            for shape in moving:
                result.extend(directional_gaps(
                    shape, other.boundary, entity_id, inside=True
                ))
            continue
        if any(shape.contains(other) for shape in moving):
            # Đang kéo hình ngoài: đo 4 hướng từ trung điểm cạnh nét BÊN TRONG
            # ra tới biên hình đang kéo (nét ngoài).
            for shape in moving:
                if not shape.contains(other):
                    continue
                result.extend(directional_gaps(
                    other, shape.boundary, entity_id, inside=False
                ))
            if not any(g.target_id == entity_id for g in result):
                guide = best_for(entity_id, other.boundary, False)
                if guide is not None:
                    result.append(guide)
            continue
        guide = best_for(entity_id, other, False)
        if guide is not None:
            result.append(guide)
        for shape in moving:
            for extra in directional_gaps(shape, other.boundary, entity_id):
                if all(abs(extra.distance - item.distance) > 1e-6
                       or extra.direction != item.direction
                       for item in result):
                    result.append(extra)
    for entity_id, lines in open_others:
        for line in lines:
            guide = best_for(entity_id, line, False)
            if guide is not None:
                result.append(guide)
                break
    result.sort(key=lambda item: item.distance)
    return result


def frame_gaps(
    moving: Sequence[Polygon], limits: SoftLimits = WORK_LIMITS,
) -> List[GapGuide]:
    """4 khoảng cách từ mép hình đang kéo tới 4 cạnh khung làm việc."""
    if not moving:
        return []
    x0 = min(shape.bounds[0] for shape in moving)
    y0 = min(shape.bounds[1] for shape in moving)
    x1 = max(shape.bounds[2] for shape in moving)
    y1 = max(shape.bounds[3] for shape in moving)
    result: List[GapGuide] = []
    for direction, distance, start, end in (
        ("left", x0 - limits.x_min, (limits.x_min, (y0 + y1) / 2.0),
         (x0, (y0 + y1) / 2.0)),
        ("right", limits.x_max - x1, (x1, (y0 + y1) / 2.0),
         (limits.x_max, (y0 + y1) / 2.0)),
        ("bottom", y0 - limits.y_min, ((x0 + x1) / 2.0, limits.y_min),
         ((x0 + x1) / 2.0, y0)),
        ("top", limits.y_max - y1, ((x0 + x1) / 2.0, y1),
         ((x0 + x1) / 2.0, limits.y_max)),
    ):
        result.append(GapGuide(
            distance=distance,
            start=start,
            end=end,
            target_id=None,
            direction=direction,
            inside=False,
        ))
    return result


def point_on_ring(
    polygon: Polygon, index: int,
) -> Tuple[float, float]:
    """Điểm thứ ``index`` trên vành ngoài của polygon (dùng để dựng vạch chỉ báo)."""
    coords = list(polygon.exterior.coords)
    if not coords:
        return (0.0, 0.0)
    return (float(coords[index % len(coords)][0]), float(coords[index % len(coords)][1]))


def closed_polygon_of_points(points: Sequence[Point]) -> Optional[Polygon]:
    """Polygon từ danh sách điểm (None nếu không hợp lệ)."""
    if len(points) < 3:
        return None
    polygon = Polygon([(float(p[0]), float(p[1])) for p in points])
    if not polygon.is_valid:
        polygon = polygon.buffer(0)
    if polygon.is_empty or not isinstance(polygon, Polygon):
        return None
    return polygon


def shapely_multipolygon(parts: Sequence[Polygon]) -> MultiPolygon:
    """Gộp nhiều polygon thành MultiPolygon (dùng cho kiểm tra chứa)."""
    return MultiPolygon([part for part in parts if not part.is_empty])


def shapely_point(x: float, y: float) -> ShapelyPoint:
    """Tạo điểm shapely từ toạ độ (tiện cho test/caller)."""
    return ShapelyPoint(float(x), float(y))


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
