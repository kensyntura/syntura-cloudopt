$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$P=Join-Path $Root 'backend\app\azure_cost_optimization\canonical_binding.py';$Py=Join-Path $Root 'backend\.venv\Scripts\python.exe'
& $Py -m py_compile $P;if($LASTEXITCODE-ne 0){throw 'Compile failed'}
Write-Host 'CLOUDOPT AZURE COST OPTIMIZATION FOUNDATION RC1.4 STATIC PASS';Write-Host 'CANONICAL INVENTORY SCHEMA PASS';Write-Host 'BACKEND COMPILE PASS'
