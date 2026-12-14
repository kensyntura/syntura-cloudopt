$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$Py=Join-Path $Root 'backend\.venv\Scripts\python.exe';$Engine=Join-Path $Root 'backend\app\azure_production_evidence\engine.py'
if(-not(Test-Path $Engine)){throw "Missing: $Engine"};& $Py -m py_compile $Engine;if($LASTEXITCODE -ne 0){throw 'Python compile failed'};$e=Get-Content $Engine -Raw
foreach($m in @('Customer Evidence Attestation v2','CUSTOMER_ATTESTATION_INCOMPLETE_OR_UNAPPROVED','CUSTOMER_ATTESTATION_CONFLICT','CUSTOMER_ATTESTATION_APPROVED','CUSTOMER_ATTESTATION_NEGATIVE_APPROVED')){if($e -notmatch [regex]::Escape($m)){throw "Missing marker: $m"}}
if($e -match "sources\['monitor'\]=src\(mon"){throw 'Regression: Monitor override returned'}
Write-Host 'CLOUDOPT AZURE CUSTOMER EVIDENCE + ATTESTATION CLOSURE V2 STATIC PASS' -ForegroundColor Green;Write-Host 'STATIC VALIDATION PASS' -ForegroundColor Green
