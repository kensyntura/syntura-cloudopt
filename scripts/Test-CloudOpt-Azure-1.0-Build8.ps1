$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'; $Backend=Join-Path $Root 'backend'; $Py=Join-Path $Backend '.venv\Scripts\python.exe'
Push-Location $Backend
try {
  & $Py -m app.cloudopt_product_acceptance.self_test; if($LASTEXITCODE){throw 'Build 8 self test failed'}
  & $Py -c "from app.main import app; p={r.path for r in app.routes}; assert '/api/product/acceptance/azure' in p; print('CLOUDOPT AZURE BUILD 8 ROUTES PASS')"; if($LASTEXITCODE){throw 'Build 8 route validation failed'}
  $d=Get-Content '.\data\cloudopt_product_acceptance\latest.json' -Raw | ConvertFrom-Json
  if($d.technical.catalogue -ne 4144){throw 'Build 8 catalogue gate failed'}
  if(-not $d.reconciled){throw 'Build 8 reconciliation failed'}
  $d | Select-Object release,state,reconciled,@{n='catalogue';e={$_.technical.catalogue}},@{n='applicable';e={$_.technical.applicable}},@{n='resolved';e={$_.technical.resolved}},@{n='partial';e={$_.technical.partial}},@{n='resolved_pct';e={$_.technical.resolved_evidence_coverage_pct}},@{n='assisted_pct';e={$_.technical.evidence_assisted_coverage_pct}},@{n='confirmed_findings';e={$_.customer_intelligence.confirmed_findings}},@{n='verification_queue';e={$_.customer_intelligence.verification_queue}} | Format-List
  Write-Host 'CLOUDOPT AZURE 1.0 BUILD 8 VALIDATION PASS' -ForegroundColor Green
} finally { Pop-Location }
