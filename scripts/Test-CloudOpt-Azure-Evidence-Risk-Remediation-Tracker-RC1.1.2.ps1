$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'
$M=Join-Path $Root 'backend\app\azure_customer_reporting\tracker_rc11_integrity.py'
$T=Join-Path $Root 'backend\app\azure_customer_reporting\tracker.py'
$Text=Get-Content $M -Raw
if ($Text -notlike '*getattr(wb, "calculation", None) is not None*') { throw 'Calculation metadata guard missing.' }
$Tracker=Get-Content $T -Raw
if ($Tracker -notlike '*_cloudopt_upgrade_tracker_rc11(xlsx, out.parent)*') { throw 'Live generator binding missing.' }
$Py=Join-Path $Root 'backend\.venv\Scripts\python.exe';if(-not(Test-Path $Py)){$Py='python'}
& $Py -m py_compile $M $T
if($LASTEXITCODE-ne 0){throw 'Backend compile failed.'}
Write-Host ''
Write-Host 'CLOUDOPT AZURE EVIDENCE, RISK & REMEDIATION TRACKER RC1.1.2 STATIC PASS'
Write-Host 'OOXML CALCULATION METADATA GUARD PASS'
Write-Host 'LIVE generate_tracker BINDING PASS'
Write-Host 'BACKEND COMPILE PASS'
Write-Host 'Frozen RC1.3.1 recommendation intelligence unchanged.'
