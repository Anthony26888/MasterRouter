"""Pure geometry helpers: polyline utilities and endpoint joining."""

from __future__ import annotations

import math
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from shapely.geometry import GeometryCollection, Polygon
from shapely.geometry.base import BaseGeometry

from .models import Entity, Point

Join = Tuple[int, int, int, int]  # (chain_a, end_a, chain_b, end_b)


def dedupe(points: Sequence[Point], tol: float = 1e-6) -> List[Point]:
    """Remove consecutive duplicate points from a polyline."""
    result: List[Point] = []
    for p in points:
        if not result or math.dist(result[-1], p) > tol:
            result.append((float(p[0]), float(p[1])))
    if len(result) > 2 and math.dist(result[0], result[-1]) <= tol:
        result[-1] = result[0]
    return result


def is_closed(points: Sequence[Point], tol: float = 1e-3) -> bool:
    """Return True when the first and last point coincide within tolerance."""
    return len(points) >= 3 and math.dist(points[0], points[-1]) <= tol


def polyline_length(points: Sequence[Point]) -> float:
    """Return the total length of a polyline."""
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


def bounding_box(points: Iterable[Point]) -> Tuple[float, float, float, float]:
    """Return (min_x, min_y, max_x, max_y); (0,0,0,0) for an empty input."""
    pts = list(points)
    if not pts:
        return 0.0, 0.0, 0.0, 0.0
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def signed_area(points: Sequence[Point]) -> float:
    """Return the signed area: positive for counter-clockwise rings."""
    if len(points) < 3:
        return 0.0
    return 0.5 * sum(
        a[0] * b[1] - b[0] * a[1]
        for a, b in zip(points, points[1:])
    )


def orient(points: Sequence[Point], clockwise: bool) -> List[Point]:
    """Return the ring oriented clockwise or counter-clockwise as requested."""
    result = list(points)
    needs_reverse = (signed_area(result) > 0) == clockwise
    if needs_reverse:
        result.reverse()
    return result


def rotate_point(point: Point, angle_deg: float, origin: Point) -> Point:
    """Xoay một điểm quanh ``origin`` theo góc độ (dương = ngược chiều kim đồng hồ)."""
    angle = math.radians(angle_deg)
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    dx, dy = point[0] - origin[0], point[1] - origin[1]
    return (
        origin[0] + dx * cos_a - dy * sin_a,
        origin[1] + dx * sin_a + dy * cos_a,
    )


def entities_bbox(entities: Sequence[Entity]) -> Tuple[float, float, float, float]:
    """Bbox của tất cả entity; (0,0,0,0) khi rỗng."""
    points = [p for entity in entities for p in entity.points]
    return bounding_box(points)


def translate_entity(entity: Entity, dx: float, dy: float) -> Entity:
    """Trả bản sao đã dịch (dx, dy), giữ nguyên metadata và id."""
    return Entity(
        id=entity.id, layer=entity.layer,
        points=[(float(p[0]) + dx, float(p[1]) + dy) for p in entity.points],
        closed=entity.closed, source_type=entity.source_type,
        center=None if entity.center is None else (
            float(entity.center[0]) + dx, float(entity.center[1]) + dy
        ),
        radius=entity.radius, start_angle=entity.start_angle,
        end_angle=entity.end_angle, is_circle=entity.is_circle,
        group_id=entity.group_id if entity.group_id is not None else entity.id,
    )


def translate_entities(entities: Sequence[Entity], dx: float, dy: float) -> List[Entity]:
    """Dịch danh sách entity; trả bản sao, không sửa input."""
    return [translate_entity(entity, dx, dy) for entity in entities]


