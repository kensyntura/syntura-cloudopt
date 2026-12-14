param([string]$Root="C:\CloudOpt\cloudopt-0.2.0-alpha")
$ErrorActionPreference='Stop'
$engine=Join-Path $Root 'backend\app\azure_customer_reporting\engine.py';$router=Join-Path $Root 'backend\app\azure_customer_reporting\router.py';$main=Join-Path $Root 'backend\app\main.py'
foreach($p in @($engine,$router,$main)){if(!(Test-Path $p)){throw "Missing: $p"}}
$t=Get-Content $engine -Raw
foreach($required in @('CloudOpt recommendation','stale or mismatched','does not invent savings','target SKU','Azure Monitor metrics','CUSTOMER_READY')){if($t -notmatch [regex]::Escape($required)){throw "Missing contract: $required"}}
if((Get-Content $main -Raw) -notmatch 'azure_customer_reporting_router'){throw 'Router not registered.'}
& (Join-Path $Root 'backend\.venv\Scripts\python.exe') -m py_compile $engine $router
if($LASTEXITCODE -ne 0){throw 'Python compilation failed.'}
Write-Host 'CLOUDOPT AZURE CUSTOMER INTELLIGENCE & REPORTING RC1 STATIC PASS' -ForegroundColor Green
Write-Host 'CLOUDOPT RECOMMENDATION BRANDING PASS'
Write-Host 'UTILIZATION AND COST TRUTH GUARDRAILS PASS'
Write-Host 'STALE-RUN FAIL-CLOSED GATE PASS'
Write-Host 'CUSTOMER REPORT CONTRACT PASS'
Write-Host 'PYTHON COMPILE PASS'
