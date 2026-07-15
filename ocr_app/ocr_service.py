"""Pipeline PDF → ảnh OCR 300 DPI → text layer → searchable PDF."""

from __future__ import annotations

import logging
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

from pdf2image import pdfinfo_from_path
from pdf2image.exceptions import (
    PDFInfoNotInstalledError,
    PDFPageCountError,
    PDFPopplerTimeoutError,
    PDFSyntaxError,
)

from .dependencies import resolve_and_validate_dependencies
from .errors import DependencyError, ProcessingError, UserCancelled, ValidationError
from .exporters import SearchablePdfExporter, publish_prepared_file
from .image_processing import create_orientation_probe, prepare_ocr_image
from .models import (
    DependencyPaths,
    OCRConfig,
    OCRResult,
    ProgressPhase,
    ProgressUpdate,
    PageAdjustment,
)
from .page_ranges import parse_page_range
from .paths import build_output_paths, create_stage_path
from .process_controller import (
    ExternalProcessFailed,
    ExternalProcessStopped,
    ProcessController,
)
from .subprocess_utils import configure_hidden_external_processes

LOGGER = logging.getLogger(__name__)
ProgressCallback = Callable[[ProgressUpdate], None]
DependencyResolver = Callable[[Path], DependencyPaths]
PageCompleteCallback = Callable[[int, float], None]


def _sidecar_path(layer_path: Path) -> Path:
    return layer_path.with_suffix(".json")


