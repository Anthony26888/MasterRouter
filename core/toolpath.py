"""Toolpath planning: offsets, pockets, drilling, depth levels and ordering."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from shapely.geometry import Point as ShapelyPoint
from shapely.geometry import Polygon
from shapely.strtree import STRtree

from .geometry import (
    offset_rings,
    orient,
    polyline_length,
    rotate_to,
    signed_area,
)
from .machine_state import get_home
from .models import Entity, Operation, Params, Point


@dataclass
class Pass:
    """A single contour to machine (before depth levels are applied)."""

    entity_id: int
    kind: str
    ring: List[Point]
    closed: bool
    priority: float = 0
    finish: bool = False
    arc: bool = False
    center: Optional[Point] = None
    radius: Optional[float] = None
    cw: bool = False
    start_angle: Optional[float] = None
    end_angle: Optional[float] = None
    feed: Optional[float] = None
    depth: Optional[float] = None
    tabs: bool = False
    group_id: Optional[int] = None


@dataclass
class ToolpathPlan:
    """Result of planning: ordered passes, warnings and totals."""

    passes: List[Pass] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def cut_length(self) -> float:
        """Total contour length of all cut passes (one depth level)."""
        total = 0.0
        for p in self.passes:
            total += polyline_length(p.ring)
        return total

    def bounds(self) -> Tuple[float, float, float, float]:
        """Bounding box of all passes; includes a small drill marker."""
        pts: List[Point] = []
        for p in self.passes:
            pts.extend(p.ring)
        if not pts:
            return 0.0, 0.0, 0.0, 0.0
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)


def z_levels(total_depth: float, step_down: float) -> List[float]:
    """Split a depth into passes: step, 2step, ..., total_depth (exact)."""
    if total_depth <= 0 or step_down <= 0:
        return []
    count = max(1, math.ceil(total_depth / step_down - 1e-9))
    return [min(total_depth, step_down * i) for i in range(1, count + 1)]


def _centroid(points: Sequence[Point]) -> Point:
    n = len(points)
    if n < 3:
        return (sum(p[0] for p in points) / n, sum(p[1] for p in points) / n)
    area = signed_area(points)
    if abs(area) < 1e-12:
        return (sum(p[0] for p in points) / n, sum(p[1] for p in points) / n)
    cx = cy = 0.0
    for a, b in zip(points, points[1:]):
        cross = a[0] * b[1] - b[0] * a[1]
        cx += (a[0] + b[0]) * cross
        cy += (a[1] + b[1]) * cross
    return (cx / (6 * area), cy / (6 * area))


def _polygon(points: Sequence[Point]) -> Optional[Polygon]:
    if len(points) < 3:
        return None
    poly = Polygon(points)
    if not poly.is_valid:
        poly = poly.buffer(0)
    if poly.is_empty or not isinstance(poly, Polygon):
        return None
    return poly


def _containment_depths(rings: List[List[Point]]) -> List[int]:
    """Return, for each closed ring, how many other rings contain it."""
    polygons = [p for p in (_polygon(r) for r in rings)]
    valid = [(i, p) for i, p in enumerate(polygons) if p is not None]
    depths = [0] * len(rings)
    if len(valid) < 2:
        return depths
    tree = STRtree([p for _, p in valid])
    for index, poly in valid:
        probe = ShapelyPoint(poly.representative_point())
        count = 0
        for hit in tree.query(probe):
            other = polygons[valid[hit][0]]
            if other is not None and other is not poly and other.contains(poly):
                count += 1
        depths[index] = count
    return depths


def _pocket_passes(
    entity: Entity, operation: Operation, params: Params, warnings: List[str]
) -> List[Pass]:
    radius = params.tool_dia / 2.0
    rings: List[List[Point]] = []
    k = 0
    while True:
        distance = -(radius + k * params.stepover)
        result = offset_rings(entity.points, distance)
        if not result:
            break
        rings.extend(result)
        k += 1
        if k > 10000:
            break
    if not rings:
        warnings.append(
            f"Khoét lòng nét #{entity.id}: vùng nhỏ hơn dao, bỏ qua."
        )
        return []
    if not params.pocket_outside_in:
        rings = list(reversed(rings))
    clockwise = params.climb
    passes: List[Pass] = []
    for ring in rings:
        passes.append(
            Pass(
                entity_id=entity.id,
                kind="POCKET",
                ring=orient(ring, clockwise),
                closed=True,
                feed=operation.feed,
                depth=operation.depth,
                tabs=False,
            )
        )
    return passes


def plan_toolpaths(
    entities: Sequence[Entity],
    operations: Dict[int, Operation],
    params: Params,
) -> ToolpathPlan:
    """Build ordered machining passes for all selected entities."""
    plan = ToolpathPlan()
    radius = params.tool_dia / 2.0
    raw: List[Pass] = []

    for entity in entities:
        operation = operations.get(entity.id)
        if operation is None:
            continue
        kind = operation.kind
        if kind in ("OUT", "IN", "POCKET") and not entity.closed:
            plan.warnings.append(
                f"Nét hở #{entity.id} không thể {kind} (cần contour kín), "
                "tự chuyển sang ON (phay trên nét)."
            )
            kind = "ON"

        if kind == "DRILL":
            center = entity.center if entity.is_circle and entity.center else _centroid(
                entity.points
            )
            raw.append(
                Pass(
                    entity_id=entity.id,
                    kind="DRILL",
                    ring=[center],
                    closed=True,
                    feed=operation.feed,
                    depth=operation.depth,
                )
            )
            continue

        if kind in ("ON", "CUT"):
            depth = params.total_depth if kind == "CUT" else operation.depth
            if entity.is_circle and entity.center and entity.radius:
                raw.append(
                    Pass(
                        entity_id=entity.id,
                        kind=kind,
                        ring=list(entity.points),
                        closed=True,
                        arc=True,
                        center=entity.center,
                        radius=entity.radius,
                        cw=False,
                        feed=operation.feed,
                        depth=depth,
                    )
                )
            elif entity.source_type == "ARC" and entity.center and entity.radius:
                raw.append(
                    Pass(
                        entity_id=entity.id,
                        kind=kind,
                        ring=list(entity.points),
                        closed=False,
                        arc=True,
                        center=entity.center,
                        radius=entity.radius,
                        cw=False,
                        start_angle=entity.start_angle,
                        end_angle=entity.end_angle,
                        feed=operation.feed,
                        depth=depth,
                    )
                )
            else:
                raw.append(
                    Pass(
                        entity_id=entity.id,
                        kind=kind,
                        ring=list(entity.points),
                        closed=entity.closed,
                        feed=operation.feed,
                        depth=depth,
                    )
                )
            continue

        if kind == "POCKET":
            pocket = _pocket_passes(entity, operation, params, plan.warnings)
            raw.extend(pocket)
            continue

        # OUT / IN
        direction = 1.0 if kind == "OUT" else -1.0
        distance = direction * radius
        rings = offset_rings(entity.points, distance)
        if not rings:
            plan.warnings.append(
                f"Cắt trong nét #{entity.id}: lỗ nhỏ hơn dao, bỏ qua."
            )
            continue
        clockwise = params.climb if kind == "IN" else not params.climb
        if params.roughing:
            allowance = params.finish_allowance
            rough_distance = direction * (radius + allowance)
            rough = offset_rings(entity.points, rough_distance)
            if rough:
                for ring in rough:
                    raw.append(
                        Pass(
                            entity_id=entity.id,
                            kind=kind,
                            ring=orient(ring, clockwise),
                            closed=True,
                            finish=False,
                            feed=operation.feed,
                            depth=operation.depth,
                        )
                    )
        for ring in rings:
            pass_ = Pass(
                entity_id=entity.id,
                kind=kind,
                ring=orient(ring, clockwise),
                closed=True,
                finish=params.roughing,
                feed=operation.feed,
                depth=operation.depth,
                tabs=operation.tabs or params.tabs,
            )
            if entity.is_circle and entity.center and entity.radius and not params.roughing:
                new_radius = entity.radius + distance
                if kind == "IN" and new_radius <= 0:
                    continue
                pass_.arc = True
                pass_.center = entity.center
                pass_.radius = new_radius
                pass_.cw = clockwise
                circle = _circle_points(entity.center, new_radius, len(ring))
                pass_.ring = list(reversed(circle)) if clockwise else circle
            raw.append(pass_)

    for pass_ in raw:
        if pass_.group_id is None:
            source = next((e for e in entities if e.id == pass_.entity_id), None)
            pass_.group_id = (source.group_id if source and source.group_id is not None
                              else pass_.entity_id)

    hx, hy, _ = get_home()
    start_point = (
        (params.anchor_x, params.anchor_y)
        if params.use_start_offset else (hx, hy)
    )
    plan.passes = _order(raw, start_point, split_first=params.use_start_offset)
    return plan


def _circle_points(center: Point, radius: float, count: int) -> List[Point]:
    count = max(24, count)
    points = [
        (
            center[0] + radius * math.cos(2 * math.pi * i / count),
            center[1] + radius * math.sin(2 * math.pi * i / count),
        )
        for i in range(count)
    ]
    points.append(points[0])
    return points


def _ring_starting_at(ring: Sequence[Point], target: Point) -> List[Point]:
    """Chèn ``target`` vào nét gần nhất và trả ring bắt đầu đúng tại đó."""
    points = list(ring)
    if len(points) < 2:
        return points
    closed = len(points) > 2 and math.dist(points[0], points[-1]) <= 1e-3
    limit = len(points) - 1 if closed else len(points) - 1
    best_index = 0
    best_t = 0.0
    best_distance = float("inf")
    for i in range(limit):
        a, b = points[i], points[i + 1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length2 = dx * dx + dy * dy
        if length2 <= 1e-12:
            t = 0.0
        else:
            t = max(0.0, min(1.0, ((target[0] - a[0]) * dx
                                   + (target[1] - a[1]) * dy) / length2))
        px, py = a[0] + t * dx, a[1] + t * dy
        distance = math.dist(target, (px, py))
        if distance < best_distance:
            best_index, best_t, best_distance = i, t, distance
    a, b = points[best_index], points[best_index + 1]
    point = (
        a[0] + best_t * (b[0] - a[0]),
        a[1] + best_t * (b[1] - a[1]),
    )
    if closed:
        result = [point] + points[best_index + 1:] + points[1:best_index + 1] + [point]
    else:
        forward = [point] + points[best_index + 1:]
        backward = [point] + list(reversed(points[:best_index + 1]))
        result = forward if len(forward) >= len(backward) else backward
    return result


def _distance_to_ring(position: Point, ring: Sequence[Point]) -> float:
    if not ring:
        return float("inf")
    best = float("inf")
    for a, b in zip(ring, ring[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length2 = dx * dx + dy * dy
        if length2 <= 1e-12:
            t = 0.0
        else:
            t = max(0.0, min(1.0, ((position[0] - a[0]) * dx
                                   + (position[1] - a[1]) * dy) / length2))
        px, py = a[0] + t * dx, a[1] + t * dy
        best = min(best, math.dist(position, (px, py)))
    return best


def _nearest_endpoint_distance(position: Point, ring: Sequence[Point]) -> float:
    """Khoảng cách tới nét (không chỉ tới 2 đầu mút)."""
    return _distance_to_ring(position, ring)


GAAP_CHAIN_TOL = 0.05


def _is_open_cut(pass_: Pass) -> bool:
    """Nét hở dạng ON/CUT có thể nối tiếp nhau (không arc, không pocket)."""
    return (
        not pass_.closed
        and not pass_.arc
        and pass_.kind in ("ON", "CUT")
        and len(pass_.ring) >= 2
    )


def _chain_open_passes(
    passes: List[Pass], start: Point, tol: float = GAAP_CHAIN_TOL,
    split_first: bool = False,
) -> List[Pass]:
    """Nối các nét hở cùng group thành chuỗi liên tục để dao không nhấc.

    Đi từ ``start``; mỗi bước chọn nét còn lại có đầu mút gần điểm kết thúc hiện
    tại nhất (và ≤ ``tol``) rồi đảo nét nếu cần để đầu nối trùng đuôi. Nếu không
    còn nét nào nối được trong ngưỡng, bắt đầu lại từ nét gần nhất.
    """
    remaining = list(passes)
    chain: List[Pass] = []
    position = start
    while remaining:
        def score(item: Pass):
            return (
                min(math.dist(position, item.ring[0]),
                    math.dist(position, item.ring[-1])),
                item.entity_id,
            )

        index = min(range(len(remaining)), key=lambda i: score(remaining[i]))
        best = remaining[index]
        entry = min(best.ring[0], best.ring[-1], key=lambda p: math.dist(position, p))
        if math.dist(position, entry) > tol:
            # Không nối được: chọn nét gần vị trí hiện tại nhất để bắt đầu lại.
            index = min(
                range(len(remaining)),
                key=lambda i: _distance_to_ring(position, remaining[i].ring),
            )
            best = remaining[index]
            entry = min(best.ring[0], best.ring[-1],
                        key=lambda p: math.dist(position, p))
        remaining.pop(index)
        if split_first and not chain:
            best.ring = _ring_starting_at(best.ring, start)
        elif math.dist(entry, best.ring[0]) > 1e-9:
            best.ring = list(reversed(best.ring))
        chain.append(best)
        position = best.ring[-1]
    return chain


def _order(passes: List[Pass], start_point: Point = (0.0, 0.0),
           split_first: bool = False) -> List[Pass]:
    """Nearest-neighbor toàn cục: luôn cắt nét gần dao nhất tiếp theo.

    Các vòng POCKET của cùng một entity được giữ liên tiếp để khoét từng vòng
    một cách tuần tự. Trên mỗi nét vẫn xoay/đảo để bắt đầu ở đầu gần nhất.
    Các nét hở cùng group (ON/CUT) được nối thành một chuỗi liên tục sao cho
    đầu nét sau trùng đuôi nét trước (trong ngưỡng ``GAAP_CHAIN_TOL``), tránh
    phát sinh G0 giữa các cạnh của cùng hình.
    """
    groups_by_id: Dict[int, List[int]] = {}
    for index, pass_ in enumerate(passes):
        key = pass_.group_id if pass_.group_id is not None else pass_.entity_id
        groups_by_id.setdefault(int(key), []).append(index)

    grouped_indices = {index for indexes in groups_by_id.values() for index in indexes}
    items: List[List[int]] = [list(indexes) for indexes in groups_by_id.values()]
    items.extend([index] for index in range(len(passes)) if index not in grouped_indices)

    ordered: List[Pass] = []
    position: Point = start_point
    while items:
        def score(item: List[int]):
            distance = min(
                _nearest_endpoint_distance(position, passes[index].ring)
                for index in item
            )
            first = passes[item[0]]
            return (distance, bool(first.finish), int(first.entity_id), item[0])

        chosen = min(items, key=score)
        items.remove(chosen)
        open_chain = (
            len(chosen) > 1
            and all(_is_open_cut(passes[index]) for index in chosen)
            and len({passes[index].group_id for index in chosen}) == 1
            and passes[chosen[0]].group_id is not None
        )
        if open_chain:
            chain = _chain_open_passes(
                [passes[index] for index in chosen], position,
                split_first=split_first and not ordered,
            )
            for pass_ in chain:
                ordered.append(pass_)
                position = pass_.ring[-1]
            continue
        if not all(passes[index].kind == "POCKET" for index in chosen):
            chosen = sorted(
                chosen,
                key=lambda index: (
                    _distance_to_ring(position, passes[index].ring), index
                ),
            )
        for index in chosen:
            pass_ = passes[index]
            if not ordered and split_first:
                pass_.ring = _ring_starting_at(pass_.ring, position)
            elif pass_.closed and not pass_.arc and len(pass_.ring) > 2:
                pass_.ring = rotate_to(pass_.ring, position)
            elif not pass_.closed and len(pass_.ring) > 1:
                if math.dist(position, pass_.ring[-1]) < math.dist(
                    position, pass_.ring[0]
                ):
                    pass_.ring = list(reversed(pass_.ring))
            ordered.append(pass_)
            position = pass_.ring[-1]
    return ordered


def nearest_point_on_plan(plan: ToolpathPlan, target: Point) -> Point:
    """Điểm gần nhất trên toolpath (dùng làm anchor cho offset)."""
    best: Point = target
    best_distance = float("inf")
    for pass_ in plan.passes:
        ring = pass_.ring
        for a, b in zip(ring, ring[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            length2 = dx * dx + dy * dy
            if length2 <= 1e-12:
                t = 0.0
            else:
                t = max(0.0, min(1.0, (
                    (target[0] - a[0]) * dx + (target[1] - a[1]) * dy
                ) / length2))
            point = (a[0] + t * dx, a[1] + t * dy)
            distance = math.dist(target, point)
            if distance < best_distance:
                best, best_distance = point, distance
    return best


def start_offset(params) -> Tuple[float, float]:
    """Offset toạ độ bắt đầu thực tế so với điểm đầu đã lập trình."""
    if not getattr(params, "use_start_offset", False):
        return 0.0, 0.0
    return (float(params.start_x) - float(params.anchor_x),
            float(params.start_y) - float(params.anchor_y))


def apply_offset(plan: ToolpathPlan, dx: float, dy: float) -> ToolpathPlan:
    """Dịch mọi pass trong plan theo offset; không sửa plan gốc."""
    if abs(dx) <= 1e-12 and abs(dy) <= 1e-12:
        return plan
    result = ToolpathPlan(warnings=list(plan.warnings))
    for source in plan.passes:
        pass_ = Pass(**source.__dict__)
        pass_.ring = [(p[0] + dx, p[1] + dy) for p in source.ring]
        if source.center is not None:
            pass_.center = (source.center[0] + dx, source.center[1] + dy)
        result.passes.append(pass_)
    return result


def apply_entity_offsets(
    plan: ToolpathPlan, offsets: Dict[int, Tuple[float, float]] | None,
) -> ToolpathPlan:
    """Dịch từng pass theo offset riêng của entity (nhóm); không sửa plan gốc."""
    if not offsets:
        return plan
    result = ToolpathPlan(warnings=list(plan.warnings))
    for source in plan.passes:
        pass_ = Pass(**source.__dict__)
        offset = offsets.get(source.entity_id)
        if offset is not None:
            dx, dy = offset
            if abs(dx) > 1e-12 or abs(dy) > 1e-12:
                pass_.ring = [(p[0] + dx, p[1] + dy) for p in source.ring]
                if source.center is not None:
                    pass_.center = (
                        source.center[0] + dx, source.center[1] + dy,
                    )
        result.passes.append(pass_)
    return result


def passes_bounds(passes: Sequence[Pass]) -> Tuple[float, float, float, float]:
    """Bounding box over all pass points."""
    points: List[Point] = []
    for p in passes:
        points.extend(p.ring)
    if not points:
        return 0.0, 0.0, 0.0, 0.0
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)