def split_entity_at_segment(entity: Entity, segment_index: int) -> Entity:
    """Tách entity thành một đoạn thẳng riêng (giữ id/layer của caller).

    Đoạn hở, không kèm metadata cung tròn. Caller chịu trách nhiệm cấp id mới.
    """
    if not 0 <= segment_index < len(entity.points) - 1:
        raise IndexError("Chỉ số đoạn nằm ngoài phạm vi entity.")
    start, end = entity.points[segment_index], entity.points[segment_index + 1]
    return Entity(
        id=entity.id, layer=entity.layer,
        points=[(float(start[0]), float(start[1])), (float(end[0]), float(end[1]))],
        closed=False, source_type="SPLIT",
        group_id=entity.group_id if entity.group_id is not None else entity.id,
    )


def explode_entity(entity: Entity, first_id: int) -> List[Entity]:
    """Tách mọi cạnh của entity thành các đoạn riêng, id tăng dần từ ``first_id``."""
    if len(entity.points) < 2:
        return []
    segments: List[Entity] = []
    for index in range(len(entity.points) - 1):
        start, end = entity.points[index], entity.points[index + 1]
        if math.dist(start, end) <= 1e-9:
            continue
        segments.append(Entity(
            id=first_id + len(segments), layer=entity.layer,
            points=[(float(start[0]), float(start[1])),
                    (float(end[0]), float(end[1]))],
            closed=False, source_type="SPLIT",
            group_id=entity.group_id if entity.group_id is not None else entity.id,
        ))
    return segments


def rotate_entities(entities: Sequence[Entity], angle_deg: float) -> List[Entity]:
    """Trả bản sao đã xoay quanh tâm bbox (0° trả bản sao giữ nguyên).

    Không sửa entity gốc; id/layer/source_type được giữ để operations và
    project `.mrc` vẫn khớp. Với ARC, góc bắt đầu/kết thúc được cộng theo góc
    xoay và chuẩn hoá về [0, 360).
    """
    if not entities:
        return []
    normalized = angle_deg % 360.0
    if abs(normalized) < 1e-9:
        return [
            Entity(
                id=e.id, layer=e.layer,
                points=[(float(p[0]), float(p[1])) for p in e.points],
                closed=e.closed, source_type=e.source_type,
                center=None if e.center is None else (float(e.center[0]), float(e.center[1])),
                radius=e.radius, start_angle=e.start_angle, end_angle=e.end_angle,
                is_circle=e.is_circle, group_id=e.group_id,
            )
            for e in entities
        ]
    x0, y0, x1, y1 = entities_bbox(entities)
    origin: Point = ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
    result: List[Entity] = []
    for entity in entities:
        points = [rotate_point(p, normalized, origin) for p in entity.points]
        center = None
        if entity.center is not None:
            center = rotate_point(entity.center, normalized, origin)
        start = end = None
        if entity.start_angle is not None:
            start = (float(entity.start_angle) + normalized) % 360.0
        if entity.end_angle is not None:
            end = (float(entity.end_angle) + normalized) % 360.0
        result.append(
            Entity(
                id=entity.id, layer=entity.layer, points=points,
                closed=entity.closed, source_type=entity.source_type,
                center=center, radius=entity.radius,
                start_angle=start, end_angle=end,
                is_circle=entity.is_circle, group_id=entity.group_id,
            )
        )
    return result


def rotate_to(points: Sequence[Point], target: Point) -> List[Point]:
    """Rotate a closed ring so that it starts at the point nearest ``target``."""
    ring = list(points)
    if len(ring) < 2 or is_closed(ring):
        if not ring:
            return ring
        index = min(range(len(ring) - 1), key=lambda i: math.dist(ring[i], target))
        return ring[index:] + ring[1:index + 1]
    return ring


def geometry_rings(geom: BaseGeometry) -> List[List[Point]]:
    """Extract exterior rings from a shapely geometry as point lists."""
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [list(geom.exterior.coords)] if not geom.exterior.is_empty else []
    if isinstance(geom, GeometryCollection):
        rings: List[List[Point]] = []
        for part in geom.geoms:
            rings.extend(geometry_rings(part))
        return rings
    parts = getattr(geom, "geoms", None)
    if parts is not None:
        rings = []
        for part in parts:
            rings.extend(geometry_rings(part))
        return rings
    return []


