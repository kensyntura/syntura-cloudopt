$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'
$Dir=Join-Path $Root 'backend\app\azure_customer_reporting'
$Text=Get-Content (Join-Path $Dir 'router.py') -Raw
if(!$Text.Contains('finalize_customer_language(_out());finalize_pdf_language(_out());return')){throw 'PDF finalizer not bound after customer-language finalizer.'}
$Py=Join-Path $Root 'backend\.venv\Scripts\python.exe'
& $Py -m py_compile (Join-Path $Dir 'router.py') (Join-Path $Dir 'pdf_language_fix.py')
if($LASTEXITCODE-ne 0){throw 'Compile failed'}
Write-Host 'CLOUDOPT AZURE CUSTOMER RECOMMENDATION LANGUAGE RC1.1 STATIC PASS'
Write-Host 'PDF FINALIZATION ORDER PASS'
Write-Host 'BACKEND COMPILE PASS'
