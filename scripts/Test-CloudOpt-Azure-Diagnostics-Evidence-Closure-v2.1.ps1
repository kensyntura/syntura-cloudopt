$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$Py=Join-Path $Root 'backend\.venv\Scripts\python.exe';$Engine=Join-Path $Root 'backend\app\azure_production_evidence\engine.py';$Evidence=Join-Path $Root 'backend\data\azure_monitor_diagnostics\latest.json'
foreach($p in @($Engine,$Evidence)){if(-not(Test-Path $p)){throw "Missing: $p"}};& $Py -m py_compile $Engine;if($LASTEXITCODE -ne 0){throw 'Python compile failed'};$e=Get-Content $Engine -Raw
foreach($m in @('Diagnostics Closure v2.1','DIAGNOSTIC_SCOPE_EVIDENCE_INCOMPLETE','DIAGNOSTIC_SETTINGS_NOT_CONFIGURED','DIAGNOSTIC_COVERAGE_EVALUATED')){if($e -notmatch [regex]::Escape($m)){throw "Missing engine marker: $m"}}
if($e -match "sources\['monitor'\]=src\(mon"){throw 'Regression: v2 Monitor source override still present'}
if($e -notmatch "sources\['diagnostics'\]=src\(dia"){throw 'Diagnostics overlay missing'}
$j=Get-Content $Evidence -Raw|ConvertFrom-Json;if($null -eq $j.diagnostics){throw 'Diagnostics evidence missing'}
Write-Host 'CLOUDOPT AZURE DIAGNOSTICS EVIDENCE CLOSURE V2.1 STATIC PASS' -ForegroundColor Green;Write-Host 'MONITOR SOURCE OVERRIDE ABSENT' -ForegroundColor Green;Write-Host 'STATIC VALIDATION PASS' -ForegroundColor Green
