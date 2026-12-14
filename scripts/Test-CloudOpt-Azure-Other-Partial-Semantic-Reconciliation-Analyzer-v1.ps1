$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'
$s=Join-Path $Root 'scripts\Invoke-CloudOpt-Azure-Other-Partial-Semantic-Reconciliation-Analyzer-v1.ps1'
if(-not(Test-Path $s)){throw "Missing analyzer: $s"}
$txt=Get-Content $s -Raw
[scriptblock]::Create($txt)|Out-Null
foreach($x in @('NATIVE_EVIDENCE_GAP','SEMANTIC_CRITERIA_REQUIRED','CUSTOMER_EVIDENCE','GENERATED_SEMANTIC','ADVISORY','NOT_AUTOMATABLE','POTENTIAL_NOT_APPLICABLE','EVALUATOR_GAP','REVIEW_REQUIRED')){if($txt -notmatch [regex]::Escape($x)){throw "Missing classification: $x"}}
if($txt -notmatch 'Analyzer only'){throw 'Missing analyzer-only truth guardrail'}
Write-Host 'CLOUDOPT AZURE OTHER_PARTIAL SEMANTIC RECONCILIATION ANALYZER V1 STATIC PASS' -ForegroundColor Green
Write-Host 'STATIC VALIDATION PASS' -ForegroundColor Green
