"""Lưu và phục hồi nhiều tác vụ OCR trên ổ đĩa do user chỉ định."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path

from .errors import ProcessingError, ValidationError


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    INTERRUPTED = "interrupted"
    FINALIZING = "finalizing"
    COMPLETED = "completed"
    NEEDS_ATTENTION = "needs_attention"


CURRENT_JOB_SCHEMA_VERSION = 2
CURRENT_PIPELINE_VERSION = 2
SUPPORTED_OCR_LANGUAGES = {"eng", "vie", "eng+vie"}
DATA_MARKER_NAME = ".ocr-pdf-data"


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def source_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass
class OCRJob:
    id: str
    source_path: str
    source_size: int
    source_mtime_ns: int
    source_sha256: str
    source_total_pages: int
    selected_pages: list[int]
    output_path: str
    data_root: str
    status: JobStatus = JobStatus.QUEUED
    completed_pages: list[int] = field(default_factory=list)
    page_durations: list[float] = field(default_factory=list)
    elapsed_seconds: float = 0.0
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    completed_at: str = ""
    error_message: str = ""
    ocr_language: str = "eng"
    pipeline_version: int = CURRENT_PIPELINE_VERSION
    auto_rotate: bool = True
    auto_deskew: bool = True
    enhance_faint_scan: bool = True
    schema_version: int = CURRENT_JOB_SCHEMA_VERSION

    @property
    def source(self) -> Path:
        return Path(self.source_path)

    @property
    def output(self) -> Path:
        return Path(self.output_path)

    @property
    def progress_count(self) -> int:
        selected = set(self.selected_pages)
        return sum(1 for page in self.completed_pages if page in selected)

    @property
    def progress_fraction(self) -> float:
        if not self.selected_pages:
            return 0.0
        return self.progress_count / len(self.selected_pages)

    @property
    def estimated_remaining_seconds(self) -> float | None:
        if not self.page_durations:
            return None
        recent = self.page_durations[-10:]
        remaining = len(self.selected_pages) - self.progress_count
        return (sum(recent) / len(recent)) * remaining

    def to_dict(self) -> dict[str, object]:
        payload = asdict(self)
        payload["status"] = self.status.value
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> OCRJob:
        schema_version = int(payload.get("schema_version", 1))
        # Job v1.1.x không có cấu hình pipeline. Giữ nguyên thuật toán cũ để
        # các text layer đã checkpoint không bị trộn với tọa độ của pipeline mới.
        legacy_job = schema_version < CURRENT_JOB_SCHEMA_VERSION
        ocr_language = str(payload.get("ocr_language", "eng"))
        if ocr_language not in SUPPORTED_OCR_LANGUAGES:
            ocr_language = "eng"
        return cls(
            id=str(payload["id"]),
            source_path=str(payload["source_path"]),
            source_size=int(payload["source_size"]),
            source_mtime_ns=int(payload["source_mtime_ns"]),
            source_sha256=str(payload["source_sha256"]),
            source_total_pages=int(payload["source_total_pages"]),
            selected_pages=[int(value) for value in payload["selected_pages"]],  # type: ignore[arg-type]
            output_path=str(payload["output_path"]),
            data_root=str(payload["data_root"]),
            status=JobStatus(str(payload.get("status", JobStatus.QUEUED.value))),
            completed_pages=[
                int(value)
                for value in payload.get("completed_pages", [])  # type: ignore[arg-type]
            ],
            page_durations=[
                float(value)
                for value in payload.get("page_durations", [])  # type: ignore[arg-type]
            ],
            elapsed_seconds=float(payload.get("elapsed_seconds", 0.0)),
            created_at=str(payload.get("created_at", utc_now())),
            updated_at=str(payload.get("updated_at", utc_now())),
            completed_at=str(payload.get("completed_at", "")),
            error_message=str(payload.get("error_message", "")),
            ocr_language=ocr_language,
            pipeline_version=int(payload.get("pipeline_version", 1 if legacy_job else 2)),
            auto_rotate=bool(payload.get("auto_rotate", False if legacy_job else True)),
            auto_deskew=bool(payload.get("auto_deskew", False if legacy_job else True)),
            enhance_faint_scan=bool(
                payload.get("enhance_faint_scan", False if legacy_job else True)
            ),
            schema_version=schema_version,
        )


class JobStore:
    def __init__(self, data_root: Path) -> None:
        self.data_root = data_root.expanduser().resolve()
        self.jobs_root = self.data_root / "jobs"
        try:
            self.jobs_root.mkdir(parents=True, exist_ok=True)
            marker = self.data_root / DATA_MARKER_NAME
            if not marker.exists():
                marker.write_text("OCR PDF application data\n", encoding="utf-8")
        except OSError as exc:
            raise ValidationError(
                "Không thể truy cập thư mục dữ liệu OCR.", str(exc)
            ) from exc

    def job_directory(self, job_id: str) -> Path:
        return self.jobs_root / job_id

    def manifest_path(self, job_id: str) -> Path:
        return self.job_directory(job_id) / "job.json"

    def layer_directory(self, job_id: str) -> Path:
        path = self.job_directory(job_id) / "pages"
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ProcessingError("Không thể lưu tiến độ OCR.", str(exc)) from exc
        return path

    def work_directory(self, job_id: str) -> Path:
        path = self.job_directory(job_id) / "temp"
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ProcessingError("Không thể lưu tiến độ OCR.", str(exc)) from exc
        return path

    def create(
        self,
        source: Path,
        source_total_pages: int,
        selected_pages: list[int],
        output_path: Path,
        ocr_language: str = "eng",
    ) -> OCRJob:
        if ocr_language not in SUPPORTED_OCR_LANGUAGES:
            raise ValidationError("Ngôn ngữ OCR không hợp lệ.")
        source = source.expanduser().resolve()
        try:
            stat = source.stat()
            fingerprint = source_sha256(source)
        except OSError as exc:
            raise ValidationError(
                "File PDF đã chọn không tồn tại hoặc không thể truy cập.", str(exc)
            ) from exc
        job = OCRJob(
            id=uuid.uuid4().hex,
            source_path=str(source),
            source_size=stat.st_size,
            source_mtime_ns=stat.st_mtime_ns,
            source_sha256=fingerprint,
            source_total_pages=source_total_pages,
            selected_pages=selected_pages,
            output_path=str(output_path.expanduser().resolve()),
            data_root=str(self.data_root),
            ocr_language=ocr_language,
        )
        self.save(job)
        self.layer_directory(job.id)
        self.work_directory(job.id)
        return job

    def save(self, job: OCRJob) -> None:
        directory = self.job_directory(job.id)
        directory.mkdir(parents=True, exist_ok=True)
        job.updated_at = utc_now()
        target = self.manifest_path(job.id)
        temporary = target.with_suffix(".json.tmp")
        try:
            temporary.write_text(
                json.dumps(job.to_dict(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            os.replace(temporary, target)
        except OSError as exc:
            raise ProcessingError("Không thể lưu tiến độ OCR.", str(exc)) from exc

    def load(self, job_id: str) -> OCRJob:
        try:
            payload = json.loads(self.manifest_path(job_id).read_text(encoding="utf-8"))
            return OCRJob.from_dict(payload)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise ProcessingError(
                "Không thể đọc dữ liệu của tác vụ OCR.", str(exc)
            ) from exc

    def load_all(self, recover_interrupted: bool = True) -> list[OCRJob]:
        jobs: list[OCRJob] = []
        for manifest in self.jobs_root.glob("*/job.json"):
            try:
                payload = json.loads(manifest.read_text(encoding="utf-8"))
                job = OCRJob.from_dict(payload)
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if recover_interrupted and job.status in {
                JobStatus.RUNNING,
                JobStatus.FINALIZING,
            }:
                job.status = JobStatus.INTERRUPTED
                self.save(job)
            jobs.append(job)
        return sorted(jobs, key=lambda item: item.updated_at, reverse=True)

    def verify_source(self, job: OCRJob) -> None:
        source = job.source
        if not source.is_file():
            raise ValidationError(f'Không tìm thấy file PDF nguồn "{source.name}".')
        stat = source.stat()
        if (
            stat.st_size != job.source_size or stat.st_mtime_ns != job.source_mtime_ns
        ) and source_sha256(source) != job.source_sha256:
            raise ValidationError(
                "File PDF nguồn đã thay đổi. Hãy tạo một tác vụ OCR mới."
            )

    def delete(self, job_id: str) -> None:
        directory = self.job_directory(job_id)
        try:
            if directory.is_dir():
                shutil.rmtree(directory)
        except OSError as exc:
            raise ProcessingError(
                "Không thể xóa dữ liệu của tác vụ OCR.", str(exc)
            ) from exc

    def cleanup_artifacts(self, job_id: str) -> None:
        """Xóa pages/temp sau khi hoàn tất nhưng giữ manifest cho lịch sử."""
        for name in ("pages", "temp"):
            path = self.job_directory(job_id) / name
            try:
                if path.is_dir():
                    shutil.rmtree(path)
            except OSError as exc:
                raise ProcessingError(
                    "Không thể dọn dữ liệu OCR tạm.", str(exc)
                ) from exc

    def data_size(self, job_id: str | None = None) -> int:
        root = self.job_directory(job_id) if job_id else self.jobs_root
        total = 0
        try:
            for path in root.rglob("*"):
                if path.is_file():
                    total += path.stat().st_size
        except OSError:
            pass
        return total

    def reclaimable_size(self) -> int:
        """Dung lượng có thể dọn mà không làm mất checkpoint đang tạm dừng."""
        total = 0
        for job in self.load_all(recover_interrupted=False):
            names = ("pages", "temp") if job.status is JobStatus.COMPLETED else ("temp",)
            for name in names:
                path = self.job_directory(job.id) / name
                try:
                    for item in path.rglob("*"):
                        if item.is_file():
                            total += item.stat().st_size
                except OSError:
                    continue
        return total

    def cleanup_reclaimable(self) -> int:
        """Dọn file tạm an toàn và trả về số byte thực tế đã giải phóng."""
        before = self.data_size()
        for job in self.load_all(recover_interrupted=False):
            names = ("pages", "temp") if job.status is JobStatus.COMPLETED else ("temp",)
            for name in names:
                path = self.job_directory(job.id) / name
                try:
                    if path.is_dir():
                        shutil.rmtree(path)
                except OSError as exc:
                    raise ProcessingError("Không thể dọn dữ liệu OCR tạm.", str(exc)) from exc
        return max(0, before - self.data_size())
