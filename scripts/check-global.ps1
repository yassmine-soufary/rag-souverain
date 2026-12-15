$ErrorActionPreference = "Stop"

$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

function Invoke-Compose {
    docker compose --env-file .env.global `
        -p rag-global -f compose.global.yaml @args

    if ($LASTEXITCODE -ne 0) {
        throw "Docker Compose command failed"
    }
}

Write-Host "=== CONFIGURATION ===" -ForegroundColor Cyan

Invoke-Compose config --quiet

Write-Host "=== SERVICES ===" -ForegroundColor Cyan

Invoke-Compose ps -a

Write-Host "=== BACKEND HEALTH ===" -ForegroundColor Cyan

Invoke-Compose exec -T backend python -c "import urllib.request; assert urllib.request.urlopen('http://localhost:8000/health',timeout=10).status==200; print('Backend OK')"

Write-Host "=== MINIO CONNECTION ===" -ForegroundColor Cyan

Invoke-Compose exec -T backend python -c "from app.services.minio_client import client,BUCKET; assert BUCKET=='documents-global-test'; assert client.bucket_exists(BUCKET); print('MinIO OK')"

Write-Host "=== SQLITE CONNECTION ===" -ForegroundColor Cyan

Invoke-Compose exec -T backend python -c "from app.services.permissions import is_revoked; is_revoked('healthcheck'); print('SQLite OK')"

Write-Host "=== RAG READINESS ===" -ForegroundColor Cyan

Invoke-Compose exec -T backend python -c "import urllib.request; assert urllib.request.urlopen('http://rag-engine:8001/health/ready',timeout=15).status==200; print('RAG ready')"

Write-Host "=== OLLAMA MODEL ===" -ForegroundColor Cyan

Invoke-Compose exec -T ollama ollama show qwen2.5:3b

Write-Host "=== FRONTEND ===" -ForegroundColor Cyan

$response = Invoke-WebRequest `
    -Uri "http://127.0.0.1:5173" `
    -UseBasicParsing `
    -TimeoutSec 15

if ($response.StatusCode -ne 200) {
    throw "Frontend unavailable"
}

Write-Host "Infrastructure checks passed" -ForegroundColor Green
Write-Host "Functional end-to-end tests still required"
