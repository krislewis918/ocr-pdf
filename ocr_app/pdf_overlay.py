"""Tạo searchable PDF bằng cách giữ trang nguồn và ghép lớp text OCR."""

from __future__ import annotations

import logging
from pathlib import Path

from pypdf import PdfReader, PdfWriter, Transformation
from pypdf.generic import RectangleObject

from .errors import ProcessingError
from .models import PageAdjustment

LOGGER = logging.getLogger(__name__)
# Một số PDF hợp lệ nhưng có xref cũ khiến pypdf ghi hàng nghìn warning khi tự sửa.
logging.getLogger("pypdf").setLevel(logging.ERROR)


def _overlay_transformation(
    destination_box: RectangleObject,
    layer_box: RectangleObject,
    deskew_degrees: float = 0.0,
) -> Transformation:
    """Đưa toàn bộ hệ tọa độ của lớp OCR vào đúng MediaBox trang nguồn."""
    destination_left = float(destination_box.left)
    destination_bottom = float(destination_box.bottom)
    destination_width = float(destination_box.width)
    destination_height = float(destination_box.height)
    layer_left = float(layer_box.left)
    layer_bottom = float(layer_box.bottom)
    layer_width = float(layer_box.width)
    layer_height = float(layer_box.height)

    if min(destination_width, destination_height, layer_width, layer_height) <= 0:
        raise ValueError("kích thước trang PDF không hợp lệ")

    # pdftoppm render theo MediaBox. Tesseract tạo lớp chữ với gốc thường là
    # (0, 0), trong khi MediaBox của PDF nguồn có thể bắt đầu ở tọa độ âm hoặc
    # khác 0. Vì vậy phải chuẩn hóa gốc lớp OCR, scale, rồi dịch đến gốc đích.
    transformation = Transformation().translate(tx=-layer_left, ty=-layer_bottom)
    if deskew_degrees:
        # Ảnh OCR đã được deskew nhưng hình gốc được giữ nguyên. Xoay ngược lớp
        # chữ quanh tâm để tọa độ quay về đúng scan gốc trước khi scale vào PDF.
        transformation = (
            transformation
            .translate(tx=-layer_width / 2, ty=-layer_height / 2)
            .rotate(-deskew_degrees)
            .translate(tx=layer_width / 2, ty=layer_height / 2)
        )
    return (
        transformation
        .scale(
            sx=destination_width / layer_width,
            sy=destination_height / layer_height,
        )
        .translate(tx=destination_left, ty=destination_bottom)
    )


def validate_text_layer(path: Path, page_number: int) -> None:
    """Xác nhận artifact chỉ có một trang PDF hợp lệ."""
    try:
        reader = PdfReader(path, strict=False)
        if len(reader.pages) != 1:
            raise ValueError("text layer không có đúng một trang")
    except Exception as exc:
        raise ProcessingError(
            f"Lớp text OCR của trang {page_number} không hợp lệ.", str(exc)
        ) from exc


def is_completed_output(
    path: Path,
    expected_pages: int,
    pipeline_version: int | None = None,
    language: str | None = None,
) -> bool:
    """Nhận diện file mà app đã ghi xong trước khi trạng thái job kịp được lưu."""
    if not path.is_file():
        return False
    try:
        reader = PdfReader(path, strict=False)
        metadata = reader.metadata or {}
        valid = (
            len(reader.pages) == expected_pages
            and str(metadata.get("/Producer", "")) == "OCR PDF"
            and all(
                float(page.mediabox.width) > 0 and float(page.mediabox.height) > 0
                for page in reader.pages
            )
        )
        if pipeline_version is not None and pipeline_version >= 2:
            valid = valid and str(metadata.get("/OCRPDFPipeline", "")) == str(
                pipeline_version
            )
        if language is not None and pipeline_version is not None and pipeline_version >= 2:
            valid = valid and str(metadata.get("/OCRPDFLanguage", "")) == language
        return valid
    except Exception:
        return False


def merge_text_layers(
    source: Path,
    selected_pages: list[int],
    layer_paths: dict[int, Path],
    output: Path,
    adjustments: dict[int, PageAdjustment] | None = None,
    pipeline_version: int = 1,
    language: str = "eng",
) -> None:
    """Giữ nguyên nội dung trang nguồn và ghép text layer theo đúng kích thước."""
    writer = PdfWriter()
    try:
        reader = PdfReader(source, strict=False)
        if any(page < 1 or page > len(reader.pages) for page in selected_pages):
            raise ValueError("danh sách trang vượt quá PDF nguồn")

        # append() giữ lại stream ảnh đã nén của trang nguồn thay vì rasterize lại.
        writer.append(
            reader,
            pages=[page_number - 1 for page_number in selected_pages],
            import_outline=len(selected_pages) == len(reader.pages),
        )
        metadata: dict[str, str] = {}
        if reader.metadata:
            metadata.update({
                str(key): str(value)
                for key, value in reader.metadata.items()
                if value is not None
            })
        metadata["/Producer"] = "OCR PDF"
        metadata["/OCRPDFPipeline"] = str(pipeline_version)
        metadata["/OCRPDFLanguage"] = language
        writer.add_metadata(metadata)

        for output_index, page_number in enumerate(selected_pages):
            layer_path = layer_paths.get(page_number)
            if layer_path is None:
                raise ValueError(f"thiếu text layer của trang {page_number}")

            destination_page = writer.pages[output_index]
            if destination_page.rotation:
                # Poppler render theo hướng hiển thị. Đưa /Rotate vào content để
                # MediaBox của trang đích khớp hệ tọa độ lớp chữ Tesseract.
                destination_page.transfer_rotation_to_content()
            adjustment = (adjustments or {}).get(page_number, PageAdjustment())
            if adjustment.rotation_clockwise:
                destination_page.rotate(adjustment.rotation_clockwise)
                destination_page.transfer_rotation_to_content()
            layer_page = PdfReader(layer_path, strict=False).pages[0]
            destination_page.merge_transformed_page(
                layer_page,
                _overlay_transformation(
                    destination_page.mediabox,
                    layer_page.mediabox,
                    adjustment.deskew_degrees,
                ),
                over=True,
                expand=False,
            )

        with output.open("wb") as stream:
            writer.write(stream)
    except ProcessingError:
        raise
    except Exception as exc:
        raise ProcessingError("Không thể hoàn tất file PDF.", str(exc)) from exc
    finally:
        writer.close()

    try:
        if not is_completed_output(
            output,
            len(selected_pages),
            pipeline_version=pipeline_version,
            language=language,
        ):
            raise ValueError("file không vượt qua kiểm tra cấu trúc sau khi ghép")
    except Exception as exc:
        output.unlink(missing_ok=True)
        raise ProcessingError("File PDF kết quả không hợp lệ.", str(exc)) from exc
