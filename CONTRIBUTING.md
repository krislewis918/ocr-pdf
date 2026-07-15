# Contributing

Thank you for helping improve OCR PDF.

## Development setup

OCR PDF is developed and packaged on Windows. Python 3.11 or newer is
recommended.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\scripts\fetch_windows_tools.ps1
```

Run the quality checks before opening a pull request:

```powershell
.\.venv\Scripts\python.exe -m ruff check app.py ocr_app tests scripts\create_sample_pdf.py
.\.venv\Scripts\python.exe -m pytest -q
```

## Pull requests

- Keep each pull request focused on one problem.
- Add or update tests for behavior changes.
- Preserve compatibility with saved OCR jobs unless a migration is included.
- Do not commit PDFs containing personal data, downloaded engines, build
  artifacts, logs, settings, or OCR checkpoints.
- Update `CHANGELOG.md` for user-visible changes.

Bug reports should include the app version, Windows version, document language,
page number, expected behavior, and copied error details. Do not attach private
documents unless they have been safely redacted.
