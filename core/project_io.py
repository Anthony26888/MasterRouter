"""Save and open Master Router projects (``.mrc``, JSON payload)."""

from __future__ import annotations

import json
from pathlib import Path

from .models import Project


def save_project(path: str | Path, project: Project) -> Path:
    """Write a project to disk and return the path."""
    filename = Path(path)
    filename.parent.mkdir(parents=True, exist_ok=True)
    filename.write_text(
        json.dumps(project.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return filename


def open_project(path: str | Path) -> Project:
    """Read a project from disk; raise ValueError on malformed data."""
    filename = Path(path)
    try:
        data = json.loads(filename.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Không đọc được dự án: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("File dự án không đúng định dạng.")
    return Project.from_dict(data)
