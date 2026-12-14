param([string]$Root='C:\CloudOpt\cloudopt-0.2.0-alpha')
$ErrorActionPreference='Stop';$Engine=Join-Path $Root 'backend\app\azure_customer_reporting\engine.py';$t=Get-Content $Engine -Raw
if($t -notmatch [regex]::Escape("x.get('type') not in {'CONFIRMED_ACTION','OPTIMIZATION_OPPORTUNITY'}")){throw 'RC1.1.1 class-based gate missing'}
if($t -match [regex]::Escape("_reason_class(x.get('observed'))")){throw 'Rendered observation is still being reclassified'}
if($t -notmatch 'RC1.1.1'){throw 'RC1.1.1 release marker missing'}
& (Join-Path $Root 'backend\.venv\Scripts\python.exe') -m py_compile $Engine;if($LASTEXITCODE -ne 0){throw 'Python compilation failed'}
Write-Host 'CLOUDOPT AZURE CUSTOMER INTELLIGENCE & REPORTING RC1.1.1 STATIC PASS' -ForegroundColor Green
Write-Host 'SOURCE-STATE ELIGIBILITY GATE PASS';Write-Host 'RENDERED-TEXT FALSE-POSITIVE FIX PASS';Write-Host 'FAIL-CLOSED RECOMMENDATION CLASS GATE PASS';Write-Host 'PYTHON COMPILE PASS'
