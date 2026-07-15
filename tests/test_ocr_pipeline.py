from pathlib import Path
import shutil
import subprocess
import threading

import pytest
from pypdf import PdfReader, PdfWriter

from ocr_app.errors import ProcessingError, UserCancelled, ValidationError
from ocr_app.models import DependencyPaths, OCRConfig, ProgressPhase
from ocr_app.ocr_service import OCRProcessor


def _blank_pdf(path: Path, pages: int) -> None:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    with path.open("wb") as stream:
        writer.write(stream)
    writer.close()


def _processor(tmp_path: Path) -> OCRProcessor:
    tesseract = tmp_path / "tesseract.exe"
    tesseract.write_bytes(b"binary")
    return OCRProcessor(
        base_dir=tmp_path,
        config=OCRConfig(
            pipeline_version=1,
            oem=3,
            auto_rotate=False,
            auto_deskew=False,
            enhance_faint_scan=False,
        ),
        dependency_resolver=lambda base: DependencyPaths(tesseract, None),
    )


def _mock_page_pipeline(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, calls: list[int]
) -> None:
    def fake_render(self, source, page_number, temp_dir, dependencies, controller):
        image = temp_dir / f"page-{page_number}.png"
        image.write_bytes(b"png")
        return image

    def fake_layer(self, image_path, page_number, temp_dir, dependencies, controller):
        calls.append(page_number)
        layer = temp_dir / f"layer-{page_number}.pdf"
        _blank_pdf(layer, 1)
        return layer

    monkeypatch.setattr(OCRProcessor, "_render_page", fake_render)
    monkeypatch.setattr(OCRProcessor, "_create_text_layer", fake_layer)
    monkeypatch.setattr(OCRProcessor, "_get_page_count", lambda *args: 2)


def test_pipeline_generates_searchable_pdf_once_per_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.pdf"
    _blank_pdf(source, 2)
    calls: list[int] = []
    _mock_page_pipeline(monkeypatch, tmp_path, calls)

    result = _processor(tmp_path).process(source)

    assert calls == [1, 2]
    assert result.outputs.searchable_pdf.exists()
    assert len(PdfReader(result.outputs.searchable_pdf).pages) == 2


