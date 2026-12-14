$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$Py=Join-Path $Root 'backend\.venv\Scripts\python.exe';$Engine=Join-Path $Root 'backend\app\azure_production_evidence\engine.py';$Evidence=Join-Path $Root 'backend\data\azure_backup_diagnostics_closure\latest.json'
foreach($p in @($Engine,$Evidence)){if(-not(Test-Path $p)){throw "Missing: $p"}};& $Py -m py_compile $Engine;if($LASTEXITCODE -ne 0){throw 'Python compile failed'};$e=Get-Content $Engine -Raw
foreach($m in @('Backup Closure v2','BACKUP_V2','BACKUP_SCOPE_EVIDENCE_INCOMPLETE','BACKUP_PROTECTION_NOT_CONFIGURED','BACKUP_COVERAGE_EVALUATED')){if($e -notmatch [regex]::Escape($m)){throw "Missing engine marker: $m"}}
if($e -match "sources\['monitor'\]=src\(mon"){throw 'Regression: Monitor override returned'}
$j=Get-Content $Evidence -Raw|ConvertFrom-Json
Write-Host 'CLOUDOPT AZURE BACKUP EVIDENCE CLOSURE V2 STATIC PASS' -ForegroundColor Green;Write-Host 'MONITOR SOURCE OVERRIDE ABSENT' -ForegroundColor Green;Write-Host 'STATIC VALIDATION PASS' -ForegroundColor Green
