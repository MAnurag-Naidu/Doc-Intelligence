# start.ps1 — launch the unified OCR app (PaddleOCR + Gemini) on port 8000.
#
# One FastAPI service handles BOTH images and PDFs:
#   images / screenshots / PDFs -> PaddleOCR + Gemini
#
# Prereqs:
#   - .env has GEMINI_API_KEY (and optional GEMINI_MODEL / GEMINI_FALLBACK_MODEL).
#   - venv exists (see below); if missing this script creates it and installs
#     requirements.txt.
#
# Usage:  powershell -ExecutionPolicy Bypass -File .\start.ps1

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$py = Join-Path $root ".venv\Scripts\python.exe"

# --- venv (create once) -----------------------------------------------------
if (-not (Test-Path $py)) {
    Write-Host "Creating virtualenv..." -ForegroundColor Cyan
    python -m venv (Join-Path $root ".venv")
    & $py -m pip install --upgrade pip
    & $py -m pip install -r (Join-Path $root "requirements.txt")
}

# --- start the server -------------------------------------------------------
Write-Host "Starting app on port 8000 ..." -ForegroundColor Green
$cmd = "Set-Location '$root'; & '$py' -m uvicorn app:app --host 127.0.0.1 --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $cmd | Out-Null

# --- wait for the server to answer (models load at startup) -----------------
function Wait-Up($name, $url, $timeoutSec = 120) {
    Write-Host "Waiting for $name ($url) ..." -ForegroundColor Cyan
    $deadline = (Get-Date).AddSeconds($timeoutSec)
    while ((Get-Date) -lt $deadline) {
        try {
            Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 5 | Out-Null
            Write-Host "  $name is up." -ForegroundColor Green
            return $true
        } catch { Start-Sleep -Seconds 2 }
    }
    Write-Host "  $name did not respond within $timeoutSec s (check its window)." -ForegroundColor Yellow
    return $false
}

Wait-Up "app" "http://127.0.0.1:8000/" | Out-Null

Write-Host ""
Write-Host "All set. Open the app:  http://127.0.0.1:8000" -ForegroundColor Green
Start-Process "http://127.0.0.1:8000"
