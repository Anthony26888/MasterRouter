"""High-level G-code generation and program statistics."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Sequence

from .geometry import polyline_length
from .models import Entity, Operation, Params
from .posts.mach3 import Mach3Post
from .toolpath import ToolpathPlan, apply_offset, plan_toolpaths, start_offset, z_levels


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
        count = (1 if p.kind == "CUT" else len(z_levels(
            p.depth if p.depth is not None else params.total_depth,
            params.step_down,
        )))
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
) -> GenerateResult:
    """Plan toolpaths and render a Mach3 program."""
    plan = plan_toolpaths(entities, operations, params)
    plan = apply_offset(plan, *start_offset(params))
    text = Mach3Post(params).render(plan) if plan.passes else ""
    cut, rapid, minutes = estimate(plan, params)
    warnings = list(plan.warnings)
    warnings.extend(params.safety_warnings())
    return GenerateResult(text, plan, warnings, cut, rapid, minutes)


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
