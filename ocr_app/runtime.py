"""Xác định thư mục ứng dụng khi chạy source hoặc bản PyInstaller."""

from __future__ import annotations

import sys
from pathlib import Path


def application_directory() -> Path:
    """Trả về thư mục chứa app.py hoặc OCR PDF.exe.

    PyInstaller đặt module vào bundle tạm/nội bộ, vì vậy không thể dùng __file__ để
    tìm các engine portable sau khi cài. sys.executable luôn trỏ đúng file EXE mà
    người dùng chạy, kể cả họ chọn cài ở ổ C:, D: hay thư mục tùy ý.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent
