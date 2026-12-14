$ErrorActionPreference = "Stop"
$Root = "C:\CloudOpt\cloudopt-0.2.0-alpha"
$Backend = Join-Path $Root "backend"
$Py = Join-Path $Backend ".venv\Scripts\python.exe"
Push-Location $Backend
try {
  & $Py -m py_compile .\app\azure_provider\live_collector.py
  if ($LASTEXITCODE) { throw "Azure live collector compilation failed" }
  & $Py -c "from app.main import app; p={r.path for r in app.routes}; required={'/api/azure/live-collection/run','/api/azure/live-collection/latest'}; assert required.issubset(p), required-p; print('CLOUDOPT AZURE LIVE COLLECTION ROUTES PASS')"
  if ($LASTEXITCODE) { throw "Azure live collector route validation failed" }
  & $Py -c "from app.azure_provider.live_collector import QUERIES; assert len(QUERIES)==7; print('CLOUDOPT AZURE LIVE COLLECTION CONTRACT PASS',len(QUERIES))"
  if ($LASTEXITCODE) { throw "Azure live collector contract validation failed" }
} finally { Pop-Location }
Write-Host "CLOUDOPT AZURE LIVE COLLECTION RC1 VALIDATION PASS" -ForegroundColor Green
