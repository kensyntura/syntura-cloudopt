param([string]$OutputRoot='C:\CloudOpt\reports')
$ErrorActionPreference='Stop';$R='C:\CloudOpt\cloudopt-0.2.0-alpha';& "$R\backend\.venv\Scripts\python.exe" "$R\scripts\Export-CloudOpt-Reporting2.py" --output $OutputRoot;if($LASTEXITCODE-ne0){throw 'Reporting 2.0 export failed'}
