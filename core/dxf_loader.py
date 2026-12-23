"""DXF/DWG loading: flatten curves to polylines and join touching segments."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Sequence, Tuple

import ezdxf
from ezdxf import path as ezpath

from .geometry import merge_entities
from .models import Entity, Point

SUPPORTED = {"LINE", "ARC", "CIRCLE", "LWPOLYLINE", "POLYLINE", "SPLINE", "ELLIPSE"}


@dataclass
class LoadResult:
    """Entities read from a drawing plus non-fatal warnings."""

    entities: List[Entity] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def load_drawing(
    path: str | Path,
    flatten_tol: float = 0.02,
    join_tol: float = 0.01,
    translate: Tuple[float, float] = (0.0, 0.0),
) -> LoadResult:
    """Read a DXF (or DWG via ODA File Converter) into flattened entities.

    Unsupported entities are skipped with a warning instead of crashing.
    """
    filename = Path(path)
    if not filename.exists():
        raise FileNotFoundError(f"Không tìm thấy file: {filename}")

    if filename.suffix.lower() == ".dwg":
        from ezdxf.addons import odafc

        if not odafc.is_installed():
            raise RuntimeError(
                "Chưa cài ODA File Converter. Hãy cài đặt ODA File Converter "
                "(miễn phí) hoặc lưu bản vẽ sang DXF rồi mở lại."
            )
        doc = odafc.readfile(str(filename))
    else:
        doc = ezdxf.readfile(str(filename))

    result = LoadResult()
    skipped: dict[str, int] = {}
    entities: List[Entity] = []
    entity_id = 0

    for raw in doc.modelspace():
        kind = raw.dxftype()
        if kind not in SUPPORTED:
            skipped[kind] = skipped.get(kind, 0) + 1
            continue
        try:
            path_ = ezpath.make_path(raw)
            points: List[Point] = [
                (v.x + translate[0], v.y + translate[1])
                for v in path_.flattening(flatten_tol)
            ]
        except Exception as exc:  # noqa: BLE001 - bad entity must not crash the app
            result.warnings.append(f"Bỏ qua {kind} trên layer '{_layer(raw)}': {exc}")
            continue
        points = _dedupe(points)
        if len(points) < 2:
            continue

        center, radius = _circle_info(raw, translate)
        closed = kind == "CIRCLE" or math.dist(points[0], points[-1]) <= max(
            1e-3, join_tol
        )
        start_angle = end_angle = None
        if kind == "ARC":
            dxf = raw.dxf
            start_angle = float(dxf.start_angle)
            end_angle = float(dxf.end_angle)
        entities.append(
            Entity(
                id=entity_id,
                layer=_layer(raw),
                points=points,
                closed=closed,
                source_type=kind,
                center=center,
                radius=radius,
                start_angle=start_angle,
                end_angle=end_angle,
                is_circle=kind == "CIRCLE",
            )
        )
        entity_id += 1

    if skipped:
        detail = ", ".join(f"{name} ({count})" for name, count in sorted(skipped.items()))
        result.warnings.append(f"Đã bỏ qua đối tượng không hỗ trợ: {detail}.")
    result.entities = merge_entities(entities, join_tol) if join_tol > 0 else entities
    return result


def _layer(entity: object) -> str:
    """Return the layer name of a DXF entity, or '0' when unavailable."""
    try:
        return str(entity.dxf.layer)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        return "0"


def _circle_info(
    entity: object, translate: Tuple[float, float]
) -> Tuple[Point | None, float | None]:
    """Return translated center/radius for ARC and CIRCLE entities."""
    if entity.dxftype() not in ("ARC", "CIRCLE"):
        return None, None
    center = entity.dxf.center  # type: ignore[attr-defined]
    return (
        (float(center.x + translate[0]), float(center.y + translate[1])),
        float(entity.dxf.radius),  # type: ignore[attr-defined]
    )


def _dedupe(points: Sequence[Point], tol: float = 1e-7) -> List[Point]:
    """Remove consecutive duplicate points from flattened output."""
    result: List[Point] = []
    for point in points:
        if not result or math.dist(result[-1], point) > tol:
            result.append(point)
    return result
