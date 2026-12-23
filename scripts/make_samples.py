"""Regenerate the DXF samples and their reference .nc outputs.

Run with: python scripts/make_samples.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import ezdxf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.dxf_loader import load_drawing  # noqa: E402
from core.gcode import generate, write_program  # noqa: E402
from core.models import Operation, Params  # noqa: E402
from core.presets import machine_defaults  # noqa: E402

SAMPLES = ROOT / "samples"


def _new_doc():
    return ezdxf.new("R2010")


def _rect(msp, x0, y0, x1, y1, layer="0"):
    msp.add_lwpolyline(
        [(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
        close=True,
        dxfattribs={"layer": layer},
    )


def _circle(msp, cx, cy, r, layer="0"):
    msp.add_circle((cx, cy), r, dxfattribs={"layer": layer})


def make_reference_45():
    """45 simple contours: the regression fixture for the Mach3 post."""
    doc = _new_doc()
    msp = doc.modelspace()
    for row in range(5):
        for col in range(9):
            x = col * 20.0
            y = row * 15.0
            _rect(msp, x, y, x + 12, y + 8)
    dxf = SAMPLES / "reference_45cuts.dxf"
    doc.saveas(str(dxf))
    params = Params(
        tool_dia=5, total_depth=1.2, step_down=1.2, safe_z=10, clear_z=0.5,
        feed=500, plunge_feed=400, spindle_rpm=3500, stepover=2,
        tool_number=2, program_name="KHUON_ROUTER_ATM_1301_KEP",
    )
    loaded = load_drawing(dxf)
    result = generate(
        loaded.entities,
        {e.id: Operation(e.id, "OUT") for e in loaded.entities},
        params,
    )
    write_program(result.text, SAMPLES / "KHUON_ROUTER_ATM_1301_kep.NC")
    return result


def make_example(name, builder, operations):
    doc = _new_doc()
    builder(doc.modelspace())
    dxf = SAMPLES / f"{name}.dxf"
    doc.saveas(str(dxf))
    loaded = load_drawing(dxf)
    result = generate(loaded.entities, operations(loaded), machine_defaults())
    write_program(result.text, SAMPLES / f"{name}.nc")


def main():
    SAMPLES.mkdir(parents=True, exist_ok=True)
    reference = make_reference_45()
    print(f"reference: {len(reference.plan.passes)} passes")

    def outer(msp):
        _rect(msp, 0, 0, 100, 60, "OUTER")
        _circle(msp, 50, 30, 10, "HOLE")

    make_example(
        "sample_outer_hole",
        outer,
        lambda loaded: {
            e.id: Operation(e.id, "OUT" if e.layer == "OUTER" else "IN")
            for e in loaded.entities
        },
    )

    def pocket(msp):
        _rect(msp, 0, 0, 80, 50, "POCKET")
        for index in range(3):
            _circle(msp, 15 + index * 25, 25, 3, "DRILL")

    make_example(
        "sample_pocket_drill",
        pocket,
        lambda loaded: {
            e.id: Operation(e.id, "POCKET" if e.layer == "POCKET" else "DRILL")
            for e in loaded.entities
        },
    )

    def engrave(msp):
        msp.add_line((0, 0), (100, 0), dxfattribs={"layer": "ENGRAVE"})
        msp.add_line((0, 0), (0, 50), dxfattribs={"layer": "ENGRAVE"})
        _rect(msp, 30, 15, 70, 35, "ENGRAVE")

    make_example(
        "sample_engrave",
        engrave,
        lambda loaded: {e.id: Operation(e.id, "ON") for e in loaded.entities},
    )
    print("samples written to", SAMPLES)


if __name__ == "__main__":
    main()
