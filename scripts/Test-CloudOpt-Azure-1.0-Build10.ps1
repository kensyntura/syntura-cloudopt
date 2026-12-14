$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'; $Backend=Join-Path $Root 'backend'; $Py=Join-Path $Backend '.venv\Scripts\python.exe'
Push-Location $Backend
try {
  & $Py -m app.cloudopt_assessment_runs.self_test
  if($LASTEXITCODE){throw 'Build 10 self test failed'}
  $Json=& $Py -c "import json; from app.cloudopt_assessment_runs import build_manifest; print(json.dumps(build_manifest(persist=True)))"
  if($LASTEXITCODE){throw 'Build 10 assessment run failed'}
  $Run=$Json|ConvertFrom-Json
  if(-not $Run.reconciled){throw 'Build 10 run reconciliation failed'}
  if($Run.orchestration.stage_count -ne 10){throw 'Build 10 orchestration contract failed'}
  if(-not $Run.catalogue.dynamic -or -not $Run.frameworks.dynamic -or -not $Run.assessment.dynamic){throw 'Build 10 dynamic scope contract failed'}
  Write-Host "CLOUDOPT AZURE BUILD 10 RUN CONTRACT PASS $($Run.run_id) $($Run.state)" -ForegroundColor Green
} finally { Pop-Location }
Write-Host 'CLOUDOPT AZURE 1.0 BUILD 10 VALIDATION PASS' -ForegroundColor Green
