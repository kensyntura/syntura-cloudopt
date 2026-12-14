$ErrorActionPreference = "Stop"
$Root = "C:\CloudOpt\cloudopt-0.2.0-alpha"
$Backend = Join-Path $Root "backend"
$Py = Join-Path $Backend ".venv\Scripts\python.exe"
Push-Location $Backend
try {
  & $Py -m py_compile .\app\azure_provider\dynamic_assessment_bridge.py .\app\azure_provider\dynamic_assessment_router.py
  if ($LASTEXITCODE) { throw "Dynamic assessment bridge compilation failed" }
  & $Py -c "from app.main import app; p={r.path for r in app.routes}; assert '/api/azure/dynamic-assessment/run' in p; print('CLOUDOPT AZURE DYNAMIC ASSESSMENT BRIDGE ROUTE PASS')"
  if ($LASTEXITCODE) { throw "Dynamic assessment bridge route validation failed" }
  & $Py -c "import inspect; from app.azure_provider.dynamic_assessment_bridge import run_dynamic_live_assessment; from app.azure_universal_binding.engine import run_assessment; from app.cloudopt_integrity_gate.engine import run_gate; from app.cloudopt_assessment_runs.engine import build_manifest; assert callable(run_assessment) and callable(run_gate) and callable(build_manifest); print('CLOUDOPT AZURE DYNAMIC ASSESSMENT BRIDGE CONTRACT PASS')"
  if ($LASTEXITCODE) { throw "Dynamic assessment bridge contract validation failed" }
} finally { Pop-Location }
Write-Host "CLOUDOPT AZURE DYNAMIC ASSESSMENT BRIDGE RC1 VALIDATION PASS" -ForegroundColor Green
