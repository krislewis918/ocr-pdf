# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path


ROOT = Path(SPECPATH).resolve().parent

required_tool_files = [
    ROOT / "tools" / "tesseract" / "tesseract.exe",
    ROOT / "tools" / "tesseract" / "tessdata" / "eng.traineddata",
    ROOT / "tools" / "tesseract" / "tessdata" / "vie.traineddata",
    ROOT / "tools" / "tesseract" / "tessdata" / "osd.traineddata",
    ROOT / "tools" / "poppler" / "Library" / "bin" / "pdfinfo.exe",
    ROOT / "tools" / "poppler" / "Library" / "bin" / "pdftoppm.exe",
]
missing = [str(path) for path in required_tool_files if not path.is_file()]
if missing:
    raise SystemExit("Missing bundled OCR tools:\n" + "\n".join(missing))

datas = [
    (str(ROOT / "README.md"), "."),
    (str(ROOT / "CHANGELOG.md"), "."),
    (str(ROOT / "THIRD-PARTY-NOTICES.txt"), "."),
    (str(ROOT / "output" / "pdf" / "OCR-PDF-Sample.pdf"), "samples"),
]

a = Analysis(
    [str(ROOT / "app.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "ruff"],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="OCR PDF",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch="x86_64",
    codesign_identity=None,
    entitlements_file=None,
    version=str(ROOT / "packaging" / "version_info.txt"),
    contents_directory=".",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="OCR PDF",
)
