"""Mach3 post-processor producing Mastercam-compatible G-code."""

from __future__ import annotations

import math
import unicodedata
from datetime import datetime
from typing import List, Optional, Sequence

from ..machine_state import get_home
from ..models import Params, Point
from ..toolpath import GAAP_CHAIN_TOL, Pass, ToolpathPlan, z_levels


def num(value: float) -> str:
    """Format a number like Mastercam: max 3 decimals, no trailing zeros."""
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    if text in ("", "-", "-0", "0"):
        return "0."
    if text.startswith("0."):
        text = text[1:]
    elif text.startswith("-0."):
        text = "-" + text[2:]
    return text


def feed(value: float) -> str:
    """Format a feed rate; always keeps a trailing decimal point."""
    text = num(value)
    return text if "." in text else text + "."


def ascii_text(value: str) -> str:
    """Strip accents so Mach3 (ANSI) never receives non-ASCII bytes."""
    normalized = unicodedata.normalize("NFKD", value or "")
    clean = normalized.encode("ascii", "ignore").decode("ascii")
    return clean.replace("(", "").replace(")", "").strip()


class ModalWriter:
    """Emit modal G-code: only print G/X/Y/Z when the value changes."""

    def __init__(self) -> None:
        self.lines: List[str] = []
        self.g: Optional[int] = None
        self.last: dict[str, str] = {}

    def line(self, text: str) -> None:
        """Append a raw line."""
        self.lines.append(text)

    def move(
        self,
        g: int,
        x: Optional[float] = None,
        y: Optional[float] = None,
        z: Optional[float] = None,
        f: Optional[float] = None,
    ) -> None:
        """Emit a modal linear/rapid move."""
        words: List[str] = []
        for axis, value in (("X", x), ("Y", y), ("Z", z)):
            if value is None:
                continue
            text = num(value)
            if self.last.get(axis) != text:
                words.append(axis + text)
                self.last[axis] = text
        if not words:
            return
        if f is not None:
            text = feed(f)
            if self.last.get("F") != text:
                words.append("F" + text)
                self.last["F"] = text
        if g != self.g:
            words.insert(0, f"G{g}")
            self.g = g
        self.line(" ".join(words))

    def arc(
        self,
        cw: bool,
        x: float,
        y: float,
        cx: float,
        cy: float,
        sx: float,
        sy: float,
        f: Optional[float] = None,
    ) -> None:
        """Emit a G2/G3 arc using relative I/J from the current start point."""
        g = 2 if cw else 3
        words = [f"G{g}", f"X{num(x)}", f"Y{num(y)}"]
        self.last["X"] = num(x)
        self.last["Y"] = num(y)
        if f is not None and self.last.get("F") != feed(f):
            words.append("F" + feed(f))
            self.last["F"] = feed(f)
        words.append(f"I{num(cx - sx)}")
        words.append(f"J{num(cy - sy)}")
        self.g = g
        self.line(" ".join(words))


