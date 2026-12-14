$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'
$Py="$Root\backend\.venv\Scripts\python.exe"
Push-Location "$Root\backend"
& $Py -m py_compile app\cloudopt_core\*.py
if($LASTEXITCODE){exit $LASTEXITCODE}
& $Py -m app.cloudopt_core.self_test
if($LASTEXITCODE){exit $LASTEXITCODE}
& $Py -c "from app.main import app; p={r.path for r in app.routes}; assert '/api/core/contracts' in p and '/api/core/coverage' in p; print('CLOUDOPT CORE ROUTES PASS')"
if($LASTEXITCODE){exit $LASTEXITCODE}
Pop-Location
Write-Host 'CLOUDOPT CORE BUILD 1 VALIDATION PASS' -ForegroundColor Green
