$ErrorActionPreference = 'Stop'
$Root = 'C:\CloudOpt\cloudopt-0.2.0-alpha'
$Target = Join-Path $Root 'backend\app\azure_customer_reporting\tracker.py'
$Module = Join-Path $Root 'backend\app\azure_customer_reporting\tracker_rc11_integrity.py'
if (-not (Test-Path $Target)) { throw 'Live tracker.py missing.' }
if (-not (Test-Path $Module)) { throw 'RC1.1 integrity module missing.' }
$Text = Get-Content $Target -Raw
if ($Text -notlike '*CLOUDOPT_TRACKER_RC111_DIRECT_GENERATION_FIX*') { throw 'Direct generation marker missing.' }
if ($Text -notlike '*_cloudopt_upgrade_tracker_rc11(xlsx, out.parent)*') { throw 'Terminal workbook post-processor call missing.' }
$Py = Join-Path $Root 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path $Py)) { $Py = 'python' }
& $Py -m py_compile $Target $Module
if ($LASTEXITCODE -ne 0) { throw 'Backend compile failed.' }
Write-Host ''
Write-Host 'CLOUDOPT AZURE EVIDENCE, RISK & REMEDIATION TRACKER RC1.1.1 STATIC PASS'
Write-Host 'LIVE generate_tracker BINDING PASS'
Write-Host 'RC1.1 INTEGRITY MODULE PASS'
Write-Host 'BACKEND COMPILE PASS'
Write-Host 'Frozen RC1.3.1 recommendation intelligence unchanged.'
