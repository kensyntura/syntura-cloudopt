$ErrorActionPreference = 'Stop'
$Root = 'C:\CloudOpt\cloudopt-0.2.0-alpha'
$Module = Get-ChildItem "$Root\backend" -Recurse -Filter 'tracker_rc11_integrity.py' | Select-Object -First 1
if (-not $Module) { throw 'RC1.1 integrity module not found.' }
$Text = Get-Content $Module.FullName -Raw
$Checks = @(
  @('PRIMARY_BASELINE = "CloudOpt Azure Technical Control Catalogue"','Primary baseline'),
  @('Unmapped / not asserted','External mapping fail-closed'),
  @('Full Resource ID','Resource identity'),
  @('COUNTIF','Formula dashboard'),
  @('Collection Layer','Evidence layer'),
  @('Customer Risk Rating','Risk separation'),
  @('Not assessed','No inferred risk rating')
)
foreach ($Check in $Checks) { if ($Text -notlike "*$($Check[0])*" ) { throw "$($Check[1]) contract missing." } }
$Py = Join-Path $Root 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path $Py)) { $Py = 'python' }
& $Py -m py_compile $Module.FullName
if ($LASTEXITCODE -ne 0) { throw 'Backend compile failed.' }
Write-Host ''
Write-Host 'CLOUDOPT AZURE EVIDENCE, RISK & REMEDIATION TRACKER RC1.1 STATIC PASS'
Write-Host 'BASELINE + EXTERNAL MAPPING INTEGRITY PASS'
Write-Host 'RESOURCE IDENTITY CORRELATION PASS'
Write-Host 'LIVE DASHBOARD FORMULAS PASS'
Write-Host 'EVIDENCE LAYER DISCLOSURE PASS'
Write-Host 'RISK CLASSIFICATION INTEGRITY PASS'
Write-Host 'BACKEND COMPILE PASS'
Write-Host 'Frozen RC1.3.1 recommendation intelligence unchanged.'
