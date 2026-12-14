$ErrorActionPreference = 'Stop'

$Root    = 'C:\CloudOpt\cloudopt-0.2.0-alpha'
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'
$Python  = Join-Path $Root '.venv\Scripts\python.exe'

if (-not (Test-Path $Python)) {
    throw "CloudOpt Python runtime not found: $Python"
}

Write-Host 'Validating CloudOpt Azure 0.6.0-A backend...' -ForegroundColor Cyan

Push-Location $Backend
try {
    & $Python -c "from app.azure_provider.router import status; s=status(); print('AZURE API IMPORT PASS',s['release'],s['state'])"

    if ($LASTEXITCODE -ne 0) {
        throw "Azure backend validation failed with exit code $LASTEXITCODE"
    }
}
finally {
    Pop-Location
}

Write-Host 'Validating CloudOpt frontend build...' -ForegroundColor Cyan

Push-Location $Frontend
try {
    npm run build

    if ($LASTEXITCODE -ne 0) {
        throw "CloudOpt frontend build failed with exit code $LASTEXITCODE"
    }
}
finally {
    Pop-Location
}

Write-Host ''
Write-Host 'CLOUDOPT AZURE 0.6.0-A STATIC VALIDATION PASS' -ForegroundColor Green
