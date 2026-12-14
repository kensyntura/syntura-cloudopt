$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$P=Join-Path $Root 'backend\app\azure_cost_optimization\cost_query_fix.py';$Text=Get-Content $P -Raw
if(!$Text.Contains("'grouping':[{'type':'Dimension','name':'ResourceId'}]")){throw 'Corrected grouping contract missing'}
if($Text.Contains("'name':'Currency'}]")){throw 'Unsupported Currency grouping remains'}
& (Join-Path $Root 'backend\.venv\Scripts\python.exe') -m py_compile $P
if($LASTEXITCODE-ne 0){throw 'Compile failed'}
Write-Host 'CLOUDOPT AZURE COST QUERY FIX RC1.2 STATIC PASS';Write-Host 'CURRENCY GROUPING REMOVED PASS';Write-Host 'BACKEND COMPILE PASS'
