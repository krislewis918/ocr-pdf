from pathlib import Path

from ocr_app.paths import build_output_paths, unique_path


def test_build_output_path_defaults_to_source_directory(tmp_path: Path) -> None:
    source = tmp_path / "contract.pdf"
    source.write_bytes(b"pdf")

    outputs = build_output_paths(source)

    assert outputs.searchable_pdf == tmp_path / "contract_searchable.pdf"


def test_build_output_path_uses_selected_directory(tmp_path: Path) -> None:
    source = tmp_path / "scan.pdf"
    source.write_bytes(b"pdf")
    output = tmp_path / "results"
    output.mkdir()

    assert build_output_paths(source, output).searchable_pdf == (
        output / "scan_searchable.pdf"
    )


def test_unique_path_increments_existing_name(tmp_path: Path) -> None:
    (tmp_path / "scan_searchable.pdf").write_bytes(b"old")
    (tmp_path / "scan_searchable_2.pdf").write_bytes(b"old")

    assert unique_path(tmp_path, "scan_searchable", ".pdf") == (
        tmp_path / "scan_searchable_3.pdf"
    )
