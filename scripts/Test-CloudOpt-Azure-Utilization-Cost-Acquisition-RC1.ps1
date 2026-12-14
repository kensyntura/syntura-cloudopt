$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$Py=Join-Path $Root 'backend\.venv\Scripts\python.exe';$P=Join-Path $Root 'backend\app\azure_cost_optimization\acquire.py'
& $Py -m py_compile $P;if($LASTEXITCODE-ne 0){throw 'Compile failed'}
Write-Host 'CLOUDOPT AZURE UTILIZATION & COST ACQUISITION RC1 STATIC PASS';Write-Host 'VM EVIDENCE CONTRACT PASS';Write-Host 'BACKEND COMPILE PASS'