def test_pipeline_accepts_custom_page_range(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.pdf"
    _blank_pdf(source, 2)
    calls: list[int] = []
    _mock_page_pipeline(monkeypatch, tmp_path, calls)

    result = _processor(tmp_path).process(source, page_range="2")

    assert calls == [2]
    assert result.selected_pages == (2,)
    assert len(PdfReader(result.outputs.searchable_pdf).pages) == 1


def test_request_rejects_non_pdf(tmp_path: Path) -> None:
    source = tmp_path / "source.txt"
    source.write_text("not pdf")

    with pytest.raises(ValidationError, match="định dạng .pdf"):
        OCRProcessor.validate_request(source)


def test_free_space_check_rejects_a_full_volume(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.pdf"
    source.write_bytes(b"pdf")
    monkeypatch.setattr(
        shutil, "disk_usage", lambda path: shutil._ntuple_diskusage(100, 100, 0)
    )

    with pytest.raises(ValidationError, match="dung lượng"):
        OCRProcessor._validate_free_space(source, tmp_path, tmp_path, 1, 1)


def test_cancel_after_first_page_keeps_persistent_layer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.pdf"
    _blank_pdf(source, 2)
    calls: list[int] = []
    _mock_page_pipeline(monkeypatch, tmp_path, calls)
    cancel_event = threading.Event()
    layers = tmp_path / "layers"

    def on_progress(update) -> None:
        if update.phase is ProgressPhase.PAGE_COMPLETE and update.completed_pages == 1:
            cancel_event.set()

    with pytest.raises(UserCancelled):
        _processor(tmp_path).process(
            source,
            cancel_event=cancel_event,
            progress_callback=on_progress,
            layer_directory=layers,
        )

    assert (layers / "page-000001.pdf").is_file()
    assert not (layers / "page-000002.pdf").exists()
    assert not list(tmp_path.glob("*.part"))


def test_resume_skips_existing_valid_layer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.pdf"
    _blank_pdf(source, 2)
    calls: list[int] = []
    _mock_page_pipeline(monkeypatch, tmp_path, calls)
    layers = tmp_path / "layers"
    layers.mkdir()
    _blank_pdf(layers / "page-000001.pdf", 1)

    completed: list[tuple[int, float]] = []
    result = _processor(tmp_path).process(
        source,
        layer_directory=layers,
        page_complete_callback=lambda page, duration: completed.append(
            (page, duration)
        ),
    )

    assert calls == [2]
    assert completed[0] == (1, 0.0)
    assert completed[1][0] == 2
    assert result.outputs.searchable_pdf.is_file()


def test_mocked_300_page_pdf_pipeline_preserves_page_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "large-source.pdf"
    _blank_pdf(source, 300)
    calls: list[int] = []

    def fake_render(self, source, page_number, temp_dir, dependencies, controller):
        image = temp_dir / "rendered.png"
        image.write_bytes(b"png")
        return image

    def fake_layer(self, image_path, page_number, temp_dir, dependencies, controller):
        calls.append(page_number)
        layer = temp_dir / f"layer-{page_number}.pdf"
        _blank_pdf(layer, 1)
        return layer

    monkeypatch.setattr(OCRProcessor, "_render_page", fake_render)
    monkeypatch.setattr(OCRProcessor, "_create_text_layer", fake_layer)
    monkeypatch.setattr(OCRProcessor, "_get_page_count", lambda *args: 300)

    result = _processor(tmp_path).process(source)

    assert len(calls) == 300
    assert len(PdfReader(result.outputs.searchable_pdf).pages) == 300
    assert not list(tmp_path.glob("*.part"))


def test_page_is_retried_once_without_losing_previous_progress(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.pdf"
    _blank_pdf(source, 1)
    attempts = 0

    def fake_render(self, source, page_number, temp_dir, dependencies, controller):
        image = temp_dir / "page.png"
        image.write_bytes(b"png")
        return image

    def flaky_layer(self, image_path, page_number, temp_dir, dependencies, controller):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise ProcessingError("OCR không hoàn tất ở trang 1.", "temporary failure")
        layer = temp_dir / "layer.pdf"
        _blank_pdf(layer, 1)
        return layer

    monkeypatch.setattr(OCRProcessor, "_render_page", fake_render)
    monkeypatch.setattr(OCRProcessor, "_create_text_layer", flaky_layer)
    monkeypatch.setattr(OCRProcessor, "_get_page_count", lambda *args: 1)

    result = _processor(tmp_path).process(source)

    assert attempts == 2
    assert result.outputs.searchable_pdf.is_file()


def test_osd_rotation_is_converted_to_clockwise_page_rotation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image = tmp_path / "page.png"
    image.write_bytes(b"probe")
    tesseract = tmp_path / "tesseract.exe"
    tesseract.write_bytes(b"binary")

    class FakeController:
        def run(self, command, *, timeout):
            return subprocess.CompletedProcess(
                command,
                0,
                stdout=b"Rotate: 90\nOrientation confidence: 8.5\n",
                stderr=b"",
            )

    def fake_probe(source: Path, target: Path) -> Path:
        target.write_bytes(b"probe")
        return target

    monkeypatch.setattr("ocr_app.ocr_service.create_orientation_probe", fake_probe)
    processor = OCRProcessor(tmp_path)

    rotation = processor._detect_rotation(  # noqa: SLF001 - kiểm thử phép đổi hệ góc
        image,
        1,
        tmp_path,
        DependencyPaths(tesseract, None, tmp_path),
        FakeController(),  # type: ignore[arg-type]
    )

    assert rotation == 270
