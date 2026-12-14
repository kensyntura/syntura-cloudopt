$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$Py=Join-Path $Root 'backend\.venv\Scripts\python.exe';$P=Join-Path $Root 'backend\app\azure_cost_optimization\collect_live.py'
& $Py -m py_compile $P;if($LASTEXITCODE-ne 0){throw 'Compile failed'}
& $Py -c "import shutil; p=shutil.which('az.cmd') or shutil.which('az.exe') or shutil.which('az'); print('AZURE CLI EXECUTABLE:',p); assert p, 'Azure CLI missing from Python PATH'"
if($LASTEXITCODE-ne 0){throw 'Azure CLI not resolvable from backend Python process'}
Write-Host 'CLOUDOPT AZURE LIVE EVIDENCE COLLECTION RC1.1 STATIC PASS';Write-Host 'AZURE CLI PROCESS RESOLUTION PASS'
