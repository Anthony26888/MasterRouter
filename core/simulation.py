"""2.5D height-field milling simulation driven by parsed G-code.

The timeline follows every G0/G1/G2/G3 move (rapids included), so the tool
goes up/down/in/out exactly as the program says. Material is only removed by
cutting moves; keyframes store the stock surface for fast 3D playback.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union

from .gcode_parser import MachineEvent, Move, ParsedProgram, arc_points
from .machine_state import get_home
from .models import Entity, Point

Progress = Callable[[int, int], None]


@dataclass
class SimConfig:
    """Simulation grid, stock and sampling settings."""

    cell: float = 0.5
    margin: float = 4.0
    tool_dia: float = 5.0
    stock_thickness: float = 18.0
    rapid_rate: float = 3000.0
    max_frames: int = 80
    max_cells: int = 90000
    max_samples: int = 30000
    home_z: float = 28.0
    dwell_spindle: float = 0.8
    dwell_tool_change: float = 1.0
    include_events: bool = True
    default_rpm: float = 0.0
    board_outline: List[List[Point]] = field(default_factory=list)


@dataclass
class Sample:
    """Tool position at one instant of the program timeline."""

    time: float
    x: float
    y: float
    z: float
    line_no: int
    kind: str
    cutting: bool
    feed: float
    spindle: bool = False
    rpm: float = 0.0
    phase: str = ""


@dataclass
class Keyframe:
    """Stock surface snapshot aligned to a timeline sample index."""

    sample_index: int
    heights: np.ndarray


@dataclass
class SimulationResult:
    """Simulation output used by the 3D preview and the code panel."""

    heights: np.ndarray
    x0: float
    y0: float
    cell: float
    board_thickness: float = 18.0
    board_bottom: float = -18.0
    board_outline: List[List[Point]] = field(default_factory=list)
    samples: List[Sample] = field(default_factory=list)
    keyframes: List[Keyframe] = field(default_factory=list)
    line_to_sample: Dict[int, int] = field(default_factory=dict)
    cut_length: float = 0.0
    rapid_length: float = 0.0
    estimated_minutes: float = 0.0
    total_time: float = 0.0
    removed_volume: float = 0.0
    warnings: List[str] = field(default_factory=list)

    @property
    def times(self) -> List[float]:
        """Timeline timestamps for bisect-based playback."""
        return [sample.time for sample in self.samples]


def board_outline_from_entities(entities: List[Entity],
                                tolerance: float = 0.05) -> List[List[Point]]:
    """Lấy biên phôi từ các nét DXF khép kín (nét thật, không phải offset dao)."""
    rings: List[List[Point]] = []
    for entity in entities:
        points = [(float(p[0]), float(p[1])) for p in entity.points]
        if len(points) < 3:
            continue
        if math.dist(points[0], points[-1]) > tolerance:
            points = points + [points[0]]
        if len(points) >= 4 and math.dist(points[0], points[-1]) <= tolerance:
            ring = points[:-1]
            if len(ring) >= 3 and Polygon(ring).area > 1e-6:
                rings.append(ring)
    return rings


def _outline_from_cut_moves(moves: List[Move], tolerance: float = 0.05) -> List[List[Point]]:
    """Fallback: dùng đường cắt để dựng biên khi không có DXF (mô phỏng file .nc)."""
    rings: List[List[Point]] = []
    for move in moves:
        if move.kind == "arc":
            points = arc_points(move, max_segment=1.0)
        else:
            points = [move.start, move.end]
        points = [(float(p[0]), float(p[1])) for p in points]
        if len(points) < 2:
            continue
        if math.dist(points[0], points[-1]) <= tolerance:
            ring = points[:-1]
            if len(ring) >= 3 and Polygon(ring).area > 1e-6:
                rings.append(ring)
    return rings


def board_shape(outline: List[List[Point]],
                tolerance: float = 0.05) -> List[Tuple[List[Point], List[List[Point]]]]:
    """Gộp các nét khép kín thành các phần phôi (biên ngoài + lỗ)."""
    polygons = []
    for ring in outline:
        if len(ring) < 3:
            continue
        polygon = Polygon([(float(p[0]), float(p[1])) for p in ring]).buffer(0)
        if not polygon.is_empty and polygon.area > 1e-6:
            polygons.append(polygon)
    if not polygons:
        return []
    merged = unary_union(polygons)
    parts: List[Tuple[List[Point], List[List[Point]]]] = []
    for part in getattr(merged, "geoms", [merged]):
        if not isinstance(part, Polygon) or part.area <= 1e-6:
            continue
        exterior = [(float(x), float(y)) for x, y in part.exterior.coords]
        holes = [
            [(float(x), float(y)) for x, y in interior.coords]
            for interior in part.interiors
        ]
        parts.append((exterior, holes))
    return parts


def _move_seconds(move: Move, rapid_rate: float) -> float:
    rate = rapid_rate if move.kind == "rapid" else (move.feed or 1000.0)
    speed = max(rate, 1.0) / 60.0
    length = _arc_length(move) if move.kind == "arc" else move.length
    return length / speed


def simulate(
    program: ParsedProgram,
    config: Optional[SimConfig] = None,
    progress: Optional[Progress] = None,
) -> SimulationResult:
    """Carve a height-field stock while replaying the whole machine program.

    Timeline includes all G0/G1/G2/G3 moves plus machine events: tool change,
    spindle on/off, and G28 return to HOME. Only cutting moves remove material.
    """
    cfg = config or SimConfig()
    moves = [
        Move(**{**move.__dict__}) for move in program.moves
        if move.length > 1e-9 or move.kind == "arc"
    ]
    if not moves:
        raise ValueError("Chương trình không có chuyển động để mô phỏng.")

    # Dao luôn xuất phát tại HOME; đoạn nhanh đầu tiên được bắt đầu từ HOME.
    hx, hy, hz = get_home()
    first = moves[0]
    if first.kind == "rapid" and math.dist(first.start, (0.0, 0.0, 0.0)) <= 1e-9:
        first.start = (hx, hy, hz)

    # Phôi bám đúng vùng đường cắt (tương ứng bảng vẽ). Không tính điểm
    # xuất phát (0,0) của máy hay đường về HOME vào kích thước phôi.
    cut_moves = [m for m in moves if m.kind != "rapid"] or moves
    xs = [p[0] for move in cut_moves for p in (move.start, move.end)]
    ys = [p[1] for move in cut_moves for p in (move.start, move.end)]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    cell = max(
        cfg.cell,
        (max_x - min_x + 2 * cfg.margin) / 320,
        (max_y - min_y + 2 * cfg.margin) / 320,
    )
    x0, y0 = min_x, min_y
    nx = int(np.ceil((max_x - x0) / cell)) + 2
    ny = int(np.ceil((max_y - y0) / cell)) + 2
    while nx * ny > cfg.max_cells:
        cell *= 1.2
        nx = int(np.ceil((max_x - x0) / cell)) + 2
        ny = int(np.ceil((max_y - y0) / cell)) + 2

    heights = np.zeros((ny, nx), dtype=np.float32)
    xs_grid = x0 + np.arange(nx) * cell
    ys_grid = y0 + np.arange(ny) * cell
    grid_x, grid_y = np.meshgrid(xs_grid, ys_grid)
    radius = cfg.tool_dia / 2.0

    outline = [list(ring) for ring in cfg.board_outline]
    if not outline:
        outline = _outline_from_cut_moves(cut_moves)

    warnings: List[str] = []
    # Phôi được căn đúng vùng cắt (x0=min_x). Với OUT, bán kính dao có thể
    # vượt nhẹ ra ngoài biên phôi — điều này là bình thường về mặt gia công.

    spatial = max(cfg.cell, radius, 0.25)
    estimate = sum(
        max(1, min(240, int(math.ceil(
            (_arc_length(m) if m.kind == "arc" else m.length) / spatial
        ))))
        for m in moves
    )
    if estimate > cfg.max_samples:
        spatial *= estimate / cfg.max_samples
        estimate = cfg.max_samples
    frame_step = max(1, estimate // max(1, cfg.max_frames))

    samples: List[Sample] = []
    keyframes: List[Keyframe] = []
    clock = 0.0
    cut_length = 0.0
    rapid_length = 0.0
    cut_started = False
    spindle = False
    rpm = 0.0
    position = list(get_home())

    events = list(program.events) if cfg.include_events else []
    has_spindle_events = any(
        event.kind in ("spindle_on", "spindle_off") for event in events
    )
    fallback_spindle = not has_spindle_events

    def add_sample(
        moment: float, x: float, y: float, z: float, line_no: int,
        kind: str, cutting: bool, feed: float,
        spindle_state: bool, rpm_value: float, phase: str,
    ) -> None:
        samples.append(
            Sample(
                moment, x, y, z, line_no, kind, cutting, feed,
                spindle=spindle_state, rpm=rpm_value, phase=phase,
            )
        )
        if len(samples) % frame_step == 0:
            keyframes.append(Keyframe(len(samples) - 1, heights.copy()))

    add_sample(
        clock, position[0], position[1], position[2], 0, "start", False, 0.0,
        False, 0.0, "Chờ lệnh",
    )
    keyframes.append(Keyframe(0, heights.copy()))

    def emit_move(move: Move, phase_override: Optional[str] = None) -> None:
        nonlocal clock, cut_length, rapid_length, cut_started, spindle
        duration = _move_seconds(move, cfg.rapid_rate)
        cutting = move.kind != "rapid"
        feed = move.feed or 0.0
        if cutting and fallback_spindle:
            spindle = True
        spin = spindle or (cutting and fallback_spindle)
        if cutting:
            cut_length += _arc_length(move) if move.kind == "arc" else move.length
            cut_started = True
        else:
            rapid_length += move.length
        if phase_override:
            phase = phase_override
        elif cutting:
            phase = "Cắt"
        elif not cut_started:
            phase = "Tiếp cận"
        else:
            phase = "Di chuyển"

        if move.kind == "arc":
            points = arc_points(move, max_segment=spatial)
            distances = [0.0]
            for a, b in zip(points, points[1:]):
                distances.append(distances[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
            length = distances[-1] or 1.0
            for k in range(1, len(points)):
                fraction = distances[k] / length
                z = move.start[2] + (move.end[2] - move.start[2]) * fraction
                if cutting:
                    _carve(
                        heights, grid_x, grid_y,
                        points[k - 1], points[k],
                        move.start[2] + (move.end[2] - move.start[2])
                        * (distances[k - 1] / length),
                        z, radius,
                    )
                add_sample(
                    clock + duration * fraction, points[k][0], points[k][1], z,
                    move.line_no, move.kind, cutting, feed, spin, rpm, phase,
                )
        else:
            steps = max(1, min(240, int(math.ceil(move.length / spatial))))
            for k in range(1, steps + 1):
                fraction = k / steps
                previous_fraction = (k - 1) / steps
                x = move.start[0] + (move.end[0] - move.start[0]) * fraction
                y = move.start[1] + (move.end[1] - move.start[1]) * fraction
                z = move.start[2] + (move.end[2] - move.start[2]) * fraction
                if cutting:
                    previous_x = move.start[0] + (move.end[0] - move.start[0]) * previous_fraction
                    previous_y = move.start[1] + (move.end[1] - move.start[1]) * previous_fraction
                    previous_z = move.start[2] + (move.end[2] - move.start[2]) * previous_fraction
                    _carve(
                        heights, grid_x, grid_y,
                        (previous_x, previous_y), (x, y),
                        previous_z, z, radius,
                    )
                add_sample(
                    clock + duration * fraction, x, y, z,
                    move.line_no, move.kind, cutting, feed, spin, rpm, phase,
                )
        clock += duration
        position[0], position[1], position[2] = move.end

    def emit_dwell(duration: float, phase: str, spin: bool,
                   rpm_value: float, line_no: int) -> None:
        nonlocal clock
        if phase == "Khởi động trục chính":
            steps = 20
            for step in range(steps + 1):
                add_sample(
                    clock + duration * step / steps,
                    position[0], position[1], position[2], line_no,
                    "event", False, 0.0, spin, rpm_value, phase,
                )
            clock += max(0.0, duration)
            return
        add_sample(
            clock, position[0], position[1], position[2], line_no,
            "event", False, 0.0, spin, rpm_value, phase,
        )
        clock += max(0.0, duration)
        add_sample(
            clock, position[0], position[1], position[2], line_no,
            "event", False, 0.0, spin, rpm_value, phase,
        )

    items = []
    for move in moves:
        items.append((move.order, 1, "move", move))
    for event in events:
        items.append((event.order, 0, "event", event))
    items.sort(key=lambda item: (item[0], item[1]))

    total = len(items)
    for index, (_order, _kind, item_type, payload) in enumerate(items):
        if item_type == "move":
            emit_move(payload)
        else:
            event: MachineEvent = payload
            if event.kind == "tool_change":
                spindle = False
                rpm = 0.0
                emit_dwell(cfg.dwell_tool_change, "Đổi dao", False, 0.0, event.line_no)
            elif event.kind == "spindle_on":
                spindle = True
                rpm = float(event.rpm) if event.rpm else float(cfg.default_rpm)
                emit_dwell(cfg.dwell_spindle, "Khởi động trục chính",
                           True, rpm, event.line_no)
            elif event.kind == "spindle_off":
                last_rpm = rpm
                spindle = False
                rpm = 0.0
                emit_dwell(cfg.dwell_spindle, "Dừng trục chính",
                           False, last_rpm, event.line_no)
            elif event.kind in ("home_z", "home_xy"):
                if event.kind == "home_z":
                    target = (position[0], position[1], cfg.home_z)
                else:
                    hx, hy, _ = get_home()
                    target = (hx, hy, position[2])
                home_move = Move(
                    kind="rapid",
                    start=(position[0], position[1], position[2]),
                    end=target,
                    line_no=event.line_no,
                    order=event.order,
                )
                emit_move(home_move, "Về HOME")
            elif event.kind == "program_end":
                emit_dwell(0.4, "Kết thúc", spindle, rpm, event.line_no)
        if progress:
            progress(index + 1, total)

    if not samples:
        raise ValueError("Chương trình không có chuyển động để mô phỏng.")

    # Nếu file không có M5, dừng trục chính ở cuối để kết thúc đúng vận hành.
    if spindle:
        emit_dwell(0.4, "Kết thúc", False, rpm, samples[-1].line_no)

    last = len(samples) - 1
    if not keyframes or keyframes[-1].sample_index != last:
        keyframes.append(Keyframe(last, heights.copy()))

    line_to_sample: Dict[int, int] = {}
    for i, sample in enumerate(samples):
        if sample.line_no and sample.line_no not in line_to_sample:
            line_to_sample[sample.line_no] = i

    return SimulationResult(
        heights=heights,
        x0=x0,
        y0=y0,
        cell=cell,
        board_thickness=max(0.1, float(cfg.stock_thickness)),
        board_bottom=-max(0.1, float(cfg.stock_thickness)),
        board_outline=[
            [(float(p[0]), float(p[1])) for p in ring]
            for ring in cfg.board_outline
        ],
        samples=samples,
        keyframes=keyframes,
        line_to_sample=line_to_sample,
        cut_length=cut_length,
        rapid_length=rapid_length,
        estimated_minutes=clock / 60.0,
        total_time=clock,
        removed_volume=float(np.sum(-heights) * cell * cell),
        warnings=warnings,
    )


def _carve(
    heights: np.ndarray,
    grid_x: np.ndarray,
    grid_y: np.ndarray,
    start: Point,
    end: Point,
    z0: float,
    z1: float,
    radius: float,
) -> None:
    """Lower the height field where the cylindrical tool passes."""
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    length_sq = dx * dx + dy * dy
    origin_x = float(grid_x[0, 0])
    origin_y = float(grid_y[0, 0])
    step_x = float(grid_x[0, 1] - grid_x[0, 0])
    step_y = float(grid_y[1, 0] - grid_y[0, 0])
    reach = radius + 1e-6
    row_min = max(0, int((min(start[1], end[1]) - reach - origin_y) / step_y))
    row_max = min(
        heights.shape[0],
        int((max(start[1], end[1]) + reach - origin_y) / step_y) + 2,
    )
    col_min = max(0, int((min(start[0], end[0]) - reach - origin_x) / step_x))
    col_max = min(
        heights.shape[1],
        int((max(start[0], end[0]) + reach - origin_x) / step_x) + 2,
    )
    if row_min >= row_max or col_min >= col_max:
        return
    gx = grid_x[row_min:row_max, col_min:col_max]
    gy = grid_y[row_min:row_max, col_min:col_max]
    if length_sq < 1e-12:
        distance = np.hypot(gx - start[0], gy - start[1])
        target = np.full_like(distance, min(z0, z1), dtype=np.float32)
    else:
        t = np.clip(((gx - start[0]) * dx + (gy - start[1]) * dy) / length_sq, 0.0, 1.0)
        nearest_x = start[0] + t * dx
        nearest_y = start[1] + t * dy
        distance = np.hypot(gx - nearest_x, gy - nearest_y)
        target = (z0 + t * (z1 - z0)).astype(np.float32)
    subset = heights[row_min:row_max, col_min:col_max]
    target = -target
    mask = (distance <= radius) & (target < subset)
    subset[mask] = target[mask]


def _arc_length(move: Move) -> float:
    points = arc_points(move, 1.0)
    return float(sum(
        math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(points, points[1:])
    ))


def simulation_bounds(result: SimulationResult) -> Tuple[float, float, float, float]:
    """Return (min_x, min_y, max_x, max_y) of the simulation grid."""
    return (
        result.x0,
        result.y0,
        result.x0 + (result.heights.shape[1] - 1) * result.cell,
        result.y0 + (result.heights.shape[0] - 1) * result.cell,
    )
