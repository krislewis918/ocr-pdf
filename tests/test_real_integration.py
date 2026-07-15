from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader
from pypdf import PdfWriter
from pypdf._text_extraction import mult
from pypdf.generic import RectangleObject

from ocr_app.ocr_service import OCRProcessor

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TOOLS_READY = all(
    path.is_file()
    for path in (
        PROJECT_ROOT / "tools" / "tesseract" / "tesseract.exe",
        PROJECT_ROOT / "tools" / "tesseract" / "tessdata" / "eng.traineddata",
        PROJECT_ROOT / "tools" / "poppler" / "Library" / "bin" / "pdfinfo.exe",
        PROJECT_ROOT / "tools" / "poppler" / "Library" / "bin" / "pdftoppm.exe",
    )
)


@pytest.mark.skipif(
    not TOOLS_READY, reason="Bundled Tesseract/Poppler are not available"
)
def test_real_scanned_pdf_to_compact_searchable_pdf(tmp_path: Path) -> None:
    """E2E thật: giữ ảnh nguồn và chỉ thêm text layer OCR."""
    image = Image.new("RGB", (1654, 2339), "white")
    draw = ImageDraw.Draw(image)
    font_path = Path("C:/Windows/Fonts/arial.ttf")
    font = (
        ImageFont.truetype(str(font_path), 82)
        if font_path.is_file()
        else ImageFont.load_default()
    )
    draw.text((140, 600), "HELLO OCR PDF 12345", fill="black", font=font)

    original_box_source = tmp_path / "scanned-input-zero-origin.pdf"
    image.save(original_box_source, "PDF", resolution=150.0)
    image.close()

    # Mô phỏng đúng PDF thực tế đã phát hiện lỗi: MediaBox có gốc âm. Nội dung
    # trang vẫn ở hệ tọa độ cũ, nên pdftoppm sẽ thêm khoảng trống tương ứng khi
    # render và lớp OCR phải được dịch ngược về gốc âm lúc ghép.
    original_reader = PdfReader(original_box_source)
    source = tmp_path / "scanned-input.pdf"
    source_writer = PdfWriter()
    source_writer.append(original_reader)
    source_page = source_writer.pages[0]
    width = float(source_page.mediabox.width)
    height = float(source_page.mediabox.height)
    shifted_box = RectangleObject([-120, -160, width - 120, height - 160])
    source_page.mediabox = shifted_box
    source_page.cropbox = RectangleObject(shifted_box)
    with source.open("wb") as stream:
        source_writer.write(stream)
    source_writer.close()
    assert not (PdfReader(source).pages[0].extract_text() or "").strip()

    processor = OCRProcessor(base_dir=PROJECT_ROOT)
    result = processor.process(source, work_directory=tmp_path / "work")

    searchable_reader = PdfReader(result.outputs.searchable_pdf)
    assert len(searchable_reader.pages) == 1
    searchable_page = searchable_reader.pages[0]
    assert "HELLO OCR PDF 12345" in (searchable_page.extract_text() or "").upper()

    text_positions: list[tuple[str, float, float]] = []

    def collect_text_position(
        text: str,
        current_transform: list[float],
        text_matrix: list[float],
        _font: object,
        _font_size: float,
    ) -> None:
        if text.strip():
            effective = mult(text_matrix, current_transform)
            text_positions.append((text, float(effective[4]), float(effective[5])))

    searchable_page.extract_text(visitor_text=collect_text_position)
    hello_positions = [
        (x, y) for text, x, y in text_positions if "HELLO" in text.upper()
    ]
    assert hello_positions
    hello_x, _ = hello_positions[0]
    assert hello_x == pytest.approx(140 / 150 * 72, abs=20)
    assert (
        result.outputs.searchable_pdf.stat().st_size < source.stat().st_size + 100_000
    )
