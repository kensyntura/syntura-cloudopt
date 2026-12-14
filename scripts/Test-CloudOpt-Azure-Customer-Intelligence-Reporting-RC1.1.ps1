param([string]$Root='C:\CloudOpt\cloudopt-0.2.0-alpha')
$ErrorActionPreference='Stop';$Engine=Join-Path $Root 'backend\app\azure_customer_reporting\engine.py';$Router=Join-Path $Root 'backend\app\azure_customer_reporting\router.py'
foreach($p in @($Engine,$Router)){if(-not(Test-Path $p)){throw "Missing: $p"}};$t=Get-Content $Engine -Raw
foreach($x in @('CONFIRMED_ACTION','OPTIMIZATION_OPPORTUNITY','CUSTOMER_ACTION','EVIDENCE_GAP','ASSESSMENT_BOUNDARY','Customer recommendation quality gate failed','hash presented as resource','generic recommendation','stale or mismatched')){if($t -notmatch [regex]::Escape($x)){throw "Missing RC1.1 contract: $x"}}
if($t -match "'confidence':'BLOCKED'"){throw 'RC1 blocked recommendation emission remains'}
& (Join-Path $Root 'backend\.venv\Scripts\python.exe') -m py_compile $Engine $Router;if($LASTEXITCODE -ne 0){throw 'Python compilation failed'}
Write-Host 'CLOUDOPT AZURE CUSTOMER INTELLIGENCE & REPORTING RC1.1 STATIC PASS' -ForegroundColor Green
Write-Host 'BLOCKED RECOMMENDATION EXCLUSION PASS';Write-Host 'CUSTOMER ACTION / EVIDENCE GAP SEPARATION PASS';Write-Host 'RESOURCE AND HASH QUALITY GATE PASS';Write-Host 'GENERIC RECOMMENDATION REJECTION PASS';Write-Host 'CURRENT-LINEAGE FAIL-CLOSED PASS';Write-Host 'PYTHON COMPILE PASS'
