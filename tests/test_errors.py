from ocr_app.errors import ProcessingError


def test_expected_errors_are_localized_for_english_ui() -> None:
    error = ProcessingError("Không đủ dung lượng trống để hoàn tất OCR.")
    assert error.localized("vi") == "Không đủ dung lượng trống để hoàn tất OCR."
    assert (
        error.localized("en") == "There is not enough free disk space to complete OCR."
    )


def test_dynamic_page_error_is_localized_without_exposing_vietnamese() -> None:
    error = ProcessingError("Không thể xử lý trang 18 của file PDF.")
    assert error.localized("en") == "Page 18 could not be processed."
