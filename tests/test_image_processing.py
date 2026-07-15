from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
import pytest

from ocr_app.image_processing import (
    enhance_if_faint,
    estimate_deskew_angle,
    prepare_ocr_image,
)


def _font(size: int = 34) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = Path("C:/Windows/Fonts/arial.ttf")
    return ImageFont.truetype(str(path), size) if path.is_file() else ImageFont.load_default()


@pytest.mark.parametrize("skew", [-4.0, -2.0, 2.0, 4.0])
def test_deskew_estimator_returns_the_correction_angle(skew: float) -> None:
    image = Image.new("L", (900, 1200), 255)
    draw = ImageDraw.Draw(image)
    font = _font()
    for row in range(15):
        draw.text((70, 80 + row * 64), f"Deskew test line {row} 12345", fill=0, font=font)
    skewed = image.rotate(skew, expand=False, fillcolor=255)

    correction = estimate_deskew_angle(skewed)

    assert correction == pytest.approx(-skew, abs=0.2)


def test_faint_scan_is_enhanced_but_clear_sparse_text_is_preserved() -> None:
    faint = Image.new("L", (800, 500), 245)
    ImageDraw.Draw(faint).text((50, 150), "FAINT OCR 123", fill=175, font=_font(52))
    clear = Image.new("L", (800, 500), 255)
    ImageDraw.Draw(clear).text((50, 150), "CLEAR OCR 123", fill=0, font=_font(52))

    faint_result, faint_changed = enhance_if_faint(faint)
    clear_result, clear_changed = enhance_if_faint(clear)

    assert faint_changed
    assert faint_result.getextrema()[0] < faint.getextrema()[0]
    assert not clear_changed
    assert clear_result.tobytes() == clear.tobytes()


def test_prepare_rotates_page_clockwise_and_records_adjustment(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    target = tmp_path / "prepared.png"
    Image.new("L", (600, 900), 255).save(source)

    adjustment = prepare_ocr_image(
        source,
        target,
        rotation_clockwise=90,
        auto_deskew=False,
        enhance_faint_scan=False,
    )

    with Image.open(target) as result:
        assert result.size == (900, 600)
    assert adjustment.rotation_clockwise == 90
    assert adjustment.deskew_degrees == 0
