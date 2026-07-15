"""Tạo nội dung chẩn đoán có thể sao chép từ hộp thoại lỗi."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from .errors import AppError


def build_error_report(
    error: AppError,
    localized_message: str,
    log_path: Path,
    app_version: str,
) -> str:
    return "\n".join(
        (
            "OCR PDF error report",
            f"Time (UTC): {datetime.now(UTC).isoformat(timespec='seconds')}",
            f"Version: {app_version}",
            f"Error type: {type(error).__name__}",
            f"Message: {localized_message}",
            f"Technical: {error.technical_message}",
            f"Log: {log_path}",
        )
    )
