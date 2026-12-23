"""Material parameter presets stored as JSON in the user's home directory."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

from .models import Params

DEFAULTS: Dict[str, dict] = {
    "MDF": {
        "tool_dia": 5, "total_depth": 6, "step_down": 3, "feed": 500,
        "plunge_feed": 300, "spindle_rpm": 3000, "stepover": 2.5,
        "material": "MDF",
    },
    "Gỗ thật": {
        "tool_dia": 6, "total_depth": 8, "step_down": 3, "feed": 450,
        "plunge_feed": 250, "spindle_rpm": 2800, "stepover": 3,
        "material": "GO THAT",
    },
    "Nhôm": {
        "tool_dia": 4, "total_depth": 2.5, "step_down": 1, "feed": 250,
        "plunge_feed": 150, "spindle_rpm": 5000, "stepover": 1.5,
        "material": "NHOM",
    },
    "Acrylic": {
        "tool_dia": 3.175, "total_depth": 3, "step_down": 1.5, "feed": 350,
        "plunge_feed": 200, "spindle_rpm": 4500, "stepover": 1.5,
        "material": "ACRYLIC",
    },
}


def preset_directory() -> Path:
    """Return the directory for user presets."""
    return Path.home() / ".masterrouter"


def load_presets() -> Dict[str, dict]:
    """Load user presets, falling back to built-in defaults."""
    path = preset_directory() / "material_presets.json"
    if not path.exists():
        return {key: dict(value) for key, value in DEFAULTS.items()}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {key: dict(value) for key, value in DEFAULTS.items()}
    return data if isinstance(data, dict) else dict(DEFAULTS)


def save_presets(presets: Dict[str, dict]) -> Path:
    """Persist presets as JSON and return the written path."""
    directory = preset_directory()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "material_presets.json"
    path.write_text(
        json.dumps(presets, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path


def preset_params(name: str) -> Params:
    """Build a Params object from a named preset."""
    presets = load_presets()
    return Params.from_dict(presets.get(name, {}))


def machine_defaults() -> Params:
    """Parameters that reproduce the known-good Mach3 reference file."""
    return Params(
        tool_dia=5,
        total_depth=1.2,
        step_down=1.2,
        safe_z=10,
        clear_z=0.5,
        feed=500,
        plunge_feed=400,
        spindle_rpm=3500,
        stepover=2,
        tool_number=2,
        program_name="DXF2NC",
        a0=True,
        toolchange=True,
        home=True,
        crlf=True,
    )
