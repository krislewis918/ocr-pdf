import queue
import threading
from pathlib import Path

from pypdf import PdfWriter

from ocr_app.jobs import JobStatus, JobStore
from ocr_app.errors import UserCancelled
from ocr_app.models import WorkerMessage, WorkerMessageKind
from ocr_app.worker import OCRWorker, StopMode


class ProcessorMustNotRun:
    def process(self, *args, **kwargs):
        raise AssertionError("pipeline must not rerun a completed published output")


class PausableProcessor:
    def __init__(self) -> None:
        self.page_saved = threading.Event()

    def process(self, *args, **kwargs):
        kwargs["page_complete_callback"](1, 0.5)
        self.page_saved.set()
        kwargs["cancel_event"].wait(timeout=5)
        raise UserCancelled()


def _ocr_output(path: Path) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.add_metadata(
        {
            "/Producer": "OCR PDF",
            "/OCRPDFPipeline": "2",
            "/OCRPDFLanguage": "eng",
        }
    )
    with path.open("wb") as stream:
        writer.write(stream)
    writer.close()


def test_worker_recovers_output_published_before_manifest_update(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source.pdf"
    source.write_bytes(b"source")
    output = tmp_path / "source_searchable.pdf"
    store = JobStore(tmp_path / "data")
    job = store.create(source, 1, [1], output)
    job.status = JobStatus.FINALIZING
    store.save(job)
    _ocr_output(output)
    messages: queue.Queue[WorkerMessage] = queue.Queue()

    worker = OCRWorker(ProcessorMustNotRun(), store, job, messages)  # type: ignore[arg-type]
    worker.run()

    completed = store.load(job.id)
    message = messages.get_nowait()
    assert completed.status is JobStatus.COMPLETED
    assert message.kind is WorkerMessageKind.SUCCESS
    assert output.is_file()
    assert not (store.job_directory(job.id) / "pages").exists()


def test_pause_keeps_manifest_progress_for_resume(tmp_path: Path) -> None:
    source = tmp_path / "source.pdf"
    source.write_bytes(b"source")
    store = JobStore(tmp_path / "data")
    job = store.create(source, 2, [1, 2], tmp_path / "result.pdf")
    messages: queue.Queue[WorkerMessage] = queue.Queue()
    processor = PausableProcessor()
    worker = OCRWorker(processor, store, job, messages)  # type: ignore[arg-type]

    worker.start()
    assert processor.page_saved.wait(timeout=2)
    worker.request_stop(StopMode.PAUSE)
    worker.join(timeout=2)

    paused = store.load(job.id)
    assert paused.status is JobStatus.PAUSED
    assert paused.completed_pages == [1]
    assert messages.get_nowait().kind is WorkerMessageKind.PAUSED


def test_cancel_removes_saved_job_data(tmp_path: Path) -> None:
    source = tmp_path / "source.pdf"
    source.write_bytes(b"source")
    store = JobStore(tmp_path / "data")
    job = store.create(source, 2, [1, 2], tmp_path / "result.pdf")
    messages: queue.Queue[WorkerMessage] = queue.Queue()
    processor = PausableProcessor()
    worker = OCRWorker(processor, store, job, messages)  # type: ignore[arg-type]

    worker.start()
    assert processor.page_saved.wait(timeout=2)
    worker.request_stop(StopMode.CANCEL)
    worker.join(timeout=2)

    assert not store.job_directory(job.id).exists()
    assert messages.get_nowait().kind is WorkerMessageKind.CANCELLED
