# FreightDesk AI — Start Frontend
# Run this from anywhere: right-click → "Run with PowerShell"
# Or from terminal: .\start-frontend.ps1

$frontendDir = Join-Path $PSScriptRoot "frontend"

if (-not (Test-Path (Join-Path $frontendDir "node_modules"))) {
    Write-Host "Installing npm packages..." -ForegroundColor Yellow
    Set-Location $frontendDir
    npm install
}

Write-Host "Starting FreightDesk AI frontend..." -ForegroundColor Green
Write-Host "UI: http://localhost:5173" -ForegroundColor Cyan
Write-Host "Press Ctrl+C to stop." -ForegroundColor Yellow
Write-Host ""

Set-Location $frontendDir
npm run dev
