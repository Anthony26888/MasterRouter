"""M4 tests: Mach3 syntax, modal output, round-trip and golden file."""

from __future__ import annotations

import math
import re
from pathlib import Path

from core.gcode import generate, write_program
from core.gcode_parser import parse_text
from core.models import Entity, Operation
from tests.conftest import basic_params, rectangle, write_dxf

ALLOWED = set("GOMSTHFXYZIJAPXY")
ALLOWED = {c for c in "GOMSTHFXYZIJAP"}


def _program(points):
    entity = Entity(0, "0", list(points), True, "LWPOLYLINE")
    return generate([entity], {0: Operation(0, "OUT")}, basic_params())


def test_format_and_allowed_words():
    result = _program(rectangle(0, 0, 100, 60))
    text = result.text
    assert text.startswith("%\r\n")
    assert text.endswith("%\r\n")
    assert "\n" not in text.replace("\r\n", "")
    assert "O0000(DXF2NC)" in text
    assert "G0 G17 G40 G49 G80 G90" in text
    assert "T2 M6" in text
    assert "G43 H2" in text
    assert "G43 H2 Z10" not in text
    assert "Z.5" in text
    assert "G1 Z1.2 F400." in text
    assert "G91 G28 Z0." in text
    for line in text.splitlines():
        code = re.sub(r"\([^)]*\)|;.*", "", line).strip()
        if not code or code == "%":
            continue
        letters = {c for c in code if c.isalpha()}
        assert letters <= ALLOWED, (line, letters - ALLOWED)
        assert not re.search(r"\b(nan|inf)\b|[eE][-+]?\d", code), line


def test_modal_output():
    result = _program(rectangle(0, 0, 100, 60))
    body = result.text.splitlines()
    assert body.count("G1 Z1.2 F400.") == 1
    assert sum(1 for line in body if line.startswith("G0 Z10")) >= 1
    assert any(line.startswith("X") and "F500." in line for line in body)


def test_roundtrip_bounds():
    result = _program(rectangle(0, 0, 100, 60))
    parsed = parse_text(result.text)
    x0, y0, x1, y1 = parsed.bounds()
    assert math.isclose(x0, -2.5, abs_tol=0.01)
    assert math.isclose(y0, -2.5, abs_tol=0.01)
    assert math.isclose(x1, 102.5, abs_tol=0.01)
    assert math.isclose(y1, 62.5, abs_tol=0.01)
    assert math.isclose(result.cut_length, 105 * 2 + 65 * 2, abs_tol=1.0)


def test_write_program_uses_crlf(tmp_path):
    text = _program(rectangle(0, 0, 10, 10)).text
    path = write_program(text, tmp_path / "out.nc", crlf=True)
    raw = path.read_bytes()
    assert b"\n" in raw and raw.count(b"\r\n") > 0
    assert raw.replace(b"\r\n", b"").count(b"\n") == 0


def test_vietnamese_program_name_is_ascii():
    entity = Entity(0, "0", rectangle(0, 0, 10, 10), True, "LWPOLYLINE")
    params = basic_params()
    params.program_name = "Khuông Gỗ (ATM)"
    params.material = "Gỗ MDF"
    text = generate([entity], {0: Operation(0, "OUT")}, params).text
    assert "O0000(KHUONG GO ATM)" in text
    text.encode("ascii")


def test_golden_file(tmp_path):
    """The reference file was produced from 45 known-good cuts on this machine."""
    sample = Path(__file__).resolve().parents[1] / "samples" / "KHUON_ROUTER_ATM_1301_kep.NC"
    assert sample.exists(), "Thiếu file mẫu chuẩn trong samples/"
    segments = []
    for row in range(5):
        for col in range(9):
            x = col * 20.0
            y = row * 15.0
            segments.append(rectangle(x, y, x + 12, y + 8))
    dxf = write_dxf(tmp_path / "golden.dxf", segments)
    from core.dxf_loader import load_drawing

    loaded = load_drawing(dxf)
    result = generate(
        loaded.entities,
        {e.id: Operation(e.id, "OUT") for e in loaded.entities},
        basic_params(),
    )
    expected_lines = sample.read_text(encoding="ascii").replace("\r\n", "\n").splitlines()
    actual_lines = result.text.replace("\r\n", "\n").splitlines()
    start = expected_lines.index("T2 M6")
    assert actual_lines[start:] == expected_lines[start:]


