"""Tự phát hiện và kiểm tra Tesseract/Poppler trên Windows."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import subprocess

import pytesseract
from pytesseract import TesseractError, TesseractNotFoundError

from .errors import DependencyError
from .models import DependencyPaths
from .subprocess_utils import (
    configure_hidden_external_processes,
    hidden_subprocess_kwargs,
)


def _existing_file(candidates: list[Path]) -> Path | None:
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    return None


def _program_directories() -> list[Path]:
    directories: list[Path] = []
    for name in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        value = os.environ.get(name)
        if value:
            directories.append(Path(value))
    return directories


def find_tesseract(base_dir: Path) -> Path:
    """Ưu tiên engine đóng gói cùng app để ngôn ngữ và phiên bản luôn đồng nhất."""
    candidates: list[Path] = []
    configured = os.environ.get("TESSERACT_CMD")
    if configured:
        candidates.append(Path(configured).expanduser())

    candidates.extend(
        [
            base_dir / "tools" / "tesseract" / "tesseract.exe",
            base_dir / "tesseract" / "tesseract.exe",
        ]
    )

    on_path = shutil.which("tesseract") or shutil.which("tesseract.exe")
    if on_path:
        candidates.append(Path(on_path))

    for root in _program_directories():
        candidates.extend(
            [
                root / "Tesseract-OCR" / "tesseract.exe",
                root / "Programs" / "Tesseract-OCR" / "tesseract.exe",
            ]
        )

    result = _existing_file(candidates)
    if result is None:
        raise DependencyError(
            "Không tìm thấy Tesseract OCR. Hãy cài Tesseract 5, chọn dữ liệu English "
            "và thêm thư mục Tesseract-OCR vào PATH, rồi mở lại ứng dụng."
        )
    return result


def find_tessdata(tesseract_cmd: Path) -> Path | None:
    """Tìm tessdata đi cùng engine; None cho phép bản hệ thống dùng cấu hình riêng."""
    candidate = tesseract_cmd.parent / "tessdata"
    return candidate.resolve() if candidate.is_dir() else None


def _is_poppler_bin(directory: Path) -> bool:
    pdfinfo = directory / ("pdfinfo.exe" if os.name == "nt" else "pdfinfo")
    pdftoppm = directory / ("pdftoppm.exe" if os.name == "nt" else "pdftoppm")
    return pdfinfo.is_file() and pdftoppm.is_file()


def find_poppler_bin(base_dir: Path) -> Path | None:
    """Trả về thư mục bin, hoặc None nếu Poppler đã có trong PATH."""
    configured = os.environ.get("POPPLER_PATH")
    candidates: list[Path] = []
    if configured:
        configured_path = Path(configured).expanduser()
        candidates.extend(
            [
                configured_path,
                configured_path / "bin",
                configured_path / "Library" / "bin",
            ]
        )

    candidates.extend(
        [
            base_dir / "tools" / "poppler" / "Library" / "bin",
            base_dir / "tools" / "poppler" / "bin",
            base_dir / "poppler" / "Library" / "bin",
            base_dir / "poppler" / "bin",
        ]
    )
    for candidate in candidates:
        if _is_poppler_bin(candidate):
            return candidate.resolve()

    if shutil.which("pdfinfo") and shutil.which("pdftoppm"):
        return None

    raise DependencyError(
        "Không tìm thấy Poppler. Hãy tải Poppler cho Windows và thêm thư mục chứa "
        "pdfinfo.exe, pdftoppm.exe vào PATH, hoặc đặt biến môi trường POPPLER_PATH."
    )


def _validate_poppler(poppler_bin: Path | None) -> None:
    tools = (("pdfinfo", "-v"), ("pdftoppm", "-h"))
    for tool_name, argument in tools:
        executable_name = f"{tool_name}.exe" if os.name == "nt" else tool_name
        executable = (
            poppler_bin / executable_name
            if poppler_bin
            else Path(shutil.which(tool_name) or executable_name)
        )
        try:
            completed = subprocess.run(
                [str(executable), argument],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
                **hidden_subprocess_kwargs(),
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise DependencyError(
                f"Đã tìm thấy Poppler nhưng không thể chạy {executable_name}. Hãy kiểm tra "
                "lại bản Poppler và kiến trúc 64-bit.",
                str(exc),
            ) from exc
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout).strip()
            raise DependencyError(
                f"Poppler không hoạt động đúng. Hãy thử chạy '{tool_name} {argument}' trong PowerShell.",
                detail,
            )


def resolve_and_validate_dependencies(base_dir: Path) -> DependencyPaths:
    """Phát hiện công cụ và xác nhận đủ dữ liệu English, Vietnamese, orientation."""
    configure_hidden_external_processes()
    tesseract_cmd = find_tesseract(base_dir)
    tessdata_dir = find_tessdata(tesseract_cmd)
    poppler_bin = find_poppler_bin(base_dir)
    pytesseract.pytesseract.tesseract_cmd = str(tesseract_cmd)

    try:
        pytesseract.get_tesseract_version()
        tessdata_config = (
            f'--tessdata-dir "{tessdata_dir}"' if tessdata_dir is not None else ""
        )
        languages = pytesseract.get_languages(config=tessdata_config)
    except (TesseractNotFoundError, TesseractError, OSError) as exc:
        raise DependencyError(
            "Đã tìm thấy Tesseract nhưng engine không chạy được. Hãy kiểm tra lại cài đặt "
            "và thử lệnh 'tesseract --version'.",
            str(exc),
        ) from exc

    missing_languages = sorted({"eng", "vie", "osd"}.difference(languages))
    if missing_languages:
        raise DependencyError(
            "Dữ liệu ngôn ngữ OCR chưa đầy đủ. Hãy cài lại ứng dụng.",
            "Thiếu: " + ", ".join(missing_languages),
        )

    _validate_poppler(poppler_bin)
    return DependencyPaths(
        tesseract_cmd=tesseract_cmd,
        poppler_bin=poppler_bin,
        tessdata_dir=tessdata_dir,
    )
