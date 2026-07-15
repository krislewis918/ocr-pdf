from pathlib import Path

import pytest

from ocr_app.dependencies import find_poppler_bin, find_tesseract
from ocr_app.errors import DependencyError


def test_find_tesseract_from_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    executable = tmp_path / "tesseract.exe"
    executable.write_bytes(b"binary")
    monkeypatch.setenv("TESSERACT_CMD", str(executable))
    monkeypatch.setattr("ocr_app.dependencies.shutil.which", lambda name: None)

    assert find_tesseract(tmp_path) == executable.resolve()


def test_find_poppler_from_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bin_dir = tmp_path / "poppler" / "Library" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "pdfinfo.exe").write_bytes(b"binary")
    (bin_dir / "pdftoppm.exe").write_bytes(b"binary")
    monkeypatch.setenv("POPPLER_PATH", str(tmp_path / "poppler"))
    monkeypatch.setattr("ocr_app.dependencies.shutil.which", lambda name: None)

    assert find_poppler_bin(tmp_path) == bin_dir.resolve()


def test_missing_poppler_has_friendly_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("POPPLER_PATH", raising=False)
    monkeypatch.setattr("ocr_app.dependencies.shutil.which", lambda name: None)

    with pytest.raises(DependencyError, match="Không tìm thấy Poppler"):
        find_poppler_bin(tmp_path)
