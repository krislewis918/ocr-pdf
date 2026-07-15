# OCR PDF 1.2

[![CI](https://github.com/krislewis918/ocr-pdf/actions/workflows/ci.yml/badge.svg)](https://github.com/krislewis918/ocr-pdf/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/krislewis918/ocr-pdf)](https://github.com/krislewis918/ocr-pdf/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[Tiếng Việt](README.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT License](LICENSE)

OCR PDF is a Windows desktop application that turns scanned PDFs into
searchable PDFs. It preserves the compressed visual content from the source
document and adds a hidden OCR text layer instead of rasterizing the entire
document again.

- Processes documents locally without uploading source files or results.
- Supports English, Vietnamese, and bilingual English + Vietnamese documents.
- Saves progress after every page and can resume after the app is closed.
- Preserves source images to keep output size under control.
- Automatically handles page orientation, slight skew, and faint scans.

## Download and installation

Download `OCR-PDF-Setup-1.2.0.exe` and `SHA256SUMS.txt` from [GitHub
Releases](https://github.com/krislewis918/ocr-pdf/releases/latest). Optionally
verify the SHA-256 checksum, then run the installer.

The installer includes the Python runtime, OCR/PDF engines, and English and
Vietnamese language data. The destination folder can be selected during setup.

The installer is not code-signed, so Windows SmartScreen may display an
Unknown publisher warning. If you downloaded the file from the official
release and its checksum matches, select **More info** and **Run anyway**.

## Usage

1. Choose a source PDF.
2. Select English, Vietnamese, or English + Vietnamese.
3. Process all pages or enter a range such as `1-5, 8, 12-20`.
4. Choose an output folder and select **Start OCR**.
5. Open the output folder when processing finishes.

Output files use the following naming scheme and never overwrite existing
files:

```text
document_searchable.pdf
document_searchable_2.pdf
```

## Jobs, pause, and resume

- Progress is checkpointed after every completed page.
- A running job can be paused, the app can be closed, and the job can be
  resumed later.
- Multiple jobs can be queued, but only one runs at a time.
- Cancelling a job removes its checkpoint without changing the source PDF.
- A temporarily failed page is retried once without discarding earlier pages.

## OCR quality

- Pages rotated by 90, 180, or 270 degrees can be corrected automatically.
- Slight deskew and gentle faint-scan enhancement are applied only to the OCR
  working image.
- The original visual layer is preserved. OCR coordinates are mapped back to
  the original page geometry.
- Saved jobs created by version 1.1.x resume with the legacy English pipeline
  to avoid mixing incompatible checkpoints.

## Development

Windows and Python 3.11 or newer are recommended:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\scripts\fetch_windows_tools.ps1
.\.venv\Scripts\python.exe app.py
```

Run the quality checks:

```powershell
.\.venv\Scripts\python.exe -m ruff check app.py ocr_app tests scripts\create_sample_pdf.py
.\.venv\Scripts\python.exe -m pytest -q
```

Build the Windows installer:

```powershell
.\scripts\build_installer.ps1
```

Downloaded engines, build output, installers, OCR checkpoints, logs, and local
settings are intentionally excluded from Git.

## Limitations

- Searchable PDF is the only output format.
- Complex tables and multi-column pages may not copy text in perfect reading
  order even when the hidden text layer is visually aligned.
- Only one OCR job runs at a time.
- The current installer is not code-signed.

## Privacy and security

OCR PDF has no telemetry and does not send PDF content to a server. Checkpoints,
logs, and output files stay in user-selected folders. Redact personal data from
screenshots and logs before filing an issue. See [SECURITY.md](SECURITY.md) for
vulnerability reporting guidance.

## License

OCR PDF source code is released under the [MIT License](LICENSE). Tesseract,
Poppler, trained data, and bundled Python libraries retain their respective
licenses; see [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt).
