$ErrorActionPreference = "Stop"

$root = Split-Path $PSScriptRoot -Parent
$envPath = Join-Path $root ".env"

if (-not (Test-Path $envPath)) {
    throw "Missing .env file"
}

$values = @{}

foreach ($line in Get-Content $envPath) {
    if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$') {
        $key = $Matches[1]
        $value = $Matches[2].Trim()

        if (
            ($value.StartsWith('"') -and $value.EndsWith('"')) -or
            ($value.StartsWith("'") -and $value.EndsWith("'"))
        ) {
            $value = $value.Substring(1, $value.Length - 2)
        }

        $values[$key] = $value
    }
}

function Get-RequiredValue($key) {
    if (
        -not $values.ContainsKey($key) -or
        [string]::IsNullOrWhiteSpace($values[$key])
    ) {
        throw "Missing variable: $key"
    }

    return $values[$key]
}

function Apply-Secret($name, $data) {
    $manifest = @{
        apiVersion = "v1"
        kind = "Secret"
        metadata = @{
            name = $name
            namespace = "rag-souverain"
        }
        type = "Opaque"
        stringData = $data
    }

    $manifest | ConvertTo-Json -Depth 8 -Compress |
        minikube kubectl -- apply --server-side --field-manager=rag-secrets -f -

    if ($LASTEXITCODE -ne 0) {
        throw "Failed to apply secret: $name"
    }
}

$minioUser = Get-RequiredValue "MINIO_ROOT_USER"
$minioPassword = Get-RequiredValue "MINIO_ROOT_PASSWORD"
$backendToken = Get-RequiredValue "BACKEND_RAG_TOKEN"
$ingestionToken = Get-RequiredValue "INGESTION_RAG_TOKEN"

if ($backendToken -ceq $ingestionToken) {
    throw "RAG tokens must be different"
}

Apply-Secret "minio-secret" @{
    MINIO_ROOT_USER = $minioUser
    MINIO_ROOT_PASSWORD = $minioPassword
}

Apply-Secret "ingestion-secret" @{
    MINIO_ROOT_USER = $minioUser
    MINIO_ROOT_PASSWORD = $minioPassword
    RAG_INTERNAL_TOKEN = $ingestionToken
}

Apply-Secret "rag-secret" @{
    RAG_BACKEND_TOKEN = $backendToken
    RAG_INGESTION_TOKEN = $ingestionToken
}

Apply-Secret "backend-secret" @{
    MINIO_ROOT_USER = $minioUser
    MINIO_ROOT_PASSWORD = $minioPassword
    JWT_SECRET_KEY = (Get-RequiredValue "JWT_SECRET_KEY")
    ADMIN_PASSWORD = (Get-RequiredValue "ADMIN_PASSWORD")
    USER1_PASSWORD = (Get-RequiredValue "USER1_PASSWORD")
    USER2_PASSWORD = (Get-RequiredValue "USER2_PASSWORD")
    RAG_INTERNAL_TOKEN = $backendToken
}

Write-Host "Integration secrets configured successfully."
Write-Host "Backend secret configured successfully."
