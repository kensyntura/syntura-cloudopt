$ErrorActionPreference="Stop";$Root="C:\CloudOpt\cloudopt-0.2.0-alpha";$Backend=Join-Path $Root "backend";$Py=Join-Path $Backend ".venv\Scripts\python.exe"
Push-Location $Backend
try{
& $Py -m py_compile .\app\azure_provider\live_dynamic_pipeline.py .\app\azure_provider\live_dynamic_pipeline_router.py;if($LASTEXITCODE){throw "Pipeline compilation failed"}
& $Py -c "from app.main import app; assert '/api/azure/live-dynamic-pipeline/run' in {r.path for r in app.routes}; print('CLOUDOPT AZURE LIVE DYNAMIC PIPELINE ROUTE PASS')";if($LASTEXITCODE){throw "Route validation failed"}
& $Py -c "from app.azure_provider.live_dynamic_pipeline import SUPPLEMENTARY_DEPENDENCIES; assert set(SUPPLEMENTARY_DEPENDENCIES)=={'FULL','FINAL','COST','WORKLOADS'}; print('CLOUDOPT AZURE LIVE DYNAMIC PIPELINE TRUTH CONTRACT PASS')";if($LASTEXITCODE){throw "Truth contract validation failed"}
}finally{Pop-Location}
Write-Host "CLOUDOPT AZURE LIVE DYNAMIC PIPELINE RC1 VALIDATION PASS" -ForegroundColor Green
