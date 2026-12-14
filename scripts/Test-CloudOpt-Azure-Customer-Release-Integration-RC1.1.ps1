$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$Dir=Join-Path $Root 'backend\app\azure_customer_reporting';$R=Get-Content (Join-Path $Dir 'router.py') -Raw
if(!$R.Contains('finalize_and_validate(_out())')){throw 'Final release gate not bound'}
$Py=Join-Path $Root 'backend\.venv\Scripts\python.exe';& $Py -m py_compile (Join-Path $Dir 'router.py') (Join-Path $Dir 'release_integration.py')
if($LASTEXITCODE-ne 0){throw 'Compile failed'}
Write-Host 'CLOUDOPT AZURE CUSTOMER RELEASE INTEGRATION RC1.1 STATIC PASS'
Write-Host 'FINAL REPORT-ARTIFACT VALIDATION BOUND PASS'
Write-Host 'BACKEND COMPILE PASS'
