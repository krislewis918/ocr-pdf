"""Các kiểu dữ liệu dùng chung giữa GUI và pipeline OCR."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path


@dataclass(frozen=True)
class OCRConfig:
    """Cấu hình OCR của một tác vụ; được lưu cố định để resume an toàn."""

    language: str = "eng"
    dpi: int = 300
    oem: int = 1
    psm: int = 3
    pipeline_version: int = 2
    auto_rotate: bool = True
    auto_deskew: bool = True
    enhance_faint_scan: bool = True
    page_retry_count: int = 1
    tesseract_timeout_seconds: int = 300
    poppler_timeout_seconds: int = 180

    @property
    def tesseract_config(self) -> str:
        return f"--oem {self.oem} --psm {self.psm} --dpi {self.dpi}"


@dataclass(frozen=True)
class DependencyPaths:
    """Vị trí hai engine ngoài pip mà pipeline cần dùng."""

    tesseract_cmd: Path
    # None nghĩa là Poppler đã có trong Windows PATH.
    poppler_bin: Path | None
    # None nghĩa là Tesseract tự tìm tessdata theo cài đặt của engine.
    tessdata_dir: Path | None = None


@dataclass(frozen=True)
class PageAdjustment:
    """Biến đổi đã áp dụng cho ảnh OCR của một trang pipeline v2."""

    rotation_clockwise: int = 0
    deskew_degrees: float = 0.0
    enhanced: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "rotation_clockwise": self.rotation_clockwise,
            "deskew_degrees": round(self.deskew_degrees, 3),
            "enhanced": self.enhanced,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> PageAdjustment:
        rotation = int(payload.get("rotation_clockwise", 0)) % 360
        if rotation not in {0, 90, 180, 270}:
            rotation = 0
        return cls(
            rotation_clockwise=rotation,
            deskew_degrees=float(payload.get("deskew_degrees", 0.0)),
            enhanced=bool(payload.get("enhanced", False)),
        )


@dataclass(frozen=True)
class OutputPaths:
    searchable_pdf: Path

    def existing_values(self) -> list[Path]:
        return [self.searchable_pdf]


@dataclass(frozen=True)
class OCRResult:
    source: Path
    outputs: OutputPaths
    total_pages: int
    selected_pages: tuple[int, ...]
    elapsed_seconds: float


class ProgressPhase(str, Enum):
    VALIDATING = "validating"
    CONVERTING = "converting"
    OCR = "ocr"
    PAGE_COMPLETE = "page_complete"
    MERGING = "merging"
    SAVING = "saving"


@dataclass(frozen=True)
class ProgressUpdate:
    phase: ProgressPhase
    current_page: int
    total_pages: int
    completed_pages: int
    message: str


class WorkerMessageKind(str, Enum):
    PROGRESS = "progress"
    SUCCESS = "success"
    ERROR = "error"
    PAUSED = "paused"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class WorkerMessage:
    kind: WorkerMessageKind
    payload: object