def test_cut_kind_plunges_once_and_does_not_lift_between_segments():
    from core.shapes import make_square

    params = basic_params()
    params.total_depth = 3.0
    params.step_down = 1.0
    entity = make_square(1, (-50.0, -50.0), 40.0)
    result = generate([entity], {1: Operation(1, "CUT")}, params)
    body = result.text

    assert "G1 Z3 F400." in body
    assert body.count("Z.5") == 1
    assert not any(line.strip() in ("Z1", "Z2") for line in body)
    plunge_index = body.index("G1 Z3 F400.")
    lift_index = body.index("G0 Z10", plunge_index)
    between = body[plunge_index:lift_index]
    assert "Z.5" not in between
    movement_lines = [line for line in between.splitlines()
                      if line.startswith("X") or line.startswith("Y")]
    assert len(movement_lines) >= 4


def test_cut_kind_open_edge_keeps_kind_and_depth():
    from core.shapes import make_line

    params = basic_params()
    params.total_depth = 3.0
    params.step_down = 1.0
    entity = make_line(1, (-50.0, -50.0), 40.0)
    result = generate([entity], {1: Operation(1, "CUT")}, params)
    assert result.plan.passes[0].kind == "CUT"
    assert result.plan.passes[0].depth == 3.0
    assert "G1 Z3 F400." in result.text


def test_home_footer_uses_x_minus_200_y_zero():
    result = _program(rectangle(0, 0, 100, 60))
    assert "G91 G28 Z0." in result.text
    assert "G90\r\nG28 X-200. Y0." in result.text


def test_same_group_does_not_lift_even_when_far():
    from core.shapes import make_square

    e1 = make_square(1, (-50.0, -50.0), 10.0)
    e2 = make_square(2, (300.0, 300.0), 10.0)
    e1.group_id = e2.group_id = 7
    operations = {1: Operation(1, "OUT"), 2: Operation(2, "OUT")}
    same = generate([e1, e2], operations, basic_params()).text
    assert same.count("G0 Z10") == 1

    e2.group_id = 8
    different = generate([e1, e2], operations, basic_params()).text
    assert different.count("G0 Z10") == 2


def test_lead_in_and_lead_out_for_open_edge():
    from core.shapes import make_line

    params = basic_params()
    params.lead_in = True
    params.lead_out = True
    params.lead_length = 3.0
    params.lead_out_length = 4.0
    entity = make_line(1, (0.0, 0.0), 40.0, 0.0)
    text = generate([entity], {1: Operation(1, "ON")}, params).text
    lines = text.splitlines()
    assert "X-3" in lines
    assert "X44" in lines
    plunge = lines.index("G1 Z1.2 F400.")
    assert lines[plunge + 1] == "X0. F500."
    assert lines.index("X-3") < plunge
    assert "X0." not in lines[:plunge]


def test_lead_can_be_disabled():
    from core.shapes import make_line

    params = basic_params()
    params.lead_in = False
    params.lead_out = False
    entity = make_line(1, (0.0, 0.0), 40.0, 0.0)
    text = generate([entity], {1: Operation(1, "ON")}, params).text
    lines = text.splitlines()
    assert "X-3" not in lines
    assert "X43" not in lines


def test_lead_is_off_by_default():
    from core.models import Params

    params = Params()
    assert params.lead_in is False
    assert params.lead_out is False


def test_open_edges_of_same_shape_are_cut_continuously():
    from core.geometry import explode_entity
    from core.models import Params
    from core.shapes import make_rectangle

    rect = make_rectangle(1, (-88.931, -92.306), 30.5, 5.5, anchor_mode="center")
    edges = explode_entity(rect, 100)
    operations = {e.id: Operation(e.id, "ON") for e in edges}
    params = Params(
        tool_dia=2, total_depth=3.9, step_down=3.9,
        safe_z=20, clear_z=15, feed=100, plunge_feed=75,
        spindle_rpm=3000, material="NHUA ABS",
    )
    text = generate(edges, operations, params).text
    body = text.splitlines()
    plunge = body.index("G1 Z3.9 F75.")
    lift = body.index("G0 Z20", plunge)
    between = body[plunge + 1:lift]
    assert between == [
        "X-73.681 F100.",
        "Y-95.056",
        "X-104.181",
        "Y-89.556",
    ]
    assert not any("G0" in line for line in between)
    desc = generate(edges, operations, params)
    assert math.isclose(desc.cut_length, 2 * (30.5 + 5.5), abs_tol=1e-6)


