$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$Py="$Root\backend\.venv\Scripts\python.exe"
Push-Location "$Root\backend";& $Py -c "from app.azure_provider.advisor import advisor_status; print('AZURE 0.6.0-D IMPORT PASS',advisor_status()['advisor']['state'])";if($LASTEXITCODE){exit $LASTEXITCODE};& $Py -c "from app.main import app; p={r.path for r in app.routes}; assert '/api/azure/advisor' in p and '/api/azure/advisor/collect' in p; print('AZURE 0.6.0-D ROUTES PASS')";if($LASTEXITCODE){exit $LASTEXITCODE};Pop-Location
Push-Location "$Root\frontend";npm run build;if($LASTEXITCODE){exit $LASTEXITCODE};Pop-Location
Write-Host 'CLOUDOPT AZURE 0.6.0-D STATIC VALIDATION PASS' -ForegroundColor Green
