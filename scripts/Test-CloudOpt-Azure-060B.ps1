$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'
$Python="$Root\backend\.venv\Scripts\python.exe"
Push-Location "$Root\backend"
& $Python -c "from app.azure_provider.collector import status; s=status(); print('AZURE 0.6.0-B IMPORT PASS',s['state'])"
if($LASTEXITCODE){exit $LASTEXITCODE}
& $Python -c "from app.main import app; paths={r.path for r in app.routes}; assert '/api/azure/inventory' in paths and '/api/azure/inventory/collect' in paths; print('AZURE 0.6.0-B ROUTES PASS')"
if($LASTEXITCODE){exit $LASTEXITCODE}
Pop-Location
Push-Location "$Root\frontend"
npm run build
if($LASTEXITCODE){exit $LASTEXITCODE}
Pop-Location
Write-Host 'CLOUDOPT AZURE 0.6.0-B STATIC VALIDATION PASS' -ForegroundColor Green
