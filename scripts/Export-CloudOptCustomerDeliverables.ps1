param([string]$OutputRoot='C:\CloudOpt\reports')
$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'
& "$Root\backend\.venv\Scripts\python.exe" "$Root\scripts\Export-CloudOptCustomerDeliverables.py" --output "$OutputRoot"
if($LASTEXITCODE-ne0){throw 'Customer deliverable export failed'}
