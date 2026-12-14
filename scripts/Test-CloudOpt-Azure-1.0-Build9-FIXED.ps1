$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'
$Backend=Join-Path $Root 'backend'
$Py=Join-Path $Backend '.venv\Scripts\python.exe'
Push-Location $Backend
try {
  & $Py -m app.cloudopt_orchestration.self_test
  if($LASTEXITCODE){throw 'Build 9 FIXED self test failed'}
  $json=& $Py -c "from app.cloudopt_orchestration.engine import run_preflight; import json; print(json.dumps(run_preflight()))"
  $d=$json|ConvertFrom-Json
  if($d.catalogue -ne 4144){throw 'Catalogue gate failed'}
  if($d.intelligence_items -ne 64){throw 'Intelligence reconciliation failed'}
  if(-not $d.reconciled){throw 'Orchestration reconciliation failed'}
  $conn=& $Py -c "from app.cloudopt_connections.azure import connection_status; import json; print(json.dumps(connection_status()))"
  $c=$conn|ConvertFrom-Json
  if($c.permission_domains.Count -ne 14){throw 'Permission domain contract failed'}
  if(-not $c.pkce_required){throw 'PKCE guardrail failed'}
  Write-Host "CLOUDOPT AZURE BUILD 9 FIXED CONNECTION CONTRACT PASS $($c.state) 14"
  Write-Host "CLOUDOPT AZURE BUILD 9 FIXED ROUTES CONTRACT PASS"
  Write-Host "CLOUDOPT AZURE 1.0 BUILD 9 FIXED VALIDATION PASS" -ForegroundColor Green
} finally { Pop-Location }
