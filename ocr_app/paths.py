"""Tạo đường dẫn đầu ra an toàn và không ghi đè file cũ."""

from __future__ import annotations

import tempfile
from pathlib import Path

from .models import OutputPaths


def unique_path(
    directory: Path, stem: str, suffix: str, reserved: set[Path] | None = None
) -> Path:
    """Trả về tên chưa tồn tại, thêm _2, _3... nếu cần."""
    reserved = reserved or set()
    candidate = directory / f"{stem}{suffix}"
    counter = 2
    while candidate.exists() or candidate in reserved:
        candidate = directory / f"{stem}_{counter}{suffix}"
        counter += 1
    return candidate


def build_output_paths(
    source: Path, output_directory: Path | None = None
) -> OutputPaths:
    """Đặt searchable PDF vào thư mục user chọn hoặc cạnh file nguồn."""
    directory = (output_directory or source.parent).expanduser().resolve()
    reserved = {source.resolve()}
    searchable_pdf = unique_path(
        directory, f"{source.stem}_searchable", ".pdf", reserved
    )
    return OutputPaths(searchable_pdf=searchable_pdf)


def create_stage_path(final_path: Path) -> Path:
    """Tạo file .part cùng ổ đĩa để os.replace() có tính nguyên tử."""
    handle = tempfile.NamedTemporaryFile(
        mode="wb",
        prefix=f".{final_path.stem}-",
        suffix=f"{final_path.suffix}.part",
        dir=final_path.parent,
        delete=False,
    )
    handle.close()
    return Path(handle.name)