class OCRProcessor:
    """Điều phối OCR tuần tự từng trang và không phụ thuộc Tkinter."""

    def __init__(
        self,
        base_dir: Path,
        config: OCRConfig | None = None,
        dependency_resolver: DependencyResolver = resolve_and_validate_dependencies,
    ) -> None:
        self.base_dir = base_dir
        self.config = config or OCRConfig()
        self.dependency_resolver = dependency_resolver

    @staticmethod
    def validate_request(
        source: Path,
        output_directory: Path | None = None,
        work_directory: Path | None = None,
    ) -> tuple[Path, Path, Path]:
        if not source:
            raise ValidationError("Vui lòng chọn một file PDF.")

        source = source.expanduser().resolve()
        if not source.is_file():
            raise ValidationError(
                "File PDF đã chọn không tồn tại hoặc không thể truy cập."
            )
        if source.suffix.lower() != ".pdf":
            raise ValidationError("File đầu vào phải có định dạng .pdf.")
        if source.stat().st_size == 0:
            raise ValidationError("File PDF đang rỗng.")

        output_root = (output_directory or source.parent).expanduser().resolve()
        work_root = (work_directory or output_root).expanduser().resolve()
        for directory, label in (
            (output_root, "thư mục kết quả"),
            (work_root, "thư mục dữ liệu OCR"),
        ):
            try:
                directory.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(
                    dir=directory, prefix=".ocr-write-test-", delete=True
                ):
                    pass
            except OSError as exc:
                raise ValidationError(
                    f"Không thể ghi dữ liệu vào {label}.", str(exc)
                ) from exc
        return source, output_root, work_root

    @staticmethod
    def _check_cancelled(cancel_event: threading.Event) -> None:
        if cancel_event.is_set():
            raise UserCancelled()

    @staticmethod
    def _emit(
        callback: ProgressCallback,
        phase: ProgressPhase,
        current_page: int,
        total_pages: int,
        completed_pages: int,
        message: str,
    ) -> None:
        callback(
            ProgressUpdate(
                phase=phase,
                current_page=current_page,
                total_pages=total_pages,
                completed_pages=completed_pages,
                message=message,
            )
        )

    def _get_page_count(self, source: Path, dependencies: DependencyPaths) -> int:
        try:
            info = pdfinfo_from_path(
                str(source),
                poppler_path=str(dependencies.poppler_bin)
                if dependencies.poppler_bin
                else None,
                timeout=self.config.poppler_timeout_seconds,
            )
            pages = int(info.get("Pages", 0))
        except PDFInfoNotInstalledError as exc:
            raise DependencyError(
                "Không thể khởi động thành phần xử lý PDF.", str(exc)
            ) from exc
        except PDFPopplerTimeoutError as exc:
            raise ProcessingError(
                "Không thể đọc thông tin file PDF trong thời gian cho phép.", str(exc)
            ) from exc
        except (PDFPageCountError, PDFSyntaxError, ValueError, OSError) as exc:
            detail = str(exc)
            if "password" in detail.lower() or "encrypted" in detail.lower():
                message = "File PDF được bảo vệ bằng mật khẩu và không thể xử lý."
            else:
                message = "Không thể đọc file PDF. File có thể bị hỏng hoặc không đúng định dạng."
            raise ProcessingError(message, detail) from exc
        if pages <= 0:
            raise ProcessingError("File PDF không có trang nào để xử lý.")
        return pages

    def inspect(self, source: Path) -> tuple[Path, int]:
        """Kiểm tra dependency và trả về số trang trước khi tạo job."""
        configure_hidden_external_processes()
        source, _, _ = self.validate_request(source)
        dependencies = self.dependency_resolver(self.base_dir)
        return source, self._get_page_count(source, dependencies)

    @staticmethod
    def _validate_free_space(
        source: Path,
        output_root: Path,
        work_root: Path,
        selected_count: int,
        source_total_pages: int,
    ) -> None:
        """Chặn sớm khi ổ đĩa chắc chắn không đủ cho output và checkpoint."""
        selected_ratio = selected_count / max(source_total_pages, 1)
        output_required = (
            int(source.stat().st_size * selected_ratio * 1.25) + 64 * 1024**2
        )
        work_required = 128 * 1024**2 + selected_count * 100 * 1024
        try:
            output_free = shutil.disk_usage(output_root).free
            work_free = shutil.disk_usage(work_root).free
        except OSError:
            return

        same_volume = output_root.anchor.lower() == work_root.anchor.lower()
        insufficient = (
            output_free < output_required + work_required
            if same_volume
            else output_free < output_required or work_free < work_required
        )
        if insufficient:
            raise ValidationError("Không đủ dung lượng trống để hoàn tất OCR.")

    @staticmethod
    def _poppler_command(dependencies: DependencyPaths, executable_name: str) -> Path:
        filename = f"{executable_name}.exe"
        if dependencies.poppler_bin:
            return dependencies.poppler_bin / filename
        resolved = shutil.which(executable_name) or shutil.which(filename)
        if not resolved:
            raise DependencyError("Không thể khởi động thành phần xử lý PDF.")
        return Path(resolved)

    def _render_page(
        self,
        source: Path,
        page_number: int,
        temp_dir: Path,
        dependencies: DependencyPaths,
        controller: ProcessController,
    ) -> Path:
        output_prefix = temp_dir / f"source-page-{page_number:06d}"
        image_path = output_prefix.with_suffix(".png")
        image_path.unlink(missing_ok=True)
        command = [
            self._poppler_command(dependencies, "pdftoppm"),
            "-f",
            str(page_number),
            "-l",
            str(page_number),
            "-r",
            str(self.config.dpi),
            "-gray",
            "-png",
            "-singlefile",
            source,
            output_prefix,
        ]
        try:
            controller.run(command, timeout=self.config.poppler_timeout_seconds)
        except ExternalProcessStopped:
            raise
        except subprocess.TimeoutExpired as exc:
            raise ProcessingError(
                f"Trang {page_number} mất quá nhiều thời gian để xử lý.", str(exc)
            ) from exc
        except (ExternalProcessFailed, OSError) as exc:
            raise ProcessingError(
                f"Không thể xử lý trang {page_number} của file PDF.", str(exc)
            ) from exc
        if not image_path.is_file() or image_path.stat().st_size == 0:
            raise ProcessingError(f"Không thể tạo dữ liệu OCR cho trang {page_number}.")
        return image_path

    def _create_text_layer(
        self,
        image_path: Path,
        page_number: int,
        temp_dir: Path,
        dependencies: DependencyPaths,
        controller: ProcessController,
    ) -> Path:
        output_base = temp_dir / f"ocr-layer-{page_number:06d}"
        layer_path = output_base.with_suffix(".pdf")
        layer_path.unlink(missing_ok=True)
        command: list[str | Path] = [
            dependencies.tesseract_cmd,
            image_path,
            output_base,
        ]
        if dependencies.tessdata_dir is not None:
            command.extend(["--tessdata-dir", dependencies.tessdata_dir])
        command.extend([
            "-l",
            self.config.language,
            "--oem",
            str(self.config.oem),
            "--psm",
            str(self.config.psm),
            "--dpi",
            str(self.config.dpi),
            "-c",
            "textonly_pdf=1",
            "pdf",
        ])
        try:
            controller.run(command, timeout=self.config.tesseract_timeout_seconds)
        except ExternalProcessStopped:
            raise
        except subprocess.TimeoutExpired as exc:
            raise ProcessingError(
                f"OCR trang {page_number} vượt quá thời gian cho phép.", str(exc)
            ) from exc
        except (ExternalProcessFailed, OSError) as exc:
            raise ProcessingError(
                f"OCR không hoàn tất ở trang {page_number}.", str(exc)
            ) from exc
        if not layer_path.is_file() or layer_path.stat().st_size == 0:
            raise ProcessingError(
                f"OCR không tạo được dữ liệu cho trang {page_number}."
            )
        return layer_path

    def _detect_rotation(
        self,
        image_path: Path,
        page_number: int,
        temp_dir: Path,
        dependencies: DependencyPaths,
        controller: ProcessController,
    ) -> int:
        """Dùng OSD để tìm góc xoay; trang ít chữ được giữ nguyên thay vì báo lỗi."""
        probe_path = temp_dir / f"osd-probe-{page_number:06d}.png"
        create_orientation_probe(image_path, probe_path)
        command: list[str | Path] = [
            dependencies.tesseract_cmd,
            probe_path,
            "stdout",
        ]
        if dependencies.tessdata_dir is not None:
            command.extend(["--tessdata-dir", dependencies.tessdata_dir])
        command.extend(["-l", "osd", "--psm", "0"])
        try:
            completed = controller.run(
                command,
                timeout=min(self.config.tesseract_timeout_seconds, 90),
            )
        except ExternalProcessStopped:
            raise
        except (ExternalProcessFailed, subprocess.TimeoutExpired, OSError) as exc:
            LOGGER.info("Không xác định được chiều trang %s: %s", page_number, exc)
            return 0
        finally:
            probe_path.unlink(missing_ok=True)
        output = (completed.stdout + b"\n" + completed.stderr).decode(
            "utf-8", errors="replace"
        )
        rotate_match = re.search(r"Rotate:\s*(0|90|180|270)", output)
        confidence_match = re.search(
            r"Orientation confidence:\s*([0-9]+(?:\.[0-9]+)?)", output
        )
        if not rotate_match:
            return 0
        confidence = float(confidence_match.group(1)) if confidence_match else 0.0
        # OSD thường cho confidence khá thấp ở trang sách lặp nhiều dòng dù góc
        # 90/270 vẫn đúng. Dưới 1,5 thì ưu tiên giữ nguyên để tránh xoay nhầm.
        if confidence < 1.5:
            LOGGER.info(
                "Bỏ qua góc xoay trang %s vì confidence thấp: %.2f",
                page_number,
                confidence,
            )
            return 0
        # Tesseract báo góc hiệu chỉnh theo chiều dương của hệ tọa độ ảnh
        # (ngược chiều kim đồng hồ); PageAdjustment lưu chiều kim đồng hồ để
        # dùng thống nhất với pypdf.
        return (360 - int(rotate_match.group(1))) % 360

    def _prepare_page_image(
        self,
        image_path: Path,
        page_number: int,
        temp_dir: Path,
        dependencies: DependencyPaths,
        controller: ProcessController,
    ) -> tuple[Path, PageAdjustment]:
        try:
            if self.config.pipeline_version < 2:
                return image_path, PageAdjustment()
            rotation = (
                self._detect_rotation(
                    image_path, page_number, temp_dir, dependencies, controller
                )
                if self.config.auto_rotate
                else 0
            )
            prepared_path = temp_dir / f"prepared-page-{page_number:06d}.png"
            adjustment = prepare_ocr_image(
                image_path,
                prepared_path,
                rotation_clockwise=rotation,
                auto_deskew=self.config.auto_deskew,
                enhance_faint_scan=self.config.enhance_faint_scan,
            )
            return prepared_path, adjustment
        except ExternalProcessStopped:
            raise
        except (OSError, ValueError) as exc:
            raise ProcessingError(
                f"Không thể chuẩn bị trang {page_number} để OCR.", str(exc)
            ) from exc

    def _read_saved_adjustment(self, layer_path: Path) -> PageAdjustment | None:
        if self.config.pipeline_version < 2:
            return PageAdjustment()
        try:
            payload = json.loads(_sidecar_path(layer_path).read_text(encoding="utf-8"))
            if int(payload.get("pipeline_version", 0)) != self.config.pipeline_version:
                return None
            if str(payload.get("language", "")) != self.config.language:
                return None
            return PageAdjustment.from_dict(payload)
        except (OSError, ValueError, TypeError):
            return None

    def _save_adjustment(self, layer_path: Path, adjustment: PageAdjustment) -> None:
        if self.config.pipeline_version < 2:
            return
        target = _sidecar_path(layer_path)
        temporary = target.with_suffix(".json.tmp")
        payload = adjustment.to_dict()
        payload.update(
            {
                "pipeline_version": self.config.pipeline_version,
                "language": self.config.language,
            }
        )
        try:
            temporary.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            os.replace(temporary, target)
        except OSError as exc:
            raise ProcessingError("Không thể lưu tiến độ OCR.", str(exc)) from exc

    def process(
        self,
        source: Path,
        page_range: str | None = None,
        output_directory: Path | None = None,
        work_directory: Path | None = None,
        progress_callback: ProgressCallback | None = None,
        cancel_event: threading.Event | None = None,
        layer_directory: Path | None = None,
        output_path: Path | None = None,
        page_complete_callback: PageCompleteCallback | None = None,
    ) -> OCRResult:
        callback = progress_callback or (lambda update: None)
        cancel = cancel_event or threading.Event()
        controller = ProcessController(cancel)
        started = time.monotonic()
        configure_hidden_external_processes()
        source, output_root, work_root = self.validate_request(
            source, output_directory, work_directory
        )

        self._emit(
            callback,
            ProgressPhase.VALIDATING,
            0,
            0,
            0,
            "Đang chuẩn bị file PDF...",
        )
        dependencies = self.dependency_resolver(self.base_dir)
        self._check_cancelled(cancel)
        source_total_pages = self._get_page_count(source, dependencies)
        selected_pages = parse_page_range(page_range, source_total_pages)
        self._validate_free_space(
            source,
            output_root,
            work_root,
            len(selected_pages),
            source_total_pages,
        )
        output_paths = build_output_paths(source, output_root)
        if output_path is not None:
            output_paths = type(output_paths)(searchable_pdf=output_path.resolve())
        LOGGER.info(
            "Bắt đầu OCR %s (%s/%s trang)",
            source,
            len(selected_pages),
            source_total_pages,
        )

        stage_path: Path | None = None
        try:
            with tempfile.TemporaryDirectory(
                prefix=".ocr-pdf-", dir=work_root
            ) as temp_name:
                temp_dir = Path(temp_name)
                persistent_layers = (
                    layer_directory.expanduser().resolve()
                    if layer_directory is not None
                    else None
                )
                if persistent_layers is not None:
                    persistent_layers.mkdir(parents=True, exist_ok=True)
                exporter = SearchablePdfExporter(
                    source,
                    temp_dir,
                    selected_pages,
                    pipeline_version=self.config.pipeline_version,
                    language=self.config.language,
                )
                total_selected = len(selected_pages)

                for index, page_number in enumerate(selected_pages, start=1):
                    self._check_cancelled(cancel)
                    saved_layer = (
                        persistent_layers / f"page-{page_number:06d}.pdf"
                        if persistent_layers is not None
                        else None
                    )
                    if saved_layer is not None and saved_layer.is_file():
                        saved_adjustment = self._read_saved_adjustment(saved_layer)
                        try:
                            if saved_adjustment is None:
                                raise ProcessingError(
                                    f"Checkpoint trang {page_number} không khớp cấu hình."
                                )
                            exporter.register_layer(
                                page_number, saved_layer, saved_adjustment
                            )
                        except ProcessingError:
                            saved_layer.unlink(missing_ok=True)
                            _sidecar_path(saved_layer).unlink(missing_ok=True)
                        else:
                            if page_complete_callback is not None:
                                # Khôi phục khe crash sau khi layer đã được ghi nhưng
                                # manifest chưa kịp đánh dấu trang hoàn tất.
                                page_complete_callback(page_number, 0.0)
                            self._emit(
                                callback,
                                ProgressPhase.PAGE_COMPLETE,
                                page_number,
                                total_selected,
                                index,
                                f"Đang xử lý · {index}/{total_selected} trang",
                            )
                            continue

                    page_started = time.monotonic()
                    self._emit(
                        callback,
                        ProgressPhase.CONVERTING,
                        page_number,
                        total_selected,
                        index - 1,
                        f"Đang xử lý · {index}/{total_selected} trang",
                    )
                    last_error: ProcessingError | None = None
                    for attempt in range(self.config.page_retry_count + 1):
                        image_path: Path | None = None
                        prepared_path: Path | None = None
                        try:
                            image_path = self._render_page(
                                source,
                                page_number,
                                temp_dir,
                                dependencies,
                                controller,
                            )
                            self._check_cancelled(cancel)
                            prepared_path, adjustment = self._prepare_page_image(
                                image_path,
                                page_number,
                                temp_dir,
                                dependencies,
                                controller,
                            )
                            self._emit(
                                callback,
                                ProgressPhase.OCR,
                                page_number,
                                total_selected,
                                index - 1,
                                f"Đang xử lý · {index}/{total_selected} trang",
                            )
                            layer_path = self._create_text_layer(
                                prepared_path,
                                page_number,
                                temp_dir,
                                dependencies,
                                controller,
                            )
                            if saved_layer is not None:
                                os.replace(layer_path, saved_layer)
                                layer_path = saved_layer
                            self._save_adjustment(layer_path, adjustment)
                            exporter.register_layer(
                                page_number, layer_path, adjustment
                            )
                            last_error = None
                            break
                        except ProcessingError as exc:
                            last_error = exc
                            if attempt >= self.config.page_retry_count:
                                raise
                            LOGGER.warning(
                                "Thử lại trang %s sau lỗi (%s/%s): %s",
                                page_number,
                                attempt + 1,
                                self.config.page_retry_count + 1,
                                exc.technical_message,
                            )
                        finally:
                            if prepared_path is not None and prepared_path != image_path:
                                prepared_path.unlink(missing_ok=True)
                            if image_path is not None:
                                image_path.unlink(missing_ok=True)
                    if last_error is not None:
                        raise last_error

                    if page_complete_callback is not None:
                        page_complete_callback(
                            page_number, time.monotonic() - page_started
                        )
                    self._emit(
                        callback,
                        ProgressPhase.PAGE_COMPLETE,
                        page_number,
                        total_selected,
                        index,
                        f"Đang xử lý · {index}/{total_selected} trang",
                    )

                self._check_cancelled(cancel)
                self._emit(
                    callback,
                    ProgressPhase.MERGING,
                    selected_pages[-1],
                    total_selected,
                    total_selected,
                    "Đang hoàn tất file PDF...",
                )
                stage_path = create_stage_path(output_paths.searchable_pdf)
                exporter.merge(stage_path)
                self._check_cancelled(cancel)
                publish_prepared_file(stage_path, output_paths.searchable_pdf)

        except ExternalProcessStopped as exc:
            raise UserCancelled() from exc
        except UserCancelled:
            raise
        except (ValidationError, DependencyError, ProcessingError):
            raise
        except OSError as exc:
            if (
                getattr(exc, "winerror", None) == 112
                or getattr(exc, "errno", None) == 28
            ):
                message = "Không đủ dung lượng trống để hoàn tất OCR."
            elif getattr(exc, "winerror", None) == 5:
                message = "Windows từ chối quyền ghi file kết quả."
            else:
                message = "OCR không hoàn tất do lỗi hệ thống."
            raise ProcessingError(message, str(exc)) from exc
        finally:
            if stage_path is not None:
                stage_path.unlink(missing_ok=True)

        elapsed = time.monotonic() - started
        output_size = output_paths.searchable_pdf.stat().st_size
        if len(selected_pages) == source_total_pages:
            ratio = output_size / max(source.stat().st_size, 1)
            LOGGER.info("Tỷ lệ dung lượng kết quả/nguồn: %.3f", ratio)
            if ratio > 2:
                LOGGER.warning(
                    "Dung lượng searchable PDF tăng bất thường: %.3fx", ratio
                )
        LOGGER.info(
            "OCR hoàn tất sau %.1f giây: %s", elapsed, output_paths.searchable_pdf
        )
        return OCRResult(
            source=source,
            outputs=output_paths,
            total_pages=source_total_pages,
            selected_pages=tuple(selected_pages),
            elapsed_seconds=elapsed,
        )
