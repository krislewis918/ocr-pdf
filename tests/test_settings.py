import json
from pathlib import Path

from ocr_app.settings import AppSettings


def test_settings_round_trip_uses_only_small_configuration_file(
    tmp_path: Path,
) -> None:
    path = tmp_path / "settings.json"
    data_root = tmp_path / "ocr-data"
    data_root.mkdir()
    settings = AppSettings(
        language="en",
        data_root=str(data_root),
        last_output_directory=str(tmp_path),
        prevent_sleep=False,
        show_notifications=False,
    )

    settings.save(path)
    loaded = AppSettings.load(path)

    assert loaded == settings
    assert json.loads(path.read_text(encoding="utf-8"))["data_root"] == str(data_root)
    assert not path.with_suffix(".json.tmp").exists()


def test_invalid_settings_fall_back_without_crashing(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("not-json", encoding="utf-8")

    loaded = AppSettings.load(path)

    assert loaded.language in {"vi", "en"}
    assert not loaded.configured
