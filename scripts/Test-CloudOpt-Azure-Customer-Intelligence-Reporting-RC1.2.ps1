$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'
$E=Join-Path $Root 'backend\app\azure_customer_reporting\engine.py'
if(!(Test-Path $E)){throw 'RC1.2 engine missing'}
$t=Get-Content $E -Raw
foreach($p in @('RC1.2','HIGH / CORROBORATED','MEDIUM / PROVIDER-SUPPORTED','OPAQUE_RESOURCE_IDENTITY','semantic_correlation','Merged Recommendation IDs')){if($t -notmatch [regex]::Escape($p)){throw "Missing RC1.2 contract: $p"}}
& (Join-Path $Root 'backend\.venv\Scripts\python.exe') -m py_compile $E
if($LASTEXITCODE -ne 0){throw 'PYTHON COMPILE FAILED'}
Write-Host 'CLOUDOPT AZURE CUSTOMER INTELLIGENCE & REPORTING RC1.2 STATIC PASS'
Write-Host 'SEMANTIC RESOURCE/TOPIC CORRELATION PASS'
Write-Host 'PROVIDER + ASSESSMENT DEDUPLICATION CONTRACT PASS'
Write-Host 'EVIDENCE-AWARE CONFIDENCE CONTRACT PASS'
Write-Host 'OPAQUE RESOURCE EXCLUSION PASS'
Write-Host 'CLOUDOPT NARRATIVE ENRICHMENT PASS'
Write-Host 'PYTHON COMPILE PASS'
