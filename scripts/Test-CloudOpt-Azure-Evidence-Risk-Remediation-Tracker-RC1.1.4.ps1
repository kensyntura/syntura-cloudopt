$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$T=Join-Path $Root 'backend\app\azure_customer_reporting\tracker.py';$x=Get-Content $T -Raw
if($x -like '*_cloudopt_tracker_rc11_apply_patch(globals())*'){throw 'Legacy RC1.1 wrapper still active.'}
$hits=([regex]::Matches($x,'_cloudopt_upgrade_tracker_rc114\(xlsx, out\.parent\)')).Count;if($hits-ne 1){throw "Expected exactly one terminal RC1.1.4 processor; found $hits."}
$Py=Join-Path $Root 'backend\.venv\Scripts\python.exe';if(-not(Test-Path $Py)){$Py='python'};& $Py -m py_compile $T (Join-Path $Root 'backend\app\azure_customer_reporting\tracker_rc114_integrity.py');if($LASTEXITCODE-ne 0){throw 'Backend compile failed.'}
Write-Host '';Write-Host 'CLOUDOPT AZURE EVIDENCE, RISK & REMEDIATION TRACKER RC1.1.4 STATIC PASS';Write-Host 'LEGACY DOUBLE-PROCESSING REMOVED PASS';Write-Host 'EXACTLY ONE TERMINAL PROCESSOR PASS';Write-Host 'BACKEND COMPILE PASS'
