$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Cache = Join-Path $Root ".tool-cache"
$Tools = Join-Path $Root "tools"
$TesseractInstaller = Join-Path $Cache "tesseract-ocr-w64-setup-5.5.0.20241111.exe"
$PopplerArchive = Join-Path $Cache "Release-26.02.0-0.zip"
$TesseractDir = Join-Path $Tools "tesseract"
$PopplerDir = Join-Path $Tools "poppler"
$EngData = Join-Path $Cache "tessdata-best-eng.traineddata"
$VieData = Join-Path $Cache "tessdata-best-vie.traineddata"

$TesseractUrl = "https://github.com/tesseract-ocr/tesseract/releases/download/5.5.0/tesseract-ocr-w64-setup-5.5.0.20241111.exe"
$PopplerUrl = "https://github.com/oschwartz10612/poppler-windows/releases/download/v26.02.0-0/Release-26.02.0-0.zip"
$EngDataUrl = "https://github.com/tesseract-ocr/tessdata_best/raw/main/eng.traineddata"
$VieDataUrl = "https://github.com/tesseract-ocr/tessdata_best/raw/main/vie.traineddata"

New-Item -ItemType Directory -Path $Cache -Force | Out-Null
New-Item -ItemType Directory -Path $Tools -Force | Out-Null

if (-not (Test-Path -LiteralPath $TesseractInstaller)) {
    Write-Host "Downloading Tesseract 5.5.0..."
    Invoke-WebRequest -Uri $TesseractUrl -OutFile $TesseractInstaller
}
if (-not (Test-Path -LiteralPath $PopplerArchive)) {
    Write-Host "Downloading Poppler 26.02.0-0..."
    Invoke-WebRequest -Uri $PopplerUrl -OutFile $PopplerArchive
}
if (-not (Test-Path -LiteralPath $EngData)) {
    Write-Host "Downloading English accuracy model..."
    Invoke-WebRequest -Uri $EngDataUrl -OutFile $EngData
}
if (-not (Test-Path -LiteralPath $VieData)) {
    Write-Host "Downloading Vietnamese accuracy model..."
    Invoke-WebRequest -Uri $VieDataUrl -OutFile $VieData
}

if (-not (Test-Path -LiteralPath (Join-Path $TesseractDir "tesseract.exe"))) {
    if (Test-Path -LiteralPath $TesseractDir) {
        Remove-Item -LiteralPath $TesseractDir -Recurse -Force
    }
    New-Item -ItemType Directory -Path $TesseractDir -Force | Out-Null
    $SystemTesseractDir = Join-Path $env:ProgramFiles "Tesseract-OCR"
    $TesseractWasInstalled = Test-Path -LiteralPath (Join-Path $SystemTesseractDir "tesseract.exe")
    if (-not $TesseractWasInstalled) {
        Write-Host "Temporarily installing Tesseract for portable bundling..."
        $Process = Start-Process -FilePath $TesseractInstaller -ArgumentList "/S" -Wait -PassThru -WindowStyle Hidden
        if ($Process.ExitCode -ne 0) {
            throw "Tesseract installer exited with code $($Process.ExitCode)"
        }
    }
    if (-not (Test-Path -LiteralPath (Join-Path $SystemTesseractDir "tesseract.exe"))) {
        throw "Tesseract installation directory was not found: $SystemTesseractDir"
    }
    Copy-Item -Path (Join-Path $SystemTesseractDir "*") -Destination $TesseractDir -Recurse -Force
    Remove-Item -LiteralPath (Join-Path $TesseractDir "tesseract-uninstall.exe") -Force -ErrorAction SilentlyContinue

    if (-not $TesseractWasInstalled) {
        $Uninstaller = Join-Path $SystemTesseractDir "tesseract-uninstall.exe"
        if (Test-Path -LiteralPath $Uninstaller) {
            Write-Host "Removing temporary system Tesseract installation..."
            Start-Process -FilePath $Uninstaller -ArgumentList "/S" -Wait -WindowStyle Hidden
        }
    }
}

# Luôn dùng model tessdata_best để ưu tiên độ chính xác và đồng nhất mọi máy.
Copy-Item -LiteralPath $EngData -Destination (Join-Path $TesseractDir "tessdata\eng.traineddata") -Force
Copy-Item -LiteralPath $VieData -Destination (Join-Path $TesseractDir "tessdata\vie.traineddata") -Force

if (-not (Test-Path -LiteralPath (Join-Path $PopplerDir "Library\bin\pdfinfo.exe"))) {
    $ExtractDir = Join-Path $Cache "poppler-extracted"
    if (Test-Path -LiteralPath $ExtractDir) {
        Remove-Item -LiteralPath $ExtractDir -Recurse -Force
    }
    if (Test-Path -LiteralPath $PopplerDir) {
        Remove-Item -LiteralPath $PopplerDir -Recurse -Force
    }
    Write-Host "Extracting Poppler into the project..."
    Expand-Archive -LiteralPath $PopplerArchive -DestinationPath $ExtractDir -Force
    $ReleaseDir = Get-ChildItem -LiteralPath $ExtractDir -Directory | Select-Object -First 1
    if (-not $ReleaseDir) {
        throw "Could not locate Poppler release directory after extraction."
    }
    Move-Item -LiteralPath $ReleaseDir.FullName -Destination $PopplerDir
    Remove-Item -LiteralPath $ExtractDir -Recurse -Force
    # Header, import library và man pages không cần thiết khi chỉ chạy CLI.
    Remove-Item -LiteralPath (Join-Path $PopplerDir "Library\include") -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath (Join-Path $PopplerDir "Library\lib") -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath (Join-Path $PopplerDir "Library\share") -Recurse -Force -ErrorAction SilentlyContinue
    # Hai DLL binding này không được CLI pdfinfo/pdftoppm dùng và cần GTK DLL riêng.
    Remove-Item -LiteralPath (Join-Path $PopplerDir "Library\bin\poppler-glib.dll") -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath (Join-Path $PopplerDir "Library\bin\poppler-cpp.dll") -Force -ErrorAction SilentlyContinue
}

$Required = @(
    (Join-Path $TesseractDir "tesseract.exe"),
    (Join-Path $TesseractDir "tessdata\eng.traineddata"),
    (Join-Path $TesseractDir "tessdata\vie.traineddata"),
    (Join-Path $TesseractDir "tessdata\osd.traineddata"),
    (Join-Path $PopplerDir "Library\bin\pdfinfo.exe"),
    (Join-Path $PopplerDir "Library\bin\pdftoppm.exe")
)
foreach ($Path in $Required) {
    if (-not (Test-Path -LiteralPath $Path)) {
        throw "Required tool file is missing: $Path"
    }
}

Write-Host "Bundled OCR tools are ready."
