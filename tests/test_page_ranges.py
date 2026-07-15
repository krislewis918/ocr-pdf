import pytest

from ocr_app.errors import ValidationError
from ocr_app.page_ranges import format_page_range, parse_page_range


def test_empty_range_means_all_pages() -> None:
    assert parse_page_range("", 4) == [1, 2, 3, 4]


def test_range_is_sorted_and_deduplicated() -> None:
    assert parse_page_range("5, 1-3, 2, 8-9", 10) == [1, 2, 3, 5, 8, 9]


@pytest.mark.parametrize("value", ["0", "3-2", "1,,2", "abc", "1-11"])
def test_invalid_ranges_are_rejected(value: str) -> None:
    with pytest.raises(ValidationError):
        parse_page_range(value, 10)


def test_format_range_compacts_consecutive_pages() -> None:
    assert format_page_range([1, 2, 3, 5, 8, 9], 10) == "1-3, 5, 8-9"
    assert format_page_range([1, 2, 3], 3) == ""