def test_chain_cut_plunges_once_and_does_not_repeat():
    from core.geometry import explode_entity
    from core.models import Params
    from core.shapes import make_square

    edges = explode_entity(make_square(1, (-100.0, -100.0), 40.0), 10)
    operations = {e.id: Operation(e.id, "CUT") for e in edges}
    params = Params(total_depth=3.0, step_down=1.0)
    body = generate(edges, operations, params).text.splitlines()
    plunge = body.index("G1 Z3 F400.")
    lift = body.index("G0 Z10", plunge)
    between = body[plunge:lift]
    assert between.count("G1 Z3 F400.") == 1
    assert between.count("X-80 F500.") == 1
    assert between.count("Y-120") == 1
    assert between.count("X-120") == 1
    assert between.count("Y-80") == 1
    assert not any(line.startswith("Z") for line in between)
    assert not any(line.startswith("G0") for line in between)


def test_chain_on_repeats_without_lifting_for_multiple_depth_levels():
    from core.geometry import explode_entity
    from core.models import Params
    from core.shapes import make_square

    edges = explode_entity(make_square(1, (-100.0, -100.0), 40.0), 10)
    operations = {e.id: Operation(e.id, "ON") for e in edges}
    params = Params(total_depth=3.0, step_down=1.0)
    body = generate(edges, operations, params).text.splitlines()
    plunge = body.index("G1 Z1 F400.")
    lift = body.index("G0 Z10", plunge)
    between = body[plunge:lift]
    assert between.count("G1 Z1 F400.") == 1
    assert between.count("Z2 F400.") == 1
    assert between.count("Z3 F400.") == 1
    assert between.count("X-80 F500.") == 3
    assert between.count("Y-120") == 3
    assert between.count("X-120") == 3
    assert between.count("Y-80") == 3
    assert not any(line.startswith("G0") or line == "Z10" or line == "Z.5"
                   for line in between)


def test_open_edges_with_gap_keep_rapid_move():
    from core.geometry import explode_entity
    from core.models import Params
    from core.shapes import make_rectangle

    rect = make_rectangle(1, (0.0, 0.0), 40.0, 20.0, anchor_mode="center")
    edges = explode_entity(rect, 10)
    edges[2] = edges[2].__class__(
        id=edges[2].id, layer=edges[2].layer,
        points=[(p[0] + 1.0, p[1]) for p in edges[2].points],
        closed=False, source_type=edges[2].source_type,
        group_id=edges[2].group_id,
    )
    operations = {e.id: Operation(e.id, "ON") for e in edges}
    text = generate(edges, operations, Params()).text
    assert any(line.startswith("G0 X") for line in text.splitlines())


def test_estimate_counts_lead_length():
    from core.shapes import make_line

    params = basic_params()
    params.lead_in = True
    params.lead_out = True
    params.lead_length = 3.0
    params.lead_out_length = 4.0
    entity = make_line(1, (0.0, 0.0), 40.0, 0.0)
    result = generate([entity], {1: Operation(1, "ON")}, params)
    assert result.cut_length == 40.0 + 3.0 + 4.0


def test_drill_default_single_plunge():
    """DRILL mặc định: khoan 1 lần xuống tổng chiều sâu, không chia step_down."""
    from core.models import Params
    from core.shapes import make_circle

    circle = make_circle(1, (0.0, 0.0), 10.0)
    params = Params(total_depth=11.0, step_down=2.0, clear_z=0.5, safe_z=20.0)
    text = generate([circle], {1: Operation(1, "DRILL")}, params).text
    lines = text.splitlines()
    assert "G1 Z11 F400." in lines
    assert "G1 Z2 F400." not in lines
    assert "G1 Z4" not in lines
    assert "G1 Z10" not in lines
    plunge = lines.index("G1 Z11 F400.")
    assert lines[plunge + 1] == "G0 Z.5"


def test_drill_peck_opt_in_splits_by_step_down():
    from core.models import Params
    from core.shapes import make_circle

    circle = make_circle(1, (0.0, 0.0), 10.0)
    params = Params(
        total_depth=11.0, step_down=2.0, clear_z=0.5, safe_z=20.0,
        drill_peck=True,
    )
    lines = generate([circle], {1: Operation(1, "DRILL")}, params).text.splitlines()
    for z in ("G1 Z2 F400.", "G1 Z4", "G1 Z6", "G1 Z8", "G1 Z10", "G1 Z11"):
        assert z in lines
    assert lines.count("G0 Z.5") == 6


def test_drill_single_plunge_estimate_matches():
    from core.models import Params
    from core.shapes import make_circle

    circle = make_circle(1, (0.0, 0.0), 10.0)
    base = Params(total_depth=11.0, step_down=2.0)
    once = generate([circle], {1: Operation(1, "DRILL")}, base)
    peck = Params(total_depth=11.0, step_down=2.0, drill_peck=True)
    many = generate([circle], {1: Operation(1, "DRILL")}, peck)
    assert once.estimated_time < many.estimated_time
