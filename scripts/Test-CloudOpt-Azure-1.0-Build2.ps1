$ErrorActionPreference = 'Stop'
$Root = 'C:\CloudOpt\cloudopt-0.2.0-alpha'
$Backend = Join-Path $Root 'backend'
$Py = Join-Path $Backend '.venv\Scripts\python.exe'
if (-not (Test-Path $Py)) { throw "CloudOpt Python runtime missing: $Py" }
Push-Location $Backend
try {
    $PythonFiles = Get-ChildItem (Join-Path $Backend 'app\azure_evidence_federation') -File -Filter '*.py'
    foreach ($PythonFile in $PythonFiles) {
        & $Py -m py_compile $PythonFile.FullName
        if ($LASTEXITCODE) { throw "Python compile failed: $($PythonFile.Name)" }
    }
    & $Py -m app.azure_evidence_federation.self_test
    if ($LASTEXITCODE) { throw 'Azure evidence federation self-test failed' }
    & $Py -c "from app.main import app; p={r.path for r in app.routes}; assert '/api/azure/product-integration/evidence/status' in p; assert '/api/azure/product-integration/evidence/federate' in p; print('CLOUDOPT AZURE BUILD 2 ROUTES PASS')"
    if ($LASTEXITCODE) { throw 'Azure Build 2 route validation failed' }
} finally { Pop-Location }
Write-Host 'CLOUDOPT AZURE 1.0 BUILD 2 VALIDATION PASS' -ForegroundColor Green
