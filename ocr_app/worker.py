"""Chạy một OCR job ở background thread và lưu checkpoint từng trang."""

from __future__ import annotations

import logging
import queue
import threading
from enum import Enum

from .errors import AppError, UserCancelled
from .jobs import JobStatus, JobStore, OCRJob, utc_now
from .models import (
    OCRConfig,
    OCRResult,
    OutputPaths,
    ProgressPhase,
    WorkerMessage,
    WorkerMessageKind,
)
from .ocr_service import OCRProcessor
from .page_ranges import format_page_range
from .paths import build_output_paths
from .pdf_overlay import is_completed_output

LOGGER = logging.getLogger(__name__)


class StopMode(str, Enum):
    PAUSE = "pause"
    CANCEL = "cancel"


class OCRWorker(threading.Thread):
    def __init__(
        self,
        processor: OCRProcessor,
        store: JobStore,
        job: OCRJob,
        message_queue: queue.Queue[WorkerMessage],
    ) -> None:
        super().__init__(name="ocr-worker", daemon=True)
        self.processor = processor
        self.store = store
        self.job = job
        self.message_queue = message_queue
        self.cancel_event = threading.Event()
        self._stop_mode = StopMode.PAUSE
        self._stop_lock = threading.Lock()

    def request_stop(self, mode: StopMode) -> None:
        with self._stop_lock:
            self._stop_mode = mode
        self.cancel_event.set()

    def _current_stop_mode(self) -> StopMode:
        with self._stop_lock:
            return self._stop_mode

    def _on_page_complete(self, page_number: int, duration: float) -> None:
        if page_number not in self.job.completed_pages:
            self.job.completed_pages.append(page_number)
            self.job.completed_pages.sort()
        if duration > 0:
            self.job.page_durations.append(duration)
            self.job.page_durations = self.job.page_durations[-30:]
            self.job.elapsed_seconds += duration
        self.store.save(self.job)

    def _on_progress(self, update) -> None:
        if update.phase is ProgressPhase.MERGING:
            self.job.status = JobStatus.FINALIZING
            self.store.save(self.job)
        self.message_queue.put(WorkerMessage(WorkerMessageKind.PROGRESS, update))

    def run(self) -> None:
        try:
            self.store.verify_source(self.job)
            if is_completed_output(
                self.job.output,
                len(self.job.selected_pages),
                pipeline_version=self.job.pipeline_version,
                language=self.job.ocr_language,
            ):
                # App có thể bị tắt trong khe rất ngắn sau khi publish PDF nhưng
                # trước khi manifest chuyển sang completed. Không tạo file trùng.
                result = OCRResult(
                    source=self.job.source,
                    outputs=OutputPaths(self.job.output),
                    total_pages=self.job.source_total_pages,
                    selected_pages=tuple(self.job.selected_pages),
                    elapsed_seconds=self.job.elapsed_seconds,
                )
            else:
                if self.job.output.exists():
                    self.job.output_path = str(
                        build_output_paths(
                            self.job.source, self.job.output.parent
                        ).searchable_pdf
                    )
                self.job.status = JobStatus.RUNNING
                self.job.error_message = ""
                self.store.save(self.job)
                processor = self.processor
                if isinstance(self.processor, OCRProcessor):
                    processor = OCRProcessor(
                        self.processor.base_dir,
                        OCRConfig(
                            language=self.job.ocr_language,
                            pipeline_version=self.job.pipeline_version,
                            auto_rotate=self.job.auto_rotate,
                            auto_deskew=self.job.auto_deskew,
                            enhance_faint_scan=self.job.enhance_faint_scan,
                            oem=3 if self.job.pipeline_version < 2 else 1,
                        ),
                        self.processor.dependency_resolver,
                    )
                result = processor.process(
                    self.job.source,
                    page_range=format_page_range(
                        self.job.selected_pages, self.job.source_total_pages
                    ),
                    output_directory=self.job.output.parent,
                    work_directory=self.store.work_directory(self.job.id),
                    progress_callback=self._on_progress,
                    cancel_event=self.cancel_event,
                    layer_directory=self.store.layer_directory(self.job.id),
                    output_path=self.job.output,
                    page_complete_callback=self._on_page_complete,
                )
        except UserCancelled:
            mode = self._current_stop_mode()
            if mode is StopMode.CANCEL:
                self.store.delete(self.job.id)
                self.message_queue.put(
                    WorkerMessage(WorkerMessageKind.CANCELLED, self.job.id)
                )
            else:
                self.job.status = JobStatus.PAUSED
                self.store.save(self.job)
                self.message_queue.put(
                    WorkerMessage(WorkerMessageKind.PAUSED, self.job)
                )
        except AppError as exc:
            LOGGER.warning("Tác vụ OCR thất bại: %s", exc.technical_message)
            self.job.status = JobStatus.NEEDS_ATTENTION
            self.job.error_message = exc.user_message
            self.store.save(self.job)
            self.message_queue.put(
                WorkerMessage(WorkerMessageKind.ERROR, (self.job, exc))
            )
        except Exception as exc:
            LOGGER.exception("Lỗi OCR không dự kiến")
            self.job.status = JobStatus.NEEDS_ATTENTION
            self.job.error_message = str(exc)
            self.store.save(self.job)
            self.message_queue.put(
                WorkerMessage(
                    WorkerMessageKind.ERROR,
                    (
                        self.job,
                        AppError("OCR không hoàn tất do lỗi không dự kiến.", str(exc)),
                    ),
                )
            )
        else:
            self.job.status = JobStatus.COMPLETED
            self.job.completed_at = utc_now()
            self.job.error_message = ""
            self.store.save(self.job)
            try:
                self.store.cleanup_artifacts(self.job.id)
            except AppError:
                LOGGER.exception("Không dọn được artifact của job %s", self.job.id)
            self.message_queue.put(WorkerMessage(WorkerMessageKind.SUCCESS, result))
