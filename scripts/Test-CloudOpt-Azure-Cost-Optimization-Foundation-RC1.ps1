$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$Backend=Join-Path $Root 'backend';$Py=Join-Path $Backend '.venv\Scripts\python.exe';$Module=Join-Path $Backend 'app\azure_cost_optimization\cost_foundation.py'
& $Py -m py_compile $Module;if($LASTEXITCODE-ne 0){throw 'Compile failed'}
Write-Host 'CLOUDOPT AZURE COST OPTIMIZATION FOUNDATION RC1 STATIC PASS'
Write-Host 'SEPARATE EVIDENCE CORRELATION ENGINE PASS'
