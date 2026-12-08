# FreightDesk AI — Start Backend
# Run this from anywhere: right-click → "Run with PowerShell"
# Or from terminal: .\start-backend.ps1

$backendDir = Join-Path $PSScriptRoot "backend"
$python = Join-Path $backendDir ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    Write-Host "ERROR: Virtual environment not found at $python" -ForegroundColor Red
    Write-Host "Run this first from the backend folder:" -ForegroundColor Yellow
    Write-Host "  python -m venv .venv" -ForegroundColor Cyan
    Write-Host "  .\.venv\Scripts\python.exe -m pip install -e '.[dev]'" -ForegroundColor Cyan
    Read-Host "Press Enter to exit"
    exit 1
}

Write-Host "Starting FreightDesk AI backend..." -ForegroundColor Green
Write-Host "API: http://localhost:8000" -ForegroundColor Cyan
Write-Host "Docs: http://localhost:8000/docs" -ForegroundColor Cyan
Write-Host "Press Ctrl+C to stop." -ForegroundColor Yellow
Write-Host ""

Set-Location $backendDir
& $python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
