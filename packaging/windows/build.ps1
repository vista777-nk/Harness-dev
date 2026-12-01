$ErrorActionPreference = "Stop"

$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Push-Location $root
try {
    & ".\.venv\Scripts\pyinstaller.exe" "packaging\windows\Harness.spec" --noconfirm --clean
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed with exit code $LASTEXITCODE"
    }
    Write-Host "Built: $root\dist\Harness.exe"
}
finally {
    Pop-Location
}
