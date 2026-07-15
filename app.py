"""Điểm khởi chạy ứng dụng OCR PDF trên Windows."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ocr_app import __version__
from ocr_app.dependencies import resolve_and_validate_dependencies
from ocr_app.errors import AppError
from ocr_app.logging_utils import setup_logging
from ocr_app.runtime import application_directory
from ocr_app.settings import AppSettings


def _configure_console_encoding() -> None:
    """Cho phép lệnh chẩn đoán in tiếng Việt trên mọi Windows codepage."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


def _check_dependencies() -> int:
    """Kiểm tra nhanh Tesseract và Poppler mà không cần mở giao diện."""
    try:
        dependencies = resolve_and_validate_dependencies(application_directory())
    except AppError as exc:
        print(f"[LỖI] {exc.user_message}", file=sys.stderr)
        return 1

    poppler = (
        str(dependencies.poppler_bin) if dependencies.poppler_bin else "Windows PATH"
    )
    print("[OK] Các công cụ OCR đã sẵn sàng.")
    print(f"Tesseract: {dependencies.tesseract_cmd}")
    print(f"Poppler:   {poppler}")
    print("Ngôn ngữ: eng, vie, eng+vie")
    return 0


def main() -> int:
    _configure_console_encoding()
    parser = argparse.ArgumentParser(description="Ứng dụng desktop OCR PDF")
    parser.add_argument(
        "--check-dependencies",
        action="store_true",
        help="kiểm tra engine PDF/OCR và dữ liệu ngôn ngữ eng, vie, osd",
    )
    parser.add_argument("--version", action="version", version=f"OCR PDF {__version__}")
    args = parser.parse_args()

    settings = AppSettings.load()
    # Lần chạy đầu chưa tạo log trên ổ hệ thống; OCRApplication sẽ cấu hình log
    # sau khi user đã chọn Thư mục dữ liệu OCR.
    if settings.configured or args.check_dependencies:
        setup_logging(Path(settings.data_root) if settings.configured else None)
    if args.check_dependencies:
        return _check_dependencies()

    # Import Tkinter muộn để lệnh --check-dependencies vẫn dùng được ở môi trường headless.
    from ocr_app.gui import run_gui

    run_gui()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
