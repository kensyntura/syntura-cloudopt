$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$m=Join-Path $Root 'backend\config\azure\authoritative-rbac-network-semantic-review.v1.json';$s=Join-Path $Root 'scripts\Invoke-CloudOpt-Azure-Authoritative-RBAC-Network-Semantic-Review-v1.ps1'
if(-not(Test-Path $m)){throw 'Missing semantic matrix'};if(-not(Test-Path $s)){throw 'Missing review script'}
$j=Get-Content $m -Raw|ConvertFrom-Json;if($j.assessment_mutation -ne 'NONE'){throw 'Assessment mutation must be NONE'}
foreach($x in @('SUPPORTED','NOT_SUPPORTED','CONTEXT_DEPENDENT')){if(-not(@($j.rules|Where-Object decision -eq $x).Count)){throw "Missing decision class: $x"}}
[scriptblock]::Create((Get-Content $s -Raw))|Out-Null
Write-Host 'CLOUDOPT AZURE AUTHORITATIVE RBAC + NETWORK SEMANTIC REVIEW V1 STATIC PASS' -ForegroundColor Green;Write-Host 'STATIC VALIDATION PASS' -ForegroundColor Green
