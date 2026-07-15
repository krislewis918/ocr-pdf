"""Thiết lập nhỏ của app; dữ liệu OCR nặng luôn nằm ở thư mục user chọn."""

from __future__ import annotations

import json
import locale
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

from .errors import ProcessingError


def _remember_data_root_for_uninstall(data_root: str) -> None:
    """Cho uninstaller biết đúng thư mục app quản lý mà không đoán đường dẫn."""
    if os.name != "nt" or not data_root:
        return
    try:
        import winreg

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\OCR PDF") as key:
            winreg.SetValueEx(key, "DataRoot", 0, winreg.REG_SZ, data_root)
    except OSError:
        # Không chặn việc lưu settings nếu registry đang bị policy khóa.
        pass


def settings_path() -> Path:
    """File vài KB dùng để nhớ ngôn ngữ và vị trí Data Folder."""
    root = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "OCRPDFApp"
    return root / "settings.json"


def _default_language() -> str:
    language = (locale.getlocale()[0] or "").lower()
    return "vi" if language.startswith("vi") else "en"


@dataclass
class AppSettings:
    language: str = ""
    data_root: str = ""
    last_output_directory: str = ""
    ocr_language: str = "eng"
    prevent_sleep: bool = True
    show_notifications: bool = True

    @property
    def configured(self) -> bool:
        return bool(self.data_root and Path(self.data_root).is_dir())

    @classmethod
    def load(cls, path: Path | None = None) -> AppSettings:
        target = path or settings_path()
        try:
            payload = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            return cls(language=_default_language())
        settings = cls(
            language=str(payload.get("language") or _default_language()),
            data_root=str(payload.get("data_root") or ""),
            last_output_directory=str(payload.get("last_output_directory") or ""),
            ocr_language=str(payload.get("ocr_language") or "eng"),
            prevent_sleep=bool(payload.get("prevent_sleep", True)),
            show_notifications=bool(payload.get("show_notifications", True)),
        )
        if settings.language not in {"vi", "en"}:
            settings.language = _default_language()
        if settings.ocr_language not in {"eng", "vie", "eng+vie"}:
            settings.ocr_language = "eng"
        return settings

    def save(self, path: Path | None = None) -> Path:
        target = path or settings_path()
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_suffix(".json.tmp")
            temporary.write_text(
                json.dumps(asdict(self), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            os.replace(temporary, target)
            if path is None:
                _remember_data_root_for_uninstall(self.data_root)
        except OSError as exc:
            raise ProcessingError("Không thể lưu cài đặt.", str(exc)) from exc
        return target
