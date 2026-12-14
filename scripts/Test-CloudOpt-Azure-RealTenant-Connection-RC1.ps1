$ErrorActionPreference = "Stop"
$Root = "C:\CloudOpt\cloudopt-0.2.0-alpha"
$Backend = Join-Path $Root "backend"
$Py = Join-Path $Backend ".venv\Scripts\python.exe"
Push-Location $Backend
try {
  & $Py -m py_compile .\app\cloudopt_connections\azure.py .\app\cloudopt_connections\router.py .\app\cloudopt_connections\token_store.py
  if ($LASTEXITCODE) { throw "Azure real-tenant connection compilation failed" }
  & $Py -c "from app.main import app; p={r.path for r in app.routes}; required={'/api/connections/azure/status','/api/connections/azure/authorize','/api/connections/azure/callback','/api/connections/azure/subscriptions','/api/connections/azure/disconnect'}; assert required.issubset(p), required-p; print('CLOUDOPT AZURE REAL-TENANT CONNECTION ROUTES PASS')"
  if ($LASTEXITCODE) { throw "Azure connection route validation failed" }
  & $Py -c "from app.cloudopt_connections.azure import connection_status; s=connection_status(); assert s['pkce_required']; assert not s['frontend_secret_allowed']; assert len(s['permissions'])==14; print('CLOUDOPT AZURE REAL-TENANT CONNECTION CONTRACT PASS',s['state'],len(s['permissions']))"
  if ($LASTEXITCODE) { throw "Azure connection contract validation failed" }
} finally { Pop-Location }
Write-Host "CLOUDOPT AZURE REAL-TENANT CONNECTION RC1 VALIDATION PASS" -ForegroundColor Green
