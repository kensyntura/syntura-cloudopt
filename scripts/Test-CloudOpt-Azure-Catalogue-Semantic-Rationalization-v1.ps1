$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'
$s=Join-Path $Root 'scripts\Invoke-CloudOpt-Azure-Catalogue-Semantic-Rationalization-v1.ps1'
if(-not(Test-Path $s)){throw "Missing rationalization script: $s"}
$t=Get-Content $s -Raw
[scriptblock]::Create($t)|Out-Null
# Validate only classes implemented by the v1 executable. ADVISORY and UNSUPPORTED are reserved output taxonomy values, not required execution branches in v1.
$implemented=@('AUTOMATED','CUSTOMER_ATTESTATION','PROPOSED_NOT_APPLICABLE','REQUIRES_AUTHORITATIVE_DEFINITION','REQUIRES_RESOURCE_RELATIONSHIP')
foreach($x in $implemented){if($t -notmatch [regex]::Escape($x)){throw "Missing implemented class: $x"}}
foreach($x in @('simulation','promotion_manifest','truth_quality_simulation','mutation_eligible_default','No PASS, FAIL, applicability, registry, evaluator, or denominator mutation')){if($t -notmatch [regex]::Escape($x)){throw "Missing safety/reporting feature: $x"}}
# Ensure proposed N/A cannot be mutation eligible in the rationalizer.
if($t -notmatch [regex]::Escape("review_state='PROPOSED'")){throw 'Missing PROPOSED review state'}
if($t -notmatch 'mutation_eligible=\$false'){throw 'Missing mutation safety lock'}
Write-Host 'CLOUDOPT AZURE CATALOGUE SEMANTIC RATIONALIZATION V1 STATIC PASS' -ForegroundColor Green
Write-Host 'IMPLEMENTED-CLASS VALIDATION PASS' -ForegroundColor Green
Write-Host 'SAFETY AND SIMULATION VALIDATION PASS' -ForegroundColor Green
Write-Host 'STATIC VALIDATION PASS' -ForegroundColor Green