class Mach3Post:
    """Render a toolpath plan as a Mach3 friendly .nc program."""

    def __init__(self, params: Params) -> None:
        self.p = params
        self.w = ModalWriter()
        self.safe = params.safe_z
        self.clear = params.clear_z

    def render(self, plan: ToolpathPlan) -> str:
        """Return the full program as text (with configured line endings)."""
        passes = plan.passes
        if not passes:
            return ""
        first = passes[0].ring[0]
        self._header(first[0], first[1])
        previous_end: Optional[Point] = None
        previous_group: Optional[int] = None
        previous_z: float = self.safe
        open_indices = [
            index for index, pass_ in enumerate(passes)
            if pass_.kind not in ("DRILL",) and not pass_.closed
        ]
        first_open = open_indices[0] if open_indices else -1
        last_open = open_indices[-1] if open_indices else -1
        index = 0
        while index < len(passes):
            pass_ = passes[index]
            chain: List[Pass] = [pass_]
            while (index + len(chain) < len(passes)
                   and self._chainable(passes[index + len(chain) - 1],
                                       passes[index + len(chain)])):
                chain.append(passes[index + len(chain)])
            index += len(chain)
            same_group = (
                previous_group is not None
                and pass_.group_id is not None
                and pass_.group_id == previous_group
            )
            approach = previous_end is None or not same_group
            lead_in = bool(
                self.p.lead_in and index - len(chain) == first_open and not pass_.closed
            )
            lead_out = bool(
                self.p.lead_out and index - 1 == last_open and not pass_.closed
            )
            if len(chain) > 1 and all(self._chainable(a, b)
                                      for a, b in zip(chain, chain[1:])):
                self._cut_chain(chain, approach, previous_z)
                previous_end = chain[-1].ring[-1]
            elif pass_.kind == "DRILL":
                self._drill(pass_, approach, previous_z)
                previous_end = pass_.ring[-1]
            elif pass_.kind == "CUT":
                self._cut_once(pass_, approach, previous_z, lead_in, lead_out)
                previous_end = pass_.ring[-1]
            elif pass_.arc and self.p.curve_mode == "arc":
                self._cut_arc(pass_, approach, previous_z)
                previous_end = pass_.ring[-1]
            else:
                self._cut(pass_, approach, previous_z, lead_in, lead_out)
                previous_end = pass_.ring[-1]
            previous_group = pass_.group_id
            final_z = (pass_.depth if pass_.depth is not None else self.p.total_depth)
            previous_z = abs(float(final_z))
        self._footer()
        sep = "\r\n" if self.p.crlf else "\n"
        return sep.join(self.w.lines) + sep

    @staticmethod
    def _chainable(first: Pass, second: Pass) -> bool:
        """Hai nét hở cùng group/kind, đầu sau khớp đuôi trước trong ngưỡng 0.05mm."""
        return (
            not first.closed and not second.closed
            and not first.arc and not second.arc
            and first.kind == second.kind
            and first.kind in ("ON", "CUT")
            and first.group_id is not None
            and first.group_id == second.group_id
            and first.depth == second.depth
            and first.feed == second.feed
            and math.dist(first.ring[-1], second.ring[0]) <= GAAP_CHAIN_TOL
        )

    def _cut_chain(self, chain: List[Pass], approach: bool, current_z: float) -> None:
        """Phay liên tục nhiều cạnh cùng hình, không nhấc dao giữa các cạnh.

        Kiểu CUT hạ một lần đúng tổng sâu rồi chạy hết chuỗi một lượt. Kiểu
        ON chia nhiều lượt Z theo ``step_down``, mỗi lượt chạy hết chuỗi.
        """
        start = chain[0].ring[0]
        previous = self._move_to_start(
            start, approach, self.clear if current_z is None else current_z
        )
        cut_feed = (
            chain[0].feed if chain[0].feed is not None else self.p.feed
        )
        if chain[0].kind == "CUT":
            depth = (chain[0].depth if chain[0].depth is not None
                     else self.p.total_depth)
            self.w.move(1, z=abs(depth), f=self.p.plunge_feed)
            for pass_ in chain:
                for point in pass_.ring[1:]:
                    self.w.move(1, x=point[0], y=point[1], f=cut_feed)
            return
        levels = self._levels(chain[0])
        for z in levels:
            if self.p.ramp:
                self._ramp_entry(chain[0].ring, previous, z, self.p.plunge_feed)
            else:
                self.w.move(1, z=z, f=self.p.plunge_feed)
            previous = z
            for pass_ in chain:
                for point in pass_.ring[1:]:
                    self.w.move(1, x=point[0], y=point[1], f=cut_feed)

    def _header(self, first_x: float, first_y: float) -> None:
        p = self.p
        tool = int(p.tool_number)
        a0 = " A0." if p.a0 else ""
        now = datetime.now()
        self.w.line("%")
        self.w.line(f"O0000({ascii_text(p.program_name).upper()})")
        self.w.line(
            f"(DATE=DD-MM-YY - {now:%d-%m-%y} TIME=HH:MM - {now:%H:%M})"
        )
        if p.material:
            self.w.line(f"(MATERIAL - {ascii_text(p.material)})")
        self.w.line("(Z0 = MAT TREN PHOI - Z+ LA CHIEU SUA XUONG)")
        if getattr(p, "use_start_offset", False) and not getattr(p, "use_anchor", False):
            self.w.line(
                f"(START X{num(p.start_x)} Y{num(p.start_y)} "
                f"ANCHOR X{num(p.anchor_x)} Y{num(p.anchor_y)})"
            )
        if getattr(p, "use_anchor", False):
            from ..coordinates import get_anchor

            anchor = get_anchor()
            self.w.line(
                f"(ANCHOR G X{num(anchor.x)} Y{num(anchor.y)} "
                f"CORNER {anchor.corner} "
                f"OFFSET X{num(p.translate_x)} Y{num(p.translate_y)})"
            )
        self.w.line(f"( T{tool} | FLAT END MILL - {num(p.tool_dia).rstrip('.')} | H{tool} )")
        self.w.line("G21")
        self.w.line("G0 G17 G40 G49 G80 G90")
        if p.toolchange:
            self.w.line(f"T{tool} M6")
        self.w.line(
            f"G0 G90 G54 X{num(first_x)} Y{num(first_y)}{a0} "
            f"S{int(p.spindle_rpm)} M3"
        )
        self.w.g = 0
        self.w.last = {"X": num(first_x), "Y": num(first_y)}
        if p.toolchange:
            self.w.line(f"G43 H{tool}")
        else:
            self.w.move(0, z=self.safe)

    def _move_to_start(self, start: Point, approach: bool,
                       current_z: float) -> float:
        if approach:
            self.w.move(0, z=self.safe)
            self.w.move(0, x=start[0], y=start[1])
            self.w.move(0, z=self.clear)
            return self.clear
        self.w.move(0, x=start[0], y=start[1])
        return current_z

    def _footer(self) -> None:
        p = self.p
        a0 = " A0." if p.a0 else ""
        self.w.move(0, z=self.safe)
        self.w.line("M5")
        hx, hy, _ = get_home()
        home_x = num(hx) if "." in num(hx) else num(hx) + "."
        home_y = num(hy) if "." in num(hy) else num(hy) + "."
        if p.home:
            self.w.line("G91 G28 Z0.")
            self.w.line("G90")
            self.w.line(f"G28 X{home_x} Y{home_y}{a0}")
        else:
            self.w.line(f"G0 X{home_x} Y{home_y}")
        self.w.line("M30")
        self.w.line("%")

    def _levels(self, pass_: Pass) -> List[float]:
        depth = pass_.depth if pass_.depth is not None else self.p.total_depth
        return z_levels(depth, self.p.step_down)

    def _drill(self, pass_: Pass, approach: bool = True,
               current_z: Optional[float] = None) -> None:
        cx, cy = pass_.ring[0]
        depth = pass_.depth if pass_.depth is not None else self.p.total_depth
        if getattr(self.p, "drill_peck", False):
            levels = self._levels(pass_)
        else:
            levels = [abs(float(depth))]
        self._move_to_start((cx, cy), approach,
                            self.clear if current_z is None else current_z)
        for z in levels:
            self.w.move(1, z=z, f=self.p.plunge_feed)
            self.w.move(0, z=self.clear)

    def _lead_points(self, ring: Sequence[Point], lead_in: bool,
                     lead_out: bool) -> tuple[Point, Point]:
        if len(ring) < 2:
            return ring[0] if ring else (0.0, 0.0), ring[0] if ring else (0.0, 0.0)
        start, end = ring[0], ring[-1]
        entry = start
        if lead_in and len(ring) > 1:
            direction = (start[0] - ring[1][0], start[1] - ring[1][1])
            length = math.hypot(*direction)
            if length > 1e-9:
                scale = float(self.p.lead_length) / length
                entry = (start[0] + direction[0] * scale,
                         start[1] + direction[1] * scale)
        exit_point = end
        if lead_out and len(ring) > 1:
            direction = (end[0] - ring[-2][0], end[1] - ring[-2][1])
            length = math.hypot(*direction)
            if length > 1e-9:
                scale = float(self.p.lead_out_length) / length
                exit_point = (end[0] + direction[0] * scale,
                              end[1] + direction[1] * scale)
        return entry, exit_point

    def _cut(self, pass_: Pass, approach: bool = True,
             current_z: Optional[float] = None,
             lead_in: bool = False, lead_out: bool = False) -> None:
        ring = pass_.ring
        if len(ring) < 2:
            return
        levels = self._levels(pass_)
        cut_feed = pass_.feed if pass_.feed is not None else self.p.feed
        start = ring[0]
        closed = pass_.closed or _close(ring)
        entry, exit_point = self._lead_points(ring, lead_in, lead_out)
        previous = self._move_to_start(
            entry, approach, self.clear if current_z is None else current_z
        )
        last_level = len(levels) - 1
        for index, z in enumerate(levels):
            if lead_in and index < last_level:
                self.w.move(0, x=start[0], y=start[1])
            if self.p.ramp:
                self._ramp_entry(ring, previous, z, self.p.plunge_feed)
            else:
                self.w.move(1, z=z, f=self.p.plunge_feed)
            previous = z
            if lead_in and index == last_level and math.dist(entry, start) > 1e-9:
                self.w.move(1, x=start[0], y=start[1], f=cut_feed)
            if pass_.tabs and closed:
                self._cut_with_tabs(ring, z, cut_feed)
            else:
                for point in ring[1:]:
                    self.w.move(1, x=point[0], y=point[1], f=cut_feed)
            if (lead_out and index == last_level
                    and math.dist(exit_point, ring[-1]) > 1e-9):
                self.w.move(1, x=exit_point[0], y=exit_point[1], f=cut_feed)
                self.w.move(0, z=self.clear)
            if not closed and index < len(levels) - 1:
                self.w.move(0, z=self.clear)
                self.w.move(0, x=start[0], y=start[1])

    def _cut_once(self, pass_: Pass, approach: bool = True,
                  current_z: Optional[float] = None,
                  lead_in: bool = False, lead_out: bool = False) -> None:
        """Phay theo nét: hạ một lần đúng tổng sâu, cắt liên tục không nhấc."""
        ring = pass_.ring
        if len(ring) < 2:
            return
        depth = pass_.depth if pass_.depth is not None else self.p.total_depth
        cut_feed = pass_.feed if pass_.feed is not None else self.p.feed
        start = ring[0]
        entry, exit_point = self._lead_points(ring, lead_in, lead_out)
        self._move_to_start(
            entry, approach, self.clear if current_z is None else current_z
        )
        self.w.move(1, z=abs(depth), f=self.p.plunge_feed)
        if lead_in and math.dist(entry, start) > 1e-9:
            self.w.move(1, x=start[0], y=start[1], f=cut_feed)
        if pass_.arc and pass_.center and pass_.radius:
            self._arc_path(pass_, cut_feed)
        else:
            for point in ring[1:]:
                self.w.move(1, x=point[0], y=point[1], f=cut_feed)
        if lead_out and math.dist(exit_point, ring[-1]) > 1e-9:
            self.w.move(1, x=exit_point[0], y=exit_point[1], f=cut_feed)
            self.w.move(0, z=self.clear)

    def _arc_path(self, pass_: Pass, cut_feed: float) -> None:
        """Chạy cung hiện tại ở độ sâu đã hạ (không đổi Z)."""
        if not pass_.center:
            return
        center = pass_.center
        start = pass_.ring[0]
        if pass_.closed:
            opposite = (2 * center[0] - start[0], 2 * center[1] - start[1])
            self.w.arc(
                pass_.cw, opposite[0], opposite[1],
                center[0], center[1], start[0], start[1], cut_feed,
            )
            self.w.arc(
                pass_.cw, start[0], start[1],
                center[0], center[1], opposite[0], opposite[1], cut_feed,
            )
        else:
            end = pass_.ring[-1]
            self.w.arc(
                pass_.cw, end[0], end[1],
                center[0], center[1], start[0], start[1], cut_feed,
            )

    def _ramp_entry(
        self, ring: Sequence[Point], from_z: float, to_z: float, plunge: float
    ) -> None:
        angle = math.radians(max(1.0, min(45.0, self.p.ramp_angle)))
        p0, p1 = ring[0], ring[1] if len(ring) > 1 else ring[0]
        segment = math.dist(p0, p1)
        drop = abs(to_z - from_z)
        if segment <= 1e-9 or drop <= 1e-9:
            self.w.move(1, z=to_z, f=plunge)
            return
        ramp_len = min(segment, drop / math.tan(angle))
        fraction = ramp_len / segment
        steps = max(1, int(math.ceil(ramp_len / 2.0)))
        for step in range(1, steps + 1):
            t = step / steps
            x = p0[0] + (p1[0] - p0[0]) * fraction * t
            y = p0[1] + (p1[1] - p0[1]) * fraction * t
            z = from_z + (to_z - from_z) * t
            self.w.move(1, x=x, y=y, z=z, f=plunge)
        if ramp_len < segment:
            self.w.move(1, z=to_z, f=plunge)

    def _cut_with_tabs(self, ring: Sequence[Point], z: float, cut_feed: float) -> None:
        p = self.p
        count = max(1, int(p.tab_count))
        total = sum(math.dist(a, b) for a, b in zip(ring, ring[1:]))
        if total <= 0:
            for point in ring[1:]:
                self.w.move(1, x=point[0], y=point[1], f=cut_feed)
            return
        tab_z = z - p.tab_height
        span = total / count
        regions = [
            ((k + 0.5) * span - p.tab_width / 2.0,
             (k + 0.5) * span + p.tab_width / 2.0)
            for k in range(count)
        ]

        def height_at(distance: float) -> float:
            return tab_z if any(lo <= distance <= hi for lo, hi in regions) else z

        traveled = 0.0
        current = z
        for a, b in zip(ring, ring[1:]):
            segment = math.dist(a, b)
            if segment < 1e-12:
                continue
            s0, s1 = traveled, traveled + segment
            stops = {s0, s1}
            for lo, hi in regions:
                for boundary in (lo, hi):
                    if s0 < boundary < s1:
                        stops.add(boundary)
            for distance in sorted(stops):
                t = (distance - s0) / segment
                x = a[0] + (b[0] - a[0]) * t
                y = a[1] + (b[1] - a[1]) * t
                target = height_at(distance)
                if target != current:
                    self.w.move(1, z=target, f=cut_feed)
                    current = target
                self.w.move(1, x=x, y=y, f=cut_feed)
            traveled = s1
        if current != z:
            self.w.move(1, z=z, f=cut_feed)

    def _cut_arc(self, pass_: Pass, approach: bool = True,
                 current_z: Optional[float] = None) -> None:
        if not pass_.center or not pass_.radius:
            self._cut(pass_, approach, current_z)
            return
        levels = self._levels(pass_)
        cut_feed = pass_.feed if pass_.feed is not None else self.p.feed
        center = pass_.center
        start = pass_.ring[0]
        self._move_to_start(
            start, approach, self.clear if current_z is None else current_z
        )
        for z in levels:
            self.w.move(1, z=z, f=self.p.plunge_feed)
            if pass_.closed:
                opposite = (2 * center[0] - start[0], 2 * center[1] - start[1])
                self.w.arc(
                    pass_.cw, opposite[0], opposite[1],
                    center[0], center[1], start[0], start[1], cut_feed,
                )
                self.w.arc(
                    pass_.cw, start[0], start[1],
                    center[0], center[1], opposite[0], opposite[1], cut_feed,
                )
            else:
                end = pass_.ring[-1]
                self.w.arc(
                    pass_.cw, end[0], end[1],
                    center[0], center[1], start[0], start[1], cut_feed,
                )


def _close(ring: Sequence[Point]) -> bool:
    return len(ring) > 2 and math.dist(ring[0], ring[-1]) < 1e-3
