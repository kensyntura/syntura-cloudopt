$ErrorActionPreference = 'Stop'
$Root = 'C:\CloudOpt\cloudopt-0.2.0-alpha'
$Backend = Join-Path $Root 'backend'
$Py = Join-Path $Backend '.venv\Scripts\python.exe'
if(-not (Test-Path $Py)){ throw 'CloudOpt backend Python environment was not found' }
Push-Location $Backend
try {
  & $Py -m app.cloudopt_orchestration.self_test
  if($LASTEXITCODE){ throw 'Build 9 self test failed' }
  & $Py -c "from app.cloudopt_connections.azure import get_connection_config; from app.cloudopt_connections.permissions import permission_contract; from app.cloudopt_orchestration.models import STAGES; c=get_connection_config(); p=permission_contract(); assert c['client_secret_in_frontend'] is False; assert len(p['domains'])==14; assert len(STAGES)==10; print('CLOUDOPT AZURE BUILD 9 CONNECTION CONTRACT PASS',c['status'],len(p['domains']))"
  if($LASTEXITCODE){ throw 'Build 9 connection contract failed' }
  & $Py -c "from app.main import app; p={r.path for r in app.routes}; assert '/api/connections/azure/status' in p; assert '/api/connections/azure/permissions' in p; assert '/api/assessment/azure/orchestration' in p; print('CLOUDOPT AZURE BUILD 9 ROUTES PASS')"
  if($LASTEXITCODE){ throw 'Build 9 routes failed' }
  Write-Host ''
  Write-Host 'CLOUDOPT AZURE 1.0 BUILD 9 VALIDATION PASS' -ForegroundColor Green
} finally { Pop-Location }
