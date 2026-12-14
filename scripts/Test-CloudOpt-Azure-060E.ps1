$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$Py="$Root\backend\.venv\Scripts\python.exe"
Push-Location "$Root\backend";& $Py -c "from app.azure_provider.defender import defender_status; print('AZURE 0.6.0-E IMPORT PASS',defender_status()['defender']['state'])";if($LASTEXITCODE){exit $LASTEXITCODE};& $Py -c "from app.main import app; p={r.path for r in app.routes}; assert '/api/azure/defender' in p and '/api/azure/defender/collect' in p; print('AZURE 0.6.0-E ROUTES PASS')";if($LASTEXITCODE){exit $LASTEXITCODE};Pop-Location
Push-Location "$Root\frontend";npm run build;if($LASTEXITCODE){exit $LASTEXITCODE};Pop-Location
Write-Host 'CLOUDOPT AZURE 0.6.0-E STATIC VALIDATION PASS' -ForegroundColor Green
