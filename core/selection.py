"""Quy tắc bật/tắt lựa chọn nét cho canvas và bảng gia công."""

from __future__ import annotations

from typing import Dict


def toggle_selected(selection: Dict[int, str], entity_id: int, kind: str) -> bool:
    """Bật/tắt ``entity_id`` trong ``selection`` (sửa trực tiếp dict).

    Nét đã có trong selection sẽ bị bỏ, bất kể kiểu gia công hiện tại.
    Trả về True nếu nét được chọn sau khi gọi.
    """
    if entity_id in selection:
        selection.pop(entity_id, None)
        return False
    selection[entity_id] = kind
    return True
