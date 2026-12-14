$ErrorActionPreference = "Stop"

Set-Location (Split-Path -Parent $PSScriptRoot)

function Invoke-Compose {
    & docker compose --env-file .env.global -p rag-global -f compose.global.yaml @args
    if ($LASTEXITCODE -ne 0) {
        throw "Docker Compose command failed."
    }
}

Write-Host "Checking global configuration..." -ForegroundColor Cyan

if (-not (Test-Path ".env.global")) {
    throw "Missing .env.global"
}

if (-not (Test-Path "compose.global.yaml")) {
    throw "Missing compose.global.yaml"
}

docker info --format '{{.ServerVersion}}'

if ($LASTEXITCODE -ne 0) {
    throw "Docker Engine is unavailable."
}

if ((Get-PSDrive C).Free -lt 20GB) {
    throw "Insufficient disk space on drive C."
}

Invoke-Compose config --quiet

Write-Host "Starting storage and AI services..." -ForegroundColor Cyan

Invoke-Compose up -d minio qdrant ollama

Write-Host "Preparing the local AI model..." -ForegroundColor Cyan

Invoke-Compose exec -T ollama ollama pull qwen2.5:3b

Write-Host "Building application images..." -ForegroundColor Cyan

Invoke-Compose build rag-engine ingestion backend frontend

Write-Host "Starting backend, frontend and RAG..." -ForegroundColor Cyan

Invoke-Compose up -d --wait --wait-timeout 600 rag-engine backend frontend

Write-Host "Starting ingestion worker..." -ForegroundColor Cyan

Invoke-Compose up -d ingestion

Invoke-Compose ps

Write-Host "Global startup completed." -ForegroundColor Green
Write-Host "Frontend: http://127.0.0.1:5173"
Write-Host "Backend: http://127.0.0.1:8200/docs"
Write-Host "MinIO: http://127.0.0.1:9201"
