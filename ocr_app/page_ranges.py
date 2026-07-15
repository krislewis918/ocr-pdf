"""Phân tích phạm vi trang như 1-5, 8, 12-20."""

from __future__ import annotations

import re

from .errors import ValidationError

_PART_PATTERN = re.compile(r"^(\d+)(?:\s*-\s*(\d+))?$")


def parse_page_range(value: str | None, total_pages: int) -> list[int]:
    """Trả về danh sách trang tăng dần, không trùng; rỗng nghĩa là tất cả."""
    text = (value or "").strip()
    if not text:
        return list(range(1, total_pages + 1))

    pages: set[int] = set()
    for raw_part in text.split(","):
        part = raw_part.strip()
        match = _PART_PATTERN.fullmatch(part)
        if not match:
            raise ValidationError("Phạm vi trang không hợp lệ. Ví dụ: 1-5, 8, 12-20.")
        start = int(match.group(1))
        end = int(match.group(2) or start)
        if start < 1 or end < start:
            raise ValidationError("Phạm vi trang không hợp lệ. Ví dụ: 1-5, 8, 12-20.")
        if end > total_pages:
            raise ValidationError(
                f"File PDF có {total_pages} trang. Hãy chọn các trang từ 1 đến {total_pages}."
            )
        pages.update(range(start, end + 1))

    if not pages:
        raise ValidationError("Hãy chọn ít nhất một trang để OCR.")
    return sorted(pages)


def format_page_range(pages: list[int], total_pages: int) -> str:
    """Chuẩn hóa danh sách trang thành chuỗi ngắn gọn để lưu/hiển thị."""
    if pages == list(range(1, total_pages + 1)):
        return ""
    if not pages:
        return ""

    groups: list[str] = []
    start = previous = pages[0]
    for page in pages[1:]:
        if page == previous + 1:
            previous = page
            continue
        groups.append(str(start) if start == previous else f"{start}-{previous}")
        start = previous = page
    groups.append(str(start) if start == previous else f"{start}-{previous}")
    return ", ".join(groups)
