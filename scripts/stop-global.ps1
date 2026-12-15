$ErrorActionPreference = "Stop"

Set-Location (Split-Path -Parent $PSScriptRoot)

Write-Host "Stopping global services..." -ForegroundColor Cyan

docker compose --env-file .env.global -p rag-global -f compose.global.yaml stop

if ($LASTEXITCODE -ne 0) {
    throw "Unable to stop global services."
}

Write-Host "Services stopped successfully." -ForegroundColor Green
Write-Host "All persistent volumes have been preserved."
