$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$pyi = Join-Path $PSScriptRoot ".venv\Scripts\pyinstaller.exe"

if (-not (Test-Path $py)) {
    throw "Virtual environment not found at .venv. Run run.ps1 or pip install -r requirements.txt first."
}

# Gracefully close any running LiveTranslate.exe so --onefile cleans %TEMP%\_MEI*
Get-Process LiveTranslate -ErrorAction SilentlyContinue | ForEach-Object { $_.CloseMainWindow() | Out-Null }
Start-Sleep -Seconds 2
Stop-Process -Name LiveTranslate -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 400

# Remove any leftover intermediate build folder or old onedir dist folder
Remove-Item -Recurse -Force (Join-Path $PSScriptRoot "build") -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force (Join-Path $PSScriptRoot "dist\LiveTranslate") -ErrorAction SilentlyContinue

Write-Host "Generating assets\app.ico..."
$env:QT_QPA_PLATFORM = "offscreen"
& $py -c "from PyQt6.QtWidgets import QApplication; from app.icon_gen import save_ico; app = QApplication([]); save_ico('assets/app.ico')"
Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue

$workDir = Join-Path $PSScriptRoot ".pyi_build"
Remove-Item -Recurse -Force $workDir -ErrorAction SilentlyContinue

try {
    Write-Host "Building standalone single-file Windows EXE via PyInstaller..."
    & $pyi --noconfirm --clean --workpath $workDir --distpath (Join-Path $PSScriptRoot "dist") LiveTranslate.spec
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller build failed with exit code $LASTEXITCODE"
    }
}
finally {
    Remove-Item -Recurse -Force $workDir -ErrorAction SilentlyContinue
}

$exePath = Join-Path $PSScriptRoot "dist\LiveTranslate.exe"
if (-not (Test-Path $exePath)) {
    throw "Expected output EXE not found at $exePath"
}

$sizeMB = [math]::Round((Get-Item $exePath).Length / 1MB, 1)
Write-Host "Build complete: $exePath ($sizeMB MB)"
