$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'
$Target=Join-Path $Root 'backend\app\azure_cost_optimization\cost_foundation.py'
$Text=Get-Content -LiteralPath $Target -Raw
if(-not $Text.Contains('f not in sources[kind]:sources[kind].append(f)')){throw 'Source category index fix missing'}
if($Text.Contains('f not in sources[k]:sources[k].append(f)')){throw 'Old NameError remains'}
& (Join-Path $Root 'backend\.venv\Scripts\python.exe') -m py_compile $Target
if($LASTEXITCODE -ne 0){throw 'Compile failed'}
Write-Host 'CLOUDOPT AZURE COST OPTIMIZATION FOUNDATION RC1.2 STATIC PASS'
Write-Host 'LITERAL SOURCE INDEX CONTRACT PASS'
Write-Host 'BACKEND COMPILE PASS'
