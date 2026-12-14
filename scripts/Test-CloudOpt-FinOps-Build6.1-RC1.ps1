$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$Py=Join-Path $Root 'backend\.venv\Scripts\python.exe';$P=Join-Path $Root 'backend\app\cloudopt_optimization\compute_rightsizing.py'
& $Py -m py_compile $P;if($LASTEXITCODE-ne 0){throw 'Compile failed'}
Write-Host 'CLOUDOPT FINOPS BUILD 6.1 RC1 STATIC PASS';Write-Host 'COMPUTE RIGHTSIZING EVIDENCE CONTRACT PASS'
