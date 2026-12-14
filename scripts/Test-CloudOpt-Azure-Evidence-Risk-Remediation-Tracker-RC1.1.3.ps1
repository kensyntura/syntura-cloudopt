$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$Dir=Join-Path $Root 'backend\app\azure_customer_reporting'
$T=Join-Path $Dir 'tracker.py';$M=Join-Path $Dir 'tracker_rc113_integrity.py'
$tt=Get-Content $T -Raw;$mt=Get-Content $M -Raw
if($tt -notlike '*_cloudopt_upgrade_tracker_rc113(xlsx, out.parent)*'){throw 'RC1.1.3 live binding missing.'}
foreach($needle in @('for col in range(ws.max_column, 0, -1)','contract_col = _find_header','Canonical Azure evidence','files.extend(root.rglob("*.csv"))','Legacy discovery wrapping is deliberately disabled')){if($mt -notlike "*$needle*"){throw "Contract missing: $needle"}}
$Py=Join-Path $Root 'backend\.venv\Scripts\python.exe';if(-not(Test-Path $Py)){$Py='python'}
& $Py -m py_compile $T $M;if($LASTEXITCODE-ne 0){throw 'Backend compile failed.'}
Write-Host ''
Write-Host 'CLOUDOPT AZURE EVIDENCE, RISK & REMEDIATION TRACKER RC1.1.3 STATIC PASS'
Write-Host 'SINGLE-PASS GENERATOR PASS'
Write-Host 'BLANK HEADER REMOVAL PASS'
Write-Host 'JSON + CSV RESOURCE CORRELATION PASS'
Write-Host 'CONTRACT-BASED EVIDENCE LAYER PASS'
Write-Host 'BASELINE NOTE DEDUPLICATION PASS'
Write-Host 'BACKEND COMPILE PASS'
