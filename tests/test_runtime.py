from pathlib import Path

from ocr_app.runtime import application_directory


def test_application_directory_points_to_project_when_not_frozen() -> None:
    assert (application_directory() / "app.py").is_file()


def test_application_directory_uses_executable_when_frozen(
    monkeypatch, tmp_path: Path
) -> None:
    executable = tmp_path / "OCR PDF.exe"
    monkeypatch.setattr("ocr_app.runtime.sys.frozen", True, raising=False)
    monkeypatch.setattr("ocr_app.runtime.sys.executable", str(executable))

    assert application_directory() == tmp_path.resolve()
