"""High-level G-code generation and program statistics."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

from .geometry import polyline_length
from .models import Entity, Operation, Params
from .posts.mach3 import Mach3Post
from .toolpath import (
    ToolpathPlan,
    apply_entity_offsets,
    apply_offset,
    plan_toolpaths,
    start_offset,
    z_levels,
)


@dataclass
class GenerateResult:
    """Everything the UI needs after generating a program."""

    text: str
    plan: ToolpathPlan
    warnings: List[str]
    cut_length: float
    rapid_length: float
    estimated_time: float

    @property
    def ok(self) -> bool:
        """Return True when at least one pass was produced."""
        return bool(self.plan.passes) and bool(self.text)


def estimate(plan: ToolpathPlan, params: Params) -> tuple[float, float, float]:
    """Return (cut length mm, rapid length mm, estimated minutes)."""
    cut = rapid = minutes = 0.0
    position = (0.0, 0.0)
    open_indices = [
        index for index, pass_ in enumerate(plan.passes)
        if pass_.kind != "DRILL" and not pass_.closed
    ]
    first_open = open_indices[0] if open_indices else -1
    last_open = open_indices[-1] if open_indices else -1
    for index, p in enumerate(plan.passes):
        distance = polyline_length(p.ring)
        if p.kind == "CUT":
            count = 1
        elif p.kind == "DRILL" and not getattr(params, "drill_peck", False):
            count = 1
        else:
            count = len(z_levels(
                p.depth if p.depth is not None else params.total_depth,
                params.step_down,
            ))
        feed = p.feed if p.feed is not None else params.feed
        cutoff = max(1.0, feed)
        cut += distance * count
        minutes += distance * count / cutoff
        if params.lead_in and index == first_open:
            cut += abs(params.lead_length)
            minutes += abs(params.lead_length) / cutoff
        if params.lead_out and index == last_open:
            cut += abs(params.lead_out_length)
            minutes += abs(params.lead_out_length) / cutoff
        minutes += count * (abs(params.safe_z) + abs(params.clear_z)) / max(
            1.0, params.rapid_rate
        ) / 60.0
        start = p.ring[0]
        rapid += ((start[0] - position[0]) ** 2 + (start[1] - position[1]) ** 2) ** 0.5
        position = p.ring[-1]
    rapid += ((position[0]) ** 2 + (position[1]) ** 2) ** 0.5
    return cut, rapid, minutes


def generate(
    entities: Sequence[Entity],
    operations: Dict[int, Operation],
    params: Params,
    entity_offsets: Dict[int, Tuple[float, float]] | None = None,
) -> GenerateResult:
    """Plan toolpaths and render a Mach3 program.

    ``entity_offsets`` dịch riêng từng entity (nhóm được căn vào điểm G);
    entity không có offset thì giữ nguyên.
    """
    plan = plan_toolpaths(entities, operations, params)
    if getattr(params, "use_anchor", False):
        dx, dy = float(params.translate_x), float(params.translate_y)
    else:
        dx, dy = start_offset(params)
    plan = apply_offset(plan, dx, dy)
    plan = apply_entity_offsets(plan, entity_offsets)
    text = Mach3Post(params).render(plan) if plan.passes else ""
    if text and entity_offsets:
        text = _insert_group_comment(text, entity_offsets)
    cut, rapid, minutes = estimate(plan, params)
    warnings = list(plan.warnings)
    warnings.extend(params.safety_warnings())
    return GenerateResult(text, plan, warnings, cut, rapid, minutes)


def _insert_group_comment(
    text: str, offsets: Dict[int, Tuple[float, float]],
) -> str:
    """Thêm comment (GROUPS ...) ngay sau dòng O0000 trong header."""
    moved = {
        entity_id: (round(dx, 3), round(dy, 3))
        for entity_id, (dx, dy) in offsets.items()
        if abs(dx) > 1e-9 or abs(dy) > 1e-9
    }
    if not moved:
        return text
    detail = " ".join(
        f"E{eid}X{dx}Y{dy}" for eid, (dx, dy) in sorted(moved.items())
    )
    comment = f"(GROUPS {len(moved)} {detail})"
    lines = text.split("\r\n")
    for index, line in enumerate(lines):
        if line.startswith("O0000"):
            lines.insert(index + 1, comment)
            break
    return "\r\n".join(lines)


def write_program(text: str, path: str | Path, crlf: bool = True) -> Path:
    """Write G-code with explicit line endings, independent of the OS."""
    filename = Path(path)
    filename.parent.mkdir(parents=True, exist_ok=True)
    lines = text.replace("\r\n", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    separator = "\r\n" if crlf else "\n"
    filename.write_text(separator.join(lines) + separator, encoding="ascii")
    return filename
