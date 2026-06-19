$ErrorActionPreference = 'Stop'

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

if (-not (Test-Path '.venv')) {
    py -3 -m venv .venv
}

& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm screen_translator.spec

$Archive = Join-Path $RepoRoot 'dist\ScreenOCRTranslator.zip'
if (Test-Path $Archive) {
    Remove-Item $Archive -Force
}
Compress-Archive -Path (Join-Path $RepoRoot 'dist\ScreenOCRTranslator') -DestinationPath $Archive -Force
Write-Host "Portable distribution: dist\ScreenOCRTranslator"
Write-Host "Archive: dist\ScreenOCRTranslator.zip"
