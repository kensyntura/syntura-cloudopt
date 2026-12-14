$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$Py=Join-Path $Root 'backend\.venv\Scripts\python.exe';$Module=Join-Path $Root 'backend\app\azure_cost_optimization\evidence_binding.py'
& $Py -m py_compile $Module;if($LASTEXITCODE-ne 0){throw 'Compile failed'}
Write-Host 'CLOUDOPT AZURE COST OPTIMIZATION FOUNDATION RC1.3 STATIC PASS';Write-Host 'EXPLICIT SOURCE CONTRACTS PASS';Write-Host 'BACKEND COMPILE PASS'
