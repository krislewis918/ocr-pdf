from pathlib import Path

import pytest

from ocr_app.errors import ValidationError
from ocr_app.jobs import JobStatus, JobStore, OCRJob


def _source(path: Path, content: bytes = b"pdf") -> Path:
    path.write_bytes(content)
    return path


def test_job_store_persists_progress_and_recovers_interrupted_job(
    tmp_path: Path,
) -> None:
    source = _source(tmp_path / "source.pdf")
    store = JobStore(tmp_path / "data")
    job = store.create(source, 5, [1, 3, 5], tmp_path / "result.pdf")
    job.status = JobStatus.RUNNING
    job.completed_pages = [1, 3]
    job.page_durations = [1.5, 2.5]
    store.save(job)

    loaded = store.load_all()

    assert len(loaded) == 1
    assert loaded[0].status is JobStatus.INTERRUPTED
    assert loaded[0].progress_count == 2
    assert loaded[0].estimated_remaining_seconds == 2.0


def test_job_store_detects_changed_source(tmp_path: Path) -> None:
    source = _source(tmp_path / "source.pdf", b"original")
    store = JobStore(tmp_path / "data")
    job = store.create(source, 1, [1], tmp_path / "result.pdf")
    source.write_bytes(b"changed-size-and-content")

    with pytest.raises(ValidationError, match="đã thay đổi"):
        store.verify_source(job)


def test_cleanup_keeps_history_but_removes_heavy_artifacts(tmp_path: Path) -> None:
    source = _source(tmp_path / "source.pdf")
    store = JobStore(tmp_path / "data")
    job = store.create(source, 1, [1], tmp_path / "result.pdf")
    (store.layer_directory(job.id) / "page.pdf").write_bytes(b"layer")
    (store.work_directory(job.id) / "temp.png").write_bytes(b"image")

    store.cleanup_artifacts(job.id)

    assert store.manifest_path(job.id).is_file()
    assert not (store.job_directory(job.id) / "pages").exists()
    assert not (store.job_directory(job.id) / "temp").exists()


def test_v1_manifest_migrates_to_legacy_english_pipeline() -> None:
    payload = {
        "id": "legacy",
        "source_path": "source.pdf",
        "source_size": 1,
        "source_mtime_ns": 1,
        "source_sha256": "abc",
        "source_total_pages": 2,
        "selected_pages": [1, 2],
        "output_path": "result.pdf",
        "data_root": "data",
        "schema_version": 1,
    }

    job = OCRJob.from_dict(payload)

    assert job.ocr_language == "eng"
    assert job.pipeline_version == 1
    assert not job.auto_rotate
    assert not job.auto_deskew
    assert not job.enhance_faint_scan


def test_clean_reclaimable_keeps_paused_page_checkpoints(tmp_path: Path) -> None:
    source = _source(tmp_path / "source.pdf")
    store = JobStore(tmp_path / "data")
    paused = store.create(source, 2, [1, 2], tmp_path / "result.pdf")
    paused.status = JobStatus.PAUSED
    store.save(paused)
    checkpoint = store.layer_directory(paused.id) / "page-000001.pdf"
    checkpoint.write_bytes(b"checkpoint")
    temporary = store.work_directory(paused.id) / "render.png"
    temporary.write_bytes(b"temporary")

    freed = store.cleanup_reclaimable()

    assert freed >= len(b"temporary")
    assert checkpoint.is_file()
    assert not temporary.exists()
