"""Tạo PDF ảnh mẫu nhỏ để người dùng chạy thử OCR từ màn hình Hướng dẫn."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from PIL import Image
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parent.parent
TEMP_DIR = ROOT / "tmp" / "pdfs"
OUTPUT_DIR = ROOT / "output" / "pdf"
VECTOR_PDF = TEMP_DIR / "sample-vector.pdf"
OUTPUT_PDF = OUTPUT_DIR / "OCR-PDF-Sample.pdf"
POPPLER = ROOT / "tools" / "poppler" / "Library" / "bin" / "pdftoppm.exe"


def _header(pdf: canvas.Canvas, title: str, subtitle: str) -> None:
    width, height = A4
    pdf.setFillColor(HexColor("#173B57"))
    pdf.rect(0, height - 115, width, 115, fill=True, stroke=False)
    pdf.setFillColorRGB(1, 1, 1)
    pdf.setFont("Helvetica-Bold", 22)
    pdf.drawString(48, height - 62, title)
    pdf.setFont("Helvetica", 10.5)
    pdf.drawString(48, height - 86, subtitle)


def _footer(pdf: canvas.Canvas, page: int) -> None:
    width, _ = A4
    pdf.setStrokeColor(HexColor("#D4DCE2"))
    pdf.line(48, 46, width - 48, 46)
    pdf.setFillColor(HexColor("#52616B"))
    pdf.setFont("Helvetica", 9)
    pdf.drawString(48, 30, "OCR PDF sample document")
    pdf.drawRightString(width - 48, 30, f"Page {page}")


def _create_vector_source() -> None:
    width, height = A4
    pdf = canvas.Canvas(str(VECTOR_PDF), pagesize=A4)

    _header(
        pdf,
        "OCR PDF - Sample Document",
        "Use this image-only file to verify searchable text output.",
    )
    pdf.setFillColor(HexColor("#1F2D36"))
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawString(48, height - 155, "Quick test")
    lines = [
        "1. Open this PDF in OCR PDF.",
        "2. Keep All pages selected and choose an output folder.",
        "3. Select Start OCR and wait for the job to complete.",
        "4. Open the result and search for the phrase SAMPLE-2026.",
    ]
    pdf.setFont("Helvetica", 11)
    y = height - 184
    for line in lines:
        pdf.drawString(58, y, line)
        y -= 25

    pdf.setFillColor(HexColor("#EAF3F8"))
    pdf.roundRect(48, y - 56, width - 96, 62, 8, fill=True, stroke=False)
    pdf.setFillColor(HexColor("#173B57"))
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(64, y - 20, "Verification phrase")
    pdf.setFont("Courier-Bold", 15)
    pdf.drawString(64, y - 43, "SAMPLE-2026")
    _footer(pdf, 1)
    pdf.showPage()

    _header(
        pdf,
        "Example Content",
        "A second page checks multi-page progress and text recognition.",
    )
    pdf.setFillColor(HexColor("#1F2D36"))
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawString(48, height - 155, "Order summary")

    columns = (48, 286, 395, 500)
    top = height - 185
    pdf.setFillColor(HexColor("#173B57"))
    pdf.rect(48, top - 28, width - 96, 28, fill=True, stroke=False)
    pdf.setFillColorRGB(1, 1, 1)
    pdf.setFont("Helvetica-Bold", 10)
    for x, label in zip(columns, ("Item", "Quantity", "Unit price", "Total")):
        pdf.drawString(x + 8, top - 18, label)

    rows = (
        ("Document review", "2", "$45.00", "$90.00"),
        ("Archive scanning", "12", "$3.50", "$42.00"),
        ("Quality check", "1", "$28.00", "$28.00"),
    )
    pdf.setFont("Helvetica", 10)
    for index, row in enumerate(rows, start=1):
        y = top - 28 - index * 31
        pdf.setFillColor(HexColor("#F4F7F9") if index % 2 else HexColor("#FFFFFF"))
        pdf.rect(48, y, width - 96, 31, fill=True, stroke=False)
        pdf.setFillColor(HexColor("#1F2D36"))
        for x, value in zip(columns, row):
            pdf.drawString(x + 8, y + 10, value)

    y = top - 170
    pdf.setFillColor(HexColor("#1F2D36"))
    pdf.setFont("Helvetica", 11)
    pdf.drawString(48, y, "Reference: INV-10482")
    pdf.drawString(48, y - 24, "Date: July 14, 2026")
    pdf.drawString(48, y - 48, "Status: Ready for OCR")
    _footer(pdf, 2)
    pdf.save()


def _make_image_only_pdf() -> None:
    if not POPPLER.is_file():
        raise FileNotFoundError(f"Poppler not found: {POPPLER}")
    prefix = TEMP_DIR / "sample-page"
    subprocess.run(
        [str(POPPLER), "-r", "180", "-png", str(VECTOR_PDF), str(prefix)],
        check=True,
        capture_output=True,
    )
    page_images = sorted(TEMP_DIR.glob("sample-page-*.png"))
    if len(page_images) != 2:
        raise RuntimeError(f"Expected 2 rendered pages, found {len(page_images)}")

    pdf = canvas.Canvas(str(OUTPUT_PDF), pagesize=A4)
    for index, image_path in enumerate(page_images, start=1):
        jpeg_path = TEMP_DIR / f"sample-page-{index}.jpg"
        with Image.open(image_path) as image:
            image.convert("RGB").save(jpeg_path, "JPEG", quality=88, optimize=True)
        pdf.drawImage(str(jpeg_path), 0, 0, width=A4[0], height=A4[1])
        pdf.showPage()
    pdf.save()


def main() -> None:
    if TEMP_DIR.exists():
        shutil.rmtree(TEMP_DIR)
    TEMP_DIR.mkdir(parents=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    _create_vector_source()
    _make_image_only_pdf()
    print(OUTPUT_PDF)


if __name__ == "__main__":
    main()
