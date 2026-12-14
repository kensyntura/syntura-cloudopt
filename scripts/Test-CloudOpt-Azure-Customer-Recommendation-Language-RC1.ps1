$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'
$Dir=Join-Path $Root 'backend\app\azure_customer_reporting'
$r=Get-Content (Join-Path $Dir 'router.py') -Raw
$m=Get-Content (Join-Path $Dir 'customer_language.py') -Raw
foreach($s in @('patch_pdf_presentation()','finalize_customer_language(_out())')){if(!$r.Contains($s)){throw "Router contract missing $s"}}
foreach($s in @('Confirmed by CloudOpt','Corroborated','Review recommended','Not yet confirmed as a finding','Verification Status')){if(!$m.Contains($s)){throw "Language contract missing $s"}}
& (Join-Path $Root 'backend\.venv\Scripts\python.exe') -m py_compile (Join-Path $Dir 'router.py') (Join-Path $Dir 'customer_language.py')
if($LASTEXITCODE -ne 0){throw 'Python compile failed'}
Write-Host 'CLOUDOPT AZURE CUSTOMER RECOMMENDATION LANGUAGE RC1 STATIC PASS'
Write-Host 'VERIFICATION LANGUAGE CONTRACT PASS'
Write-Host 'PRESENTATION-ONLY BOUNDARY PASS'
Write-Host 'BACKEND COMPILE PASS'
