$ErrorActionPreference = "Stop"

$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

function Assert-ExitCode($message) {
    if ($LASTEXITCODE -ne 0) {
        throw $message
    }
}

Write-Host "=== BACKEND TESTS ===" -ForegroundColor Cyan

$env:PYTHONPATH = Join-Path $root "backend"

python -m pytest `
    backend/tests/test_api.py `
    backend/tests/test_rag.py `
    backend/tests/test_deletion.py `
    backend/tests/test_permissions.py `
    backend/tests/test_rag_client.py -v

Assert-ExitCode "Backend tests failed"

Write-Host "=== FRONTEND BUILD ===" -ForegroundColor Cyan

Push-Location frontend

try {
    npm run build
    Assert-ExitCode "Frontend build failed"
}
finally {
    Pop-Location
}

Write-Host "=== DOCKER COMPOSE ===" -ForegroundColor Cyan

docker compose -f compose.yaml config --quiet

Assert-ExitCode "Invalid standalone Compose configuration"

docker compose -p rag-test -f compose.test.yaml config --quiet

Assert-ExitCode "Invalid test Compose configuration"

docker compose `
    -f compose.yaml `
    -f compose.integration.yaml `
    --profile ingestion config --quiet

Assert-ExitCode "Invalid integration Compose configuration"

Write-Host "=== VALIDATION SUCCESSFUL ===" -ForegroundColor Green
