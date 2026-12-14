$ErrorActionPreference = 'Stop'
$Root = 'C:\CloudOpt\cloudopt-0.2.0-alpha'
$Path = Join-Path $Root 'backend\config\azure\customer-evidence-semantic-consolidation.v1.json'
if (-not (Test-Path $Path)) { throw "Missing consolidation file: $Path" }
$c = Get-Content $Path -Raw | ConvertFrom-Json
if ($c.schema -ne 'cloudopt.azure.customer-evidence-semantic-consolidation.v1') { throw 'Unexpected schema' }
$conceptNames = @($c.concepts.PSObject.Properties.Name)
foreach ($n in @('WORKLOAD_RTO_RPO','WORKLOAD_LOAD_TEST','SEMANTIC_NOT_APPLICABLE')) {
    if ($conceptNames -notcontains $n) { throw "Missing concept: $n" }
}
if (@($c.workload_service_packs).Count -ne 7) { throw 'Expected 7 workload service packs' }
if (@($c.non_workload_service_packs).Count -ne 10) { throw 'Expected 10 non-workload service packs' }
if ($c.mapping_policy.assessment_mutation -ne 'NONE') { throw 'Consolidation must not mutate assessment outcomes' }
if (-not $c.truth_guardrail) { throw 'Missing truth guardrail' }
Write-Host 'CLOUDOPT AZURE CUSTOMER EVIDENCE SEMANTIC CONSOLIDATION V1 STATIC PASS' -ForegroundColor Green
Write-Host 'STATIC VALIDATION PASS' -ForegroundColor Green
