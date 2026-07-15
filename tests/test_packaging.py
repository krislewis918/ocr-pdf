import re
from pathlib import Path

from ocr_app import __version__


ROOT = Path(__file__).resolve().parent.parent


def test_installer_version_and_custom_directory_are_configured() -> None:
    installer = (ROOT / "installer" / "OCR-PDF.iss").read_text(encoding="utf-8")
    match = re.search(r'^#define AppVersion "([^"]+)"$', installer, re.MULTILINE)
    assert match and match.group(1) == __version__
    assert "DisableDirPage=no" in installer
    assert "UsePreviousAppDir=yes" in installer


def test_release_bundle_contains_sample_and_no_docx_dependency() -> None:
    spec = (ROOT / "packaging" / "OCR-PDF.spec").read_text(encoding="utf-8")
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    assert "OCR-PDF-Sample.pdf" in spec
    assert "vie.traineddata" in spec
    assert "osd.traineddata" in spec
    assert "python-docx" not in requirements


def test_uninstaller_only_cleans_app_owned_data_when_user_agrees() -> None:
    installer = (ROOT / "installer" / "OCR-PDF.iss").read_text(encoding="utf-8")
    assert "Choice = IDYES" in installer
    assert "'.ocr-pdf-data'" in installer
    assert "+ 'jobs'" in installer
    assert "+ 'logs'" in installer
    assert "DelTree(DataRoot" not in installer
