from io import BytesIO
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject
import pytest

from ocr_app.errors import ProcessingError
from ocr_app.exporters import SearchablePdfExporter, publish_prepared_file
from ocr_app.pdf_overlay import _overlay_transformation
from ocr_app.models import PageAdjustment


def _blank_pdf(path: Path, pages: int = 1) -> None:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    with path.open("wb") as stream:
        writer.write(stream)
    writer.close()


def _blank_pdf_bytes() -> bytes:
    buffer = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.write(buffer)
    writer.close()
    return buffer.getvalue()


def test_searchable_pdf_exporter_preserves_selected_page_count(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source.pdf"
    _blank_pdf(source, pages=3)
    first_layer = tmp_path / "page-1.pdf"
    third_layer = tmp_path / "page-3.pdf"
    first_layer.write_bytes(_blank_pdf_bytes())
    third_layer.write_bytes(_blank_pdf_bytes())
    exporter = SearchablePdfExporter(source, tmp_path, [1, 3])
    exporter.register_layer(1, first_layer)
    exporter.register_layer(3, third_layer)
    output = tmp_path / "merged.pdf"

    exporter.merge(output)

    assert len(PdfReader(output).pages) == 2


def test_publish_never_overwrites_existing_output(tmp_path: Path) -> None:
    stage = tmp_path / "stage.part"
    final = tmp_path / "final.pdf"
    stage.write_bytes(b"new")
    final.write_bytes(b"old")

    with pytest.raises(ProcessingError, match="Không thể lưu file kết quả"):
        publish_prepared_file(stage, final)

    assert final.read_bytes() == b"old"


@pytest.mark.parametrize(
    ("rotation", "expected_size"),
    [
        (90, (792, 612)),
        (180, (612, 792)),
        (270, (792, 612)),
    ],
)
def test_rotated_source_page_is_normalized_before_overlay(
    tmp_path: Path,
    rotation: int,
    expected_size: tuple[int, int],
) -> None:
    source = tmp_path / f"rotated-{rotation}.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792).rotate(rotation)
    with source.open("wb") as stream:
        writer.write(stream)
    writer.close()
    layer = tmp_path / f"rotated-{rotation}-layer.pdf"
    layer_writer = PdfWriter()
    layer_writer.add_blank_page(width=expected_size[0], height=expected_size[1])
    with layer.open("wb") as stream:
        layer_writer.write(stream)
    layer_writer.close()
    output = tmp_path / "result.pdf"
    exporter = SearchablePdfExporter(source, tmp_path, [1])
    exporter.register_layer(1, layer)

    exporter.merge(output)

    page = PdfReader(output).pages[0]
    assert page.rotation == 0
    assert float(page.mediabox.width) == pytest.approx(expected_size[0])
    assert float(page.mediabox.height) == pytest.approx(expected_size[1])


def test_overlay_transformation_maps_nonzero_page_origins() -> None:
    destination = RectangleObject([-118.95, -158.22, 713.70, 999.72])
    layer = RectangleObject([0, 0, 832.56, 1157.76])

    transformation = _overlay_transformation(destination, layer)

    assert transformation.apply_on(layer.lower_left) == pytest.approx(
        destination.lower_left
    )
    assert transformation.apply_on(layer.upper_right) == pytest.approx(
        destination.upper_right
    )
    assert transformation.apply_on(
        (
            float(layer.left) + float(layer.width) / 2,
            float(layer.bottom) + float(layer.height) / 2,
        )
    ) == pytest.approx(
        (
            float(destination.left) + float(destination.width) / 2,
            float(destination.bottom) + float(destination.height) / 2,
        )
    )


def test_overlay_transformation_normalizes_layer_origin() -> None:
    destination = RectangleObject([20, 30, 620, 830])
    layer = RectangleObject([-10, -15, 290, 385])

    transformation = _overlay_transformation(destination, layer)

    assert transformation.apply_on(layer.lower_left) == pytest.approx(
        destination.lower_left
    )
    assert transformation.apply_on(layer.upper_right) == pytest.approx(
        destination.upper_right
    )


def test_merge_preserves_nonzero_cropbox(tmp_path: Path) -> None:
    source = tmp_path / "cropped-source.pdf"
    source_writer = PdfWriter()
    source_page = source_writer.add_blank_page(width=800, height=1000)
    source_page.mediabox = RectangleObject([-100, -120, 700, 880])
    source_page.cropbox = RectangleObject([-60, -80, 660, 840])
    with source.open("wb") as stream:
        source_writer.write(stream)
    source_writer.close()

    layer = tmp_path / "cropped-layer.pdf"
    layer_writer = PdfWriter()
    layer_writer.add_blank_page(width=800, height=1000)
    with layer.open("wb") as stream:
        layer_writer.write(stream)
    layer_writer.close()

    output = tmp_path / "cropped-result.pdf"
    exporter = SearchablePdfExporter(source, tmp_path, [1])
    exporter.register_layer(1, layer)
    exporter.merge(output)

    result_page = PdfReader(output).pages[0]
    assert tuple(float(value) for value in result_page.mediabox) == pytest.approx(
        (-100, -120, 700, 880)
    )
    assert tuple(float(value) for value in result_page.cropbox) == pytest.approx(
        (-60, -80, 660, 840)
    )


def test_detected_rotation_rotates_visible_page_and_layer_together(tmp_path: Path) -> None:
    source = tmp_path / "sideways.pdf"
    _blank_pdf(source)
    layer = tmp_path / "upright-layer.pdf"
    layer_writer = PdfWriter()
    layer_writer.add_blank_page(width=792, height=612)
    with layer.open("wb") as stream:
        layer_writer.write(stream)
    layer_writer.close()
    output = tmp_path / "upright.pdf"
    exporter = SearchablePdfExporter(
        source, tmp_path, [1], pipeline_version=2, language="eng"
    )
    exporter.register_layer(1, layer, PageAdjustment(rotation_clockwise=90))

    exporter.merge(output)

    page = PdfReader(output).pages[0]
    assert page.rotation == 0
    assert float(page.mediabox.width) == pytest.approx(792)
    assert float(page.mediabox.height) == pytest.approx(612)


def test_deskew_inverse_transform_keeps_page_center_fixed() -> None:
    box = RectangleObject([0, 0, 600, 800])

    transformation = _overlay_transformation(box, box, deskew_degrees=-3.0)

    assert transformation.apply_on((300, 400)) == pytest.approx((300, 400))
