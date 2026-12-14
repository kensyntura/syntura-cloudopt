$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'
$s=Join-Path $Root 'scripts\Invoke-CloudOpt-Azure-Semantic-Applicability-Reconciliation-v1.ps1'
if(-not(Test-Path $s)){throw "Missing reconciler: $s"}
$t=Get-Content $s -Raw
[scriptblock]::Create($t)|Out-Null
foreach($x in @('VALID_FOR_SERVICE','INVALID_FOR_SERVICE','REQUIRES_AUTHORITATIVE_DEFINITION','REQUIRES_RESOURCE_RELATIONSHIP','REQUIRES_CUSTOMER_CONTEXT')){if($t -notmatch [regex]::Escape($x)){throw "Missing disposition: $x"}}
foreach($x in @("review_state='PROPOSED'","mutation_eligible=`$false",'cannot change assessment outcomes or the denominator')){if($t -notmatch [regex]::Escape($x)){throw "Missing safety gate: $x"}}
Write-Host 'CLOUDOPT AZURE SEMANTIC APPLICABILITY RECONCILIATION V1 STATIC PASS' -ForegroundColor Green
Write-Host 'STATIC VALIDATION PASS' -ForegroundColor Green
