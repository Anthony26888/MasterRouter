"""Tests for parameter validation and project (de)serialization."""

from __future__ import annotations

from core.models import Entity, Operation, Params, Project
from tests.conftest import basic_params, rectangle


def test_validate_ok():
    assert basic_params().validate() == []


def test_validate_errors():
    params = Params(tool_dia=0, total_depth=2, step_down=3, safe_z=0.2, clear_z=0.5)
    errors = params.validate()
    assert any("Đường kính dao" in e for e in errors)
    assert any("Bước xuống" in e for e in errors)
    assert any("Z lùi dao" in e for e in errors)


def test_safety_warnings():
    params = Params(total_depth=20, stock_thickness=10, step_down=8, tool_dia=5)
    warnings = params.safety_warnings()
    assert any("chiều dày phôi" in w for w in warnings)
    assert any("lớn hơn đường kính dao" in w for w in warnings)


def test_project_roundtrip():
    params = basic_params()
    entity = Entity(3, "cut", rectangle(0, 0, 10, 10), True, "LWPOLYLINE")
    project = Project(
        source_path="/tmp/x.dxf",
        entities=[entity],
        operations={"3": Operation(3, "OUT")},
        params=params,
    )
    restored = Project.from_dict(project.to_dict())
    assert restored.entities[0].points == entity.points
    assert restored.operations["3"].kind == "OUT"
    assert restored.params.tool_dia == params.tool_dia


def test_project_roundtrip_preserves_ui_state():
    from core.models import Project

    project = Project(
        source_path="drawing.dxf",
        entities=[],
        operations={"3": Operation(3, "CUT")},
        params=Params(),
        rotate_angle=90,
        current_kind="CUT",
        created_ids=[3, 5],
        created_labels={"3": "Hình vuông", "5": "Cạnh #5"},
        show_toolpath=False,
        show_limits=False,
    )
    restored = Project.from_dict(project.to_dict())
    assert restored.rotate_angle == 90
    assert restored.current_kind == "CUT"
    assert restored.created_ids == [3, 5]
    assert restored.created_labels == {"3": "Hình vuông", "5": "Cạnh #5"}
    assert restored.show_toolpath is False
    assert restored.show_limits is False
    assert restored.operations["3"].kind == "CUT"


def test_project_from_old_dict_uses_defaults():
    from core.models import Project

    restored = Project.from_dict({"version": 1, "entities": [], "params": {}})
    assert restored.rotate_angle == 0
    assert restored.current_kind == "ON"
    assert restored.created_ids == []
    assert restored.show_toolpath is True


def test_drill_peck_defaults_off_and_roundtrips():
    assert Params().drill_peck is False
    params = Params(drill_peck=True)
    restored = Params.from_dict(params.to_dict())
    assert restored.drill_peck is True
    legacy = params.to_dict()
    legacy.pop("drill_peck")
    assert Params.from_dict(legacy).drill_peck is False
