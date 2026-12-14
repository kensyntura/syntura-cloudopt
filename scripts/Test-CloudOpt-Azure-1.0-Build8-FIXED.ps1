$ErrorActionPreference = "Stop"
$Root = "C:\CloudOpt\cloudopt-0.2.0-alpha"
$Backend = Join-Path $Root "backend"
$Py = Join-Path $Backend ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { throw "CloudOpt Python runtime was not found: $Py" }
Push-Location $Backend
try {
    & $Py -m app.cloudopt_product_acceptance.self_test
    if ($LASTEXITCODE) { throw "Build 8 FIXED self-test failed" }
    & $Py -c "from app.main import app; p={r.path for r in app.routes}; assert '/api/product/acceptance/azure' in p; assert '/api/product/acceptance/azure/run' in p; print('CLOUDOPT AZURE BUILD 8 FIXED ROUTES PASS')"
    if ($LASTEXITCODE) { throw "Build 8 FIXED route validation failed" }
    $Raw = & $Py -c "from app.cloudopt_product_acceptance.engine import run_acceptance; import json; print(json.dumps(run_acceptance()))"
    $D = $Raw | ConvertFrom-Json
    if ($D.state -ne "PASS") { throw "Build 8 state is not PASS" }
    if (-not $D.reconciled) { throw "Build 8 result is not reconciled" }
    if ($D.technical.catalogue -ne 4144) { throw "Technical catalogue is not 4144" }
    if (($D.technical.resolved + $D.technical.partial) -ne $D.technical.applicable) { throw "Technical results do not reconcile" }
    if ($D.customer_intelligence.items -ne $D.technical.applicable) { throw "Customer intelligence items do not reconcile to applicable controls" }
    if ($D.reporting.evidence_coverage -ne "AVAILABLE") { throw "Evidence and Coverage report must be AVAILABLE" }
    if ($D.reporting.executive_assessment -notin @("AVAILABLE", "AVAILABLE_WITH_LIMITATIONS")) { throw "Executive report is not available" }
    [pscustomobject]@{
        release = $D.release; state = $D.state; readiness = $D.assessment_readiness
        catalogue = $D.technical.catalogue; applicable = $D.technical.applicable
        resolved = $D.technical.resolved; partial = $D.technical.partial
        intelligence_items = $D.customer_intelligence.items
        confirmed_findings = $D.customer_intelligence.confirmed_findings
        verification_queue = $D.customer_intelligence.verification_queue
        assurance = $D.customer_intelligence.assurance
        executive_report = $D.reporting.executive_assessment
        evidence_report = $D.reporting.evidence_coverage
        reconciled = $D.reconciled
    } | Format-List
    Write-Host "CLOUDOPT AZURE 1.0 BUILD 8 FIXED VALIDATION PASS" -ForegroundColor Green
}
finally { Pop-Location }
