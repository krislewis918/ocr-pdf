import os
import subprocess

import pytest
from pdf2image import pdf2image as pdf2image_impl
from pytesseract import pytesseract as pytesseract_impl

from ocr_app import subprocess_utils


@pytest.mark.skipif(os.name != "nt", reason="Windows-specific subprocess flags")
def test_hidden_kwargs_disable_console_window() -> None:
    options = subprocess_utils.hidden_subprocess_kwargs()

    assert int(options["creationflags"]) & subprocess.CREATE_NO_WINDOW
    startupinfo = options["startupinfo"]
    assert isinstance(startupinfo, subprocess.STARTUPINFO)
    assert startupinfo.dwFlags & subprocess.STARTF_USESHOWWINDOW
    assert startupinfo.wShowWindow == subprocess.SW_HIDE


@pytest.mark.skipif(os.name != "nt", reason="Windows-specific subprocess flags")
def test_configure_applies_hidden_flags_to_both_libraries() -> None:
    subprocess_utils.configure_hidden_external_processes()

    assert pdf2image_impl.Popen is subprocess_utils._hidden_popen
    options = pytesseract_impl.subprocess_args()
    assert int(options["creationflags"]) & subprocess.CREATE_NO_WINDOW


@pytest.mark.skipif(os.name != "nt", reason="Windows-specific subprocess flags")
def test_hidden_options_preserve_existing_creation_flags() -> None:
    existing_flag = subprocess.CREATE_NEW_PROCESS_GROUP
    options = subprocess_utils._apply_hidden_options({"creationflags": existing_flag})

    assert int(options["creationflags"]) & existing_flag
    assert int(options["creationflags"]) & subprocess.CREATE_NO_WINDOW