def offset_rings(
    points: Sequence[Point], distance: float, join_style: int = 2
) -> List[List[Point]]:
    """Offset a closed ring by ``distance`` (negative shrinks).

    Returns an empty list when the offset collapses (hole smaller than tool).
    """
    if len(points) < 3:
        return []
    polygon = Polygon(points)
    if not polygon.is_valid:
        polygon = polygon.buffer(0)
    if polygon.is_empty:
        return []
    result = polygon.buffer(distance, join_style=join_style)
    rings = geometry_rings(result)
    return [dedupe(ring, 1e-7) for ring in rings if len(ring) >= 3]


def _key(point: Point, tol: float) -> Tuple[int, int]:
    return (round(point[0] / tol), round(point[1] / tol))


def _nearby_keys(key: Tuple[int, int]) -> Iterable[Tuple[int, int]]:
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            yield (key[0] + dx, key[1] + dy)


def merge_entities(entities: Sequence[Entity], tol: float = 0.01) -> List[Entity]:
    """Join open entities whose endpoints coincide into continuous polylines.

    Closed contours are kept unchanged. Spatial hashing keeps the operation
    fast enough for drawings with thousands of entities.
    """
    chains: List[Dict[str, object]] = []
    endpoint_index: Dict[Tuple[int, int], List[Tuple[int, int]]] = {}

    def add_chain(points: List[Point], source: Entity) -> int:
        index = len(chains)
        chains.append({"points": points, "entity": source, "merged": False})
        for end in (0, 1):
            point = points[0] if end == 0 else points[-1]
            endpoint_index.setdefault(_key(point, tol), []).append((index, end))
        return index

    for entity in entities:
        points = dedupe(entity.points)
        if entity.closed or len(points) < 2:
            add_chain(points, entity)
            continue

        # Try to attach this segment to an existing chain at either endpoint.
        found: Optional[Tuple[int, int, int]] = None
        for seg_end in (0, 1):
            point = points[seg_end]
            for key in _nearby_keys(_key(point, tol)):
                for chain_id, chain_end in endpoint_index.get(key, []):
                    chain_points = chains[chain_id]["points"]
                    if not isinstance(chain_points, list):
                        continue
                    if math.dist(point, chain_points[0 if chain_end == 0 else -1]) <= tol:
                        found = (chain_id, chain_end, seg_end)
                        break
                if found:
                    break
            if found:
                break

        if found is None:
            add_chain(points, entity)
            continue

        chain_id, chain_end, seg_end = found
        chain_points = chains[chain_id]["points"]
        assert isinstance(chain_points, list)
        addition = points if seg_end == 0 else list(reversed(points))
        if chain_end == 0:
            chain_points[:0] = addition[1:]
            # The old first endpoint is no longer exposed; the new one is.
            old_key = _key(chain_points[len(addition) - 1], tol)
            endpoint_index.get(old_key, []).remove((chain_id, 0))
        else:
            chain_points.extend(addition[1:])
            old_key = _key(chain_points[-len(addition)], tol)
            endpoint_index.get(old_key, []).remove((chain_id, 1))
        new_point = chain_points[0] if chain_end == 0 else chain_points[-1]
        endpoint_index.setdefault(_key(new_point, tol), []).append((chain_id, chain_end))
        chains[chain_id]["merged"] = True

    result: List[Entity] = []
    for index, chain in enumerate(chains):
        points = chain["points"]
        entity = chain["entity"]
        assert isinstance(points, list) and isinstance(entity, Entity)
        merged = bool(chain["merged"])
        closed = is_closed(points)
        result.append(
            Entity(
                id=index,
                layer=entity.layer,
                points=points,
                closed=closed,
                source_type="MERGED" if merged else entity.source_type,
                center=None if merged else entity.center,
                radius=None if merged else entity.radius,
                start_angle=None if merged else entity.start_angle,
                end_angle=None if merged else entity.end_angle,
                is_circle=False if merged else entity.is_circle,
                group_id=entity.group_id,
            )
        )
    return result
