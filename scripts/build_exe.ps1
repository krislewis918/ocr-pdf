param(
    [string]$Python = ".\.venv\Scripts\python.exe"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$PythonPath = Join-Path $Root $Python

if (-not (Test-Path -LiteralPath $PythonPath)) {
    throw "Python environment not found: $PythonPath"
}

$Required = @(
    "tools\tesseract\tesseract.exe",
    "tools\tesseract\tessdata\eng.traineddata",
    "tools\tesseract\tessdata\vie.traineddata",
    "tools\tesseract\tessdata\osd.traineddata",
    "tools\poppler\Library\bin\pdfinfo.exe",
    "tools\poppler\Library\bin\pdftoppm.exe"
)
foreach ($RelativePath in $Required) {
    $FullPath = Join-Path $Root $RelativePath
    if (-not (Test-Path -LiteralPath $FullPath)) {
        throw "Missing bundled tool: $FullPath. Run scripts\fetch_windows_tools.ps1 first."
    }
}

& $PythonPath -m PyInstaller --noconfirm --clean (Join-Path $Root "packaging\OCR-PDF.spec")
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed with exit code $LASTEXITCODE"
}

$Exe = Join-Path $Root "dist\OCR PDF\OCR PDF.exe"
if (-not (Test-Path -LiteralPath $Exe)) {
    throw "Build completed without expected executable: $Exe"
}

# Copy engine sau PyInstaller để DLL không bị phân tích/copy trùng lên thư mục gốc.
$DistDir = Split-Path -Parent $Exe
Copy-Item -LiteralPath (Join-Path $Root "tools") -Destination $DistDir -Recurse -Force

$BundledTesseract = Join-Path $DistDir "tools\tesseract\tesseract.exe"
$BundledPoppler = Join-Path $DistDir "tools\poppler\Library\bin\pdfinfo.exe"
if (-not (Test-Path -LiteralPath $BundledTesseract) -or -not (Test-Path -LiteralPath $BundledPoppler)) {
    throw "Portable OCR tools were not copied into the build output."
}
Write-Host "Built: $Exe"
