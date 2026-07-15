"""Ghép text layer với PDF nguồn và công bố file kết quả an toàn."""

from __future__ import annotations

import os
from pathlib import Path

from .errors import ProcessingError
from .models import PageAdjustment
from .pdf_overlay import merge_text_layers, validate_text_layer


class SearchablePdfExporter:
    """Quản lý text layer từng trang trước khi ghép với PDF nguồn."""

    def __init__(
        self,
        source: Path,
        temp_dir: Path,
        selected_pages: list[int],
        *,
        pipeline_version: int = 1,
        language: str = "eng",
    ) -> None:
        self.source = source
        self.temp_dir = temp_dir
        self.selected_pages = selected_pages
        self.layer_paths: dict[int, Path] = {}
        self.adjustments: dict[int, PageAdjustment] = {}
        self.pipeline_version = pipeline_version
        self.language = language

    def register_layer(
        self,
        page_number: int,
        layer_path: Path,
        adjustment: PageAdjustment | None = None,
    ) -> None:
        validate_text_layer(layer_path, page_number)
        self.layer_paths[page_number] = layer_path
        self.adjustments[page_number] = adjustment or PageAdjustment()

    def merge(self, path: Path) -> None:
        merge_text_layers(
            self.source,
            self.selected_pages,
            self.layer_paths,
            path,
            adjustments=self.adjustments,
            pipeline_version=self.pipeline_version,
            language=self.language,
        )


def publish_prepared_file(stage_path: Path, final_path: Path) -> None:
    """Chỉ công bố file cuối sau khi searchable PDF đã tạo thành công."""
    try:
        if final_path.exists():
            raise FileExistsError(f"File đích đã tồn tại: {final_path}")
        os.replace(stage_path, final_path)
    except OSError as exc:
        raise ProcessingError(
            "Không thể lưu file kết quả vào thư mục đã chọn.", str(exc)
        ) from exc
