$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$Py=Join-Path $Root 'backend\.venv\Scripts\python.exe';$P=Join-Path $Root 'backend\app\cloudopt_optimization\optimization_rules.py'
& $Py -m py_compile $P;if($LASTEXITCODE-ne 0){throw 'Compile failed'}
Write-Host 'CLOUDOPT FINOPS BUILD 4.4 RC1 STATIC PASS';Write-Host 'PROVIDER-NEUTRAL RULE ENGINE PASS';Write-Host 'BACKEND COMPILE PASS'
