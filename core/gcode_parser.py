"""Parse Mach3 G-code back into simple moves for simulation and verification."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

Point = Tuple[float, float]

_WORD = re.compile(r"([A-Za-z])\s*([-+]?\d*\.?\d+)")
_COMMENT = re.compile(r"\([^)]*\)|;.*")


@dataclass
class Move:
    """A single parsed motion between two 3D points."""

    kind: str  # "rapid", "linear", "arc"
    start: Tuple[float, float, float]
    end: Tuple[float, float, float]
    feed: Optional[float] = None
    cw: bool = False
    i: float = 0.0
    j: float = 0.0
    line_no: int = 0
    order: int = 0

    @property
    def length(self) -> float:
        """Straight-line length of the move (chord length for arcs)."""
        return math.dist(self.start, self.end)


@dataclass
class MachineEvent:
    """A non-motion machine event (spindle, tool change, homing)."""

    kind: str  # spindle_on | spindle_off | tool_change | home_z | home_xy | program_end
    line_no: int = 0
    order: int = 0
    rpm: Optional[float] = None


@dataclass
class ParsedProgram:
    """Result of parsing a G-code program."""

    moves: List[Move] = field(default_factory=list)
    events: List[MachineEvent] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def bounds(self) -> Tuple[float, float, float, float]:
        """Return the XY bounding box of all move endpoints."""
        points = []
        for move in self.moves:
            points.append((move.start[0], move.start[1]))
            points.append((move.end[0], move.end[1]))
        if not points:
            return 0.0, 0.0, 0.0, 0.0
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        return min(xs), min(ys), max(xs), max(ys)


def parse_text(text: str) -> ParsedProgram:
    """Parse G-code into modal moves and machine events (M3/M5/M6/G28/S)."""
    program = ParsedProgram()
    x = y = z = 0.0
    feed: Optional[float] = None
    rpm: Optional[float] = None
    absolute = True
    scale = 1.0
    motion: Optional[int] = None
    i_val = j_val = 0.0
    order = 0

    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = _COMMENT.sub("", raw).strip()
        if not line or line.startswith("%"):
            continue
        words = _WORD.findall(line)
        if not words:
            continue

        g_codes = [int(float(v)) for k, v in words if k.upper() == "G" and _is_int(v)]
        m_codes = [int(float(v)) for k, v in words if k.upper() == "M" and _is_int(v)]
        for code in g_codes:
            if code in (0, 1, 2, 3):
                motion = code
            elif code == 20:
                scale = 25.4
            elif code == 21:
                scale = 1.0
            elif code == 90:
                absolute = True
            elif code == 91:
                absolute = False

        values = {}
        for key, raw_value in words:
            key = key.upper()
            if key in ("X", "Y", "Z", "F", "I", "J", "S"):
                values[key] = float(raw_value)
        if "S" in values:
            rpm = values["S"]
        if "I" in values:
            i_val = values["I"]
        if "J" in values:
            j_val = values["J"]

        # Homing: G28 axes are intermediate offsets, the machine goes to HOME.
        if 28 in g_codes:
            if "Z" in values:
                program.events.append(MachineEvent("home_z", line_no, order))
                order += 1
            if "X" in values or "Y" in values:
                program.events.append(MachineEvent("home_xy", line_no, order))
                order += 1
            continue

        for code in m_codes:
            if code in (3, 4):
                program.events.append(
                    MachineEvent("spindle_on", line_no, order, rpm=rpm)
                )
            elif code == 5:
                program.events.append(MachineEvent("spindle_off", line_no, order))
            elif code == 6:
                program.events.append(MachineEvent("tool_change", line_no, order))
            elif code in (2, 30):
                program.events.append(MachineEvent("program_end", line_no, order))
            else:
                continue
            order += 1

        if motion not in (0, 1, 2, 3):
            continue
        if not any(axis in values for axis in ("X", "Y", "Z")):
            continue

        if "F" in values:
            feed = values["F"] * scale

        def target(axis: str, current: float) -> float:
            if axis not in values:
                return current
            value = values[axis] * scale
            return value if absolute else current + value

        nx = target("X", x)
        ny = target("Y", y)
        nz = target("Z", z)
        if math.isclose(nx, x) and math.isclose(ny, y) and math.isclose(nz, z):
            if motion in (2, 3) and abs(i_val) < 1e-12 and abs(j_val) < 1e-12:
                continue
            if motion in (0, 1):
                continue

        kind = {0: "rapid", 1: "linear", 2: "arc", 3: "arc"}[motion]
        program.moves.append(
            Move(
                kind=kind,
                start=(x, y, z),
                end=(nx, ny, nz),
                feed=feed,
                cw=motion == 2,
                i=i_val * scale,
                j=j_val * scale,
                line_no=line_no,
                order=order,
            )
        )
        order += 1
        x, y, z = nx, ny, nz

    if not program.moves:
        program.warnings.append("Không tìm thấy chuyển động nào trong chương trình.")
    return program


def parse_file(path: str | Path) -> ParsedProgram:
    """Parse a G-code file from disk."""
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    return parse_text(text)


def arc_points(move: Move, max_segment: float = 0.5) -> List[Point]:
    """Sample an arc move into a 2D polyline (including endpoints)."""
    sx, sy, _ = move.start
    ex, ey, _ = move.end
    cx, cy = sx + move.i, sy + move.j
    radius = math.hypot(sx - cx, sy - cy)
    if radius < 1e-9:
        return [(sx, sy), (ex, ey)]
    start_angle = math.atan2(sy - cy, sx - cx)
    end_angle = math.atan2(ey - cy, ex - cx)
    if math.isclose(sx, ex) and math.isclose(sy, ey):
        sweep = -2 * math.pi if move.cw else 2 * math.pi
    elif move.cw:
        sweep = end_angle - start_angle
        while sweep >= 0:
            sweep -= 2 * math.pi
    else:
        sweep = end_angle - start_angle
        while sweep <= 0:
            sweep += 2 * math.pi
    arc_length = abs(sweep) * radius
    steps = max(2, int(math.ceil(arc_length / max_segment)))
    return [
        (
            cx + radius * math.cos(start_angle + sweep * k / steps),
            cy + radius * math.sin(start_angle + sweep * k / steps),
        )
        for k in range(steps + 1)
    ]


def iter_segments(
    program: ParsedProgram, max_segment: float = 0.5
) -> Iterable[Tuple[Point, Point, float, float]]:
    """Yield (start, end, start_z, end_z) cutting segments (arcs sampled)."""
    for move in program.moves:
        if move.kind == "arc":
            points = arc_points(move, max_segment)
            n = max(1, len(points) - 1)
            for index in range(n):
                z0 = move.start[2] + (move.end[2] - move.start[2]) * index / n
                z1 = move.start[2] + (move.end[2] - move.start[2]) * (index + 1) / n
                yield points[index], points[index + 1], z0, z1
        else:
            yield (
                (move.start[0], move.start[1]),
                (move.end[0], move.end[1]),
                move.start[2],
                move.end[2],
            )


def _is_int(text: str) -> bool:
    try:
        return float(text) == int(float(text))
    except ValueError:
        return False
