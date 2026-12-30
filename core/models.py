"""Core data models for the DXF -> G-code CAM application.

Pure Python dataclasses; no UI dependencies by design.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Literal, Optional, Tuple

Point = Tuple[float, float]
OpKind = Literal["OUT", "IN", "ON", "POCKET", "DRILL", "CUT"]


@dataclass
class Entity:
    """A flattened drawing entity (polyline) with optional circular metadata."""

    id: int
    layer: str
    points: List[Point]
    closed: bool
    source_type: str
    center: Optional[Point] = None
    radius: Optional[float] = None
    start_angle: Optional[float] = None
    end_angle: Optional[float] = None
    is_circle: bool = False
    group_id: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize for project files."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Entity":
        """Deserialize from a project file."""
        data = dict(data)
        data["points"] = [tuple(p) for p in data["points"]]
        data["center"] = tuple(data["center"]) if data.get("center") else None
        return cls(**data)

    @property
    def is_arc(self) -> bool:
        """Return True when the entity stores an original DXF arc/circle."""
        return self.center is not None and self.radius is not None


@dataclass
class Operation:
    """Machining operation assigned to a drawing entity."""

    entity_id: int
    kind: OpKind
    depth: Optional[float] = None
    feed: Optional[float] = None
    tabs: bool = False

    def to_dict(self) -> Dict[str, Any]:
        """Serialize for project files."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Operation":
        """Deserialize from a project file."""
        return cls(**data)


