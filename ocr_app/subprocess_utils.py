"""Chạy các engine dòng lệnh mà không làm nhấp nháy cửa sổ console."""

from __future__ import annotations

import os
import subprocess
from typing import Any

from pdf2image import pdf2image as pdf2image_impl
from pytesseract import pytesseract as pytesseract_impl


_ORIGINAL_TESSERACT_SUBPROCESS_ARGS = pytesseract_impl.subprocess_args


def hidden_subprocess_kwargs() -> dict[str, object]:
    """Trả về tùy chọn ẩn console cho subprocess trên Windows."""
    if os.name != "nt":
        return {}

    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = subprocess.SW_HIDE
    return {
        "startupinfo": startupinfo,
        "creationflags": subprocess.CREATE_NO_WINDOW,
    }


def _apply_hidden_options(options: dict[str, Any]) -> dict[str, Any]:
    """Bổ sung cờ ẩn nhưng vẫn giữ các cờ mà thư viện đã thiết lập."""
    hidden = hidden_subprocess_kwargs()
    if not hidden:
        return options

    options.setdefault("startupinfo", hidden["startupinfo"])
    options["creationflags"] = int(options.get("creationflags", 0)) | int(
        hidden["creationflags"]
    )
    return options


def _hidden_popen(*args: Any, **kwargs: Any) -> subprocess.Popen[Any]:
    """Popen thay thế cho alias nội bộ của pdf2image."""
    return subprocess.Popen(*args, **_apply_hidden_options(kwargs))


def _hidden_tesseract_subprocess_args(
    include_stdout: bool = True,
) -> dict[str, Any]:
    """Giữ cấu hình redirect của pytesseract và thêm CREATE_NO_WINDOW."""
    options = _ORIGINAL_TESSERACT_SUBPROCESS_ARGS(include_stdout)
    return _apply_hidden_options(options)


def configure_hidden_external_processes() -> None:
    """Áp dụng workaround idempotent cho các subprocess của hai thư viện OCR."""
    if os.name != "nt":
        return

    # pdf2image import Popen thành alias riêng. Hai lệnh kiểm tra pdfinfo/version
    # của phiên bản 1.17 không truyền STARTUPINFO, nên cần thay alias này.
    pdf2image_impl.Popen = _hidden_popen

    # pytesseract đã dùng SW_HIDE; bổ sung CREATE_NO_WINDOW để không phụ thuộc
    # hành vi tạo console của từng bản Windows/PyInstaller.
    pytesseract_impl.subprocess_args = _hidden_tesseract_subprocess_args
