param(
    [switch]$SkipExeBuild
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

if (-not $SkipExeBuild) {
    & (Join-Path $PSScriptRoot "build_exe.ps1")
}

$Candidates = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
)
$ISCC = $Candidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
if (-not $ISCC) {
    $Command = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($Command) {
        $ISCC = $Command.Source
    }
}
if (-not $ISCC) {
    throw "Inno Setup compiler not found. Install it with: winget install --id JRSoftware.InnoSetup -e"
}

$InstallerScript = Join-Path $Root "installer\OCR-PDF.iss"
& $ISCC $InstallerScript
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup build failed with exit code $LASTEXITCODE"
}

$VersionMatch = Select-String -LiteralPath $InstallerScript -Pattern '^#define AppVersion "([^"]+)"$'
if (-not $VersionMatch -or -not $VersionMatch.Matches[0].Success) {
    throw "Could not read AppVersion from: $InstallerScript"
}
$AppVersion = $VersionMatch.Matches[0].Groups[1].Value
$Installer = Join-Path $Root "release\OCR-PDF-Setup-$AppVersion.exe"
if (-not (Test-Path -LiteralPath $Installer)) {
    throw "Installer was not created: $Installer"
}

# Sinh checksum cùng artifact để người dùng có thể kiểm tra file tải/copy có nguyên vẹn.
$ChecksumPath = Join-Path $Root "release\SHA256SUMS.txt"
$Hash = (Get-FileHash -LiteralPath $Installer -Algorithm SHA256).Hash
Set-Content -LiteralPath $ChecksumPath -Value "$Hash  $(Split-Path -Leaf $Installer)" -Encoding ASCII

Write-Host "Built installer: $Installer"
Write-Host "SHA-256: $Hash"