@dataclass
class Params:
    """All machining, safety, post-processor and simulation parameters."""

    tool_dia: float = 5.0
    total_depth: float = 1.2
    step_down: float = 1.2
    safe_z: float = 10.0
    feed: float = 500.0
    plunge_feed: float = 400.0
    spindle_rpm: int = 3500
    stepover: float = 2.0

    clear_z: float = 0.5
    tool_number: int = 2
    program_name: str = "DXF2NC"
    material: str = ""
    stock_thickness: float = 18.0
    machine_x: float = 0.0
    machine_y: float = 0.0
    translate_x: float = 0.0
    translate_y: float = 0.0
    use_anchor: bool = False
    use_start_offset: bool = False
    start_x: float = 0.0
    start_y: float = 0.0
    anchor_x: float = 0.0
    anchor_y: float = 0.0

    a0: bool = True
    toolchange: bool = True
    home: bool = True
    crlf: bool = True

    climb: bool = True
    pocket_outside_in: bool = False
    ramp: bool = False
    drill_peck: bool = False
    ramp_angle: float = 3.0
    lead_in: bool = False
    lead_length: float = 3.0
    lead_out: bool = False
    lead_out_length: float = 3.0
    tabs: bool = False
    tab_width: float = 3.0
    tab_height: float = 2.0
    tab_count: int = 4
    roughing: bool = False
    finish_allowance: float = 0.2
    curve_mode: str = "linear"

    flatten_tol: float = 0.02
    join_tol: float = 0.01
    sim_cell: float = 0.5
    rapid_rate: float = 3000.0

    def to_dict(self) -> Dict[str, Any]:
        """Serialize for project/preset files."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Params":
        """Deserialize from a project/preset file, ignoring unknown keys."""
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})

    def validate(self) -> List[str]:
        """Return a list of human-readable errors; empty means safe to export."""
        errors: List[str] = []
        checks = [
            ("tool_dia", self.tool_dia, "Đường kính dao"),
            ("total_depth", self.total_depth, "Tổng chiều sâu"),
            ("step_down", self.step_down, "Bước xuống"),
            ("safe_z", self.safe_z, "Z lùi dao"),
            ("feed", self.feed, "Tốc độ cắt"),
            ("plunge_feed", self.plunge_feed, "Tốc độ đâm"),
            ("stepover", self.stepover, "Bước ngang"),
        ]
        for _, value, label in checks:
            if value <= 0:
                errors.append(f"{label} phải lớn hơn 0.")
        if self.step_down > self.total_depth > 0:
            errors.append("Bước xuống không được lớn hơn tổng chiều sâu.")
        if self.clear_z < 0:
            errors.append("Z tiếp cận nhanh không được âm.")
        if self.safe_z <= self.clear_z:
            errors.append("Z lùi dao phải lớn hơn Z tiếp cận nhanh.")
        if self.spindle_rpm <= 0:
            errors.append("Tốc độ trục chính phải lớn hơn 0.")
        if self.curve_mode not in ("linear", "arc"):
            errors.append("Kiểu xuất cung không hợp lệ.")
        if self.tabs and (self.tab_count < 1 or self.tab_width <= 0 or self.tab_height <= 0):
            errors.append("Tab: số lượng/rộng/cao phải hợp lệ.")
        if self.roughing and self.finish_allowance <= 0:
            errors.append("Lượng dư cắt tinh phải lớn hơn 0.")
        return errors

    def safety_warnings(self) -> List[str]:
        """Return non-blocking safety warnings."""
        warnings: List[str] = []
        if self.total_depth > self.stock_thickness + 1.0:
            warnings.append(
                f"Tổng chiều sâu {self.total_depth} mm lớn hơn chiều dày phôi "
                f"{self.stock_thickness} mm (nguy cơ cắt vào bàn máy)."
            )
        if self.step_down > self.tool_dia:
            warnings.append(
                f"Bước xuống {self.step_down} mm lớn hơn đường kính dao "
                f"{self.tool_dia} mm."
            )
        return warnings


@dataclass
class Group:
    """Nhóm hình được chọn trên canvas, dùng để căn riêng vào điểm cố định."""

    ids: List[int] = field(default_factory=list)
    offset_x: float = 0.0
    offset_y: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Serialize for project files."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Group":
        """Deserialize from a project file."""
        return cls(
            ids=[int(i) for i in data.get("ids", [])],
            offset_x=float(data.get("offset_x", 0.0)),
            offset_y=float(data.get("offset_y", 0.0)),
        )


@dataclass
class Project:
    """Complete saved project (drawing, operations, parameters and source path)."""

    version: int = 1
    source_path: str = ""
    entities: List[Entity] = field(default_factory=list)
    operations: Dict[str, Operation] = field(default_factory=dict)
    params: Params = field(default_factory=Params)
    rotate_angle: int = 0
    current_kind: str = "ON"
    created_ids: List[int] = field(default_factory=list)
    created_labels: Dict[str, str] = field(default_factory=dict)
    show_toolpath: bool = True
    show_limits: bool = True
    groups: List[Group] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the whole project as JSON-compatible data."""
        return {
            "version": self.version,
            "source_path": self.source_path,
            "entities": [e.to_dict() for e in self.entities],
            "operations": {str(k): v.to_dict() for k, v in self.operations.items()},
            "params": self.params.to_dict(),
            "rotate_angle": int(self.rotate_angle),
            "current_kind": str(self.current_kind),
            "created_ids": [int(i) for i in self.created_ids],
            "created_labels": {str(k): str(v) for k, v in self.created_labels.items()},
            "show_toolpath": bool(self.show_toolpath),
            "show_limits": bool(self.show_limits),
            "groups": [g.to_dict() for g in self.groups],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Load a project from JSON-compatible data (old files still work)."""
        return cls(
            version=int(data.get("version", 1)),
            source_path=str(data.get("source_path", "")),
            entities=[Entity.from_dict(e) for e in data.get("entities", [])],
            operations={
                str(k): Operation.from_dict(v) for k, v in data.get("operations", {}).items()
            },
            params=Params.from_dict(data.get("params", {})),
            rotate_angle=int(data.get("rotate_angle", 0) or 0),
            current_kind=str(data.get("current_kind", "ON") or "ON"),
            created_ids=[int(i) for i in data.get("created_ids", [])],
            created_labels={
                str(k): str(v) for k, v in data.get("created_labels", {}).items()
            },
            show_toolpath=bool(data.get("show_toolpath", True)),
            show_limits=bool(data.get("show_limits", True)),
            groups=[Group.from_dict(g) for g in data.get("groups", [])],
        )
