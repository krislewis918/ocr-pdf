"""Cấu hình log xoay vòng để chẩn đoán lỗi mà không làm đầy đĩa."""

from __future__ import annotations

import logging
import os
import tempfile
from logging.handlers import RotatingFileHandler
from pathlib import Path


def get_log_path(data_root: Path | None = None) -> Path:
    root = (
        data_root / "logs"
        if data_root is not None
        else Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "OCRPDFApp"
    )
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError:
        root = Path(tempfile.gettempdir())
    return root / "ocr_pdf_app.log"


def setup_logging(data_root: Path | None = None, force: bool = False) -> Path:
    path = get_log_path(data_root)
    root_logger = logging.getLogger()
    if force:
        for existing in root_logger.handlers[:]:
            root_logger.removeHandler(existing)
            existing.close()
    if not root_logger.handlers:
        try:
            handler: logging.Handler = RotatingFileHandler(
                path,
                maxBytes=1_000_000,
                backupCount=2,
                encoding="utf-8",
            )
        except OSError:
            handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
        )
        root_logger.addHandler(handler)
        root_logger.setLevel(logging.INFO)
    return path
