from pathlib import Path

from ocr_app.error_reporting import build_error_report
from ocr_app.errors import ProcessingError


def test_error_report_contains_copyable_diagnostics() -> None:
    report = build_error_report(
        ProcessingError("OCR không hoàn tất.", "engine exit code 1"),
        "OCR could not be completed.",
        Path("D:/OCR Data/logs/app.log"),
        "1.2.0",
    )

    assert "Version: 1.2.0" in report
    assert "engine exit code 1" in report
    assert "D:\\OCR Data\\logs\\app.log" in report or "D:/OCR Data/logs/app.log" in report
