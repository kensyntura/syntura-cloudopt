$ErrorActionPreference='Stop'; $Root='C:\CloudOpt\cloudopt-0.2.0-alpha'; $Py="$Root\backend\.venv\Scripts\python.exe"
$files=Get-ChildItem "$Root\backend\app\azure_product_resolution" -File -Filter '*.py'; foreach($f in $files){& $Py -m py_compile $f.FullName; if($LASTEXITCODE){throw "Compile failed: $($f.Name)"}}
Push-Location "$Root\backend"; try { & $Py -m app.azure_product_resolution.self_test; if($LASTEXITCODE){throw 'Build 3 self-test failed'}; & $Py -c "from app.main import app; p={r.path for r in app.routes}; assert '/api/azure/product-resolution/run' in p; assert '/api/azure/product-resolution/latest' in p; print('CLOUDOPT AZURE BUILD 3 ROUTES PASS')"; if($LASTEXITCODE){throw 'Route validation failed'} } finally { Pop-Location }
$d=Get-Content "$Root\backend\data\azure_product_resolution\latest.json" -Raw|ConvertFrom-Json
if($d.coverage.catalogue -ne 4144){throw 'Catalogue does not reconcile to 4144'}
if(-not $d.coverage.reconciled){throw 'Assessment reconciliation failed'}
if([double]$d.coverage.resolved_evidence_coverage_pct -gt [double]$d.coverage.evidence_assisted_coverage_pct){throw 'Coverage truth guardrail failed'}
$d | Select-Object release,run_id,state,@{n='catalogue';e={$_.coverage.catalogue}},@{n='applicable';e={$_.coverage.applicable}},@{n='resolved';e={$_.coverage.resolved}},@{n='partial';e={$_.coverage.partial}},@{n='resolved_pct';e={$_.coverage.resolved_evidence_coverage_pct}},@{n='assisted_pct';e={$_.coverage.evidence_assisted_coverage_pct}} | Format-List
Write-Host 'CLOUDOPT AZURE 1.0 BUILD 3 VALIDATION PASS' -ForegroundColor Green
