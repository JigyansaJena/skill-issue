# One-time setup on Windows (PowerShell). Requires Python 3.11+ and Node.js 20+.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
py -3 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install --upgrade pip | Out-Null
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Push-Location frontend; npm ci; Pop-Location
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
Write-Host "Setup done. Start with: .\scripts\dev.ps1"
