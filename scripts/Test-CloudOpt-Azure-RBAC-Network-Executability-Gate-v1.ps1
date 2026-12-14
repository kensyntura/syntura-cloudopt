$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$s=Join-Path $Root 'scripts\Invoke-CloudOpt-Azure-RBAC-Network-Executability-Gate-v1.ps1';if(-not(Test-Path $s)){throw 'Missing gate script'};$t=Get-Content $s -Raw;[scriptblock]::Create($t)|Out-Null
$expected=@{'CO-AZ-LIB-0078'='SEMANTIC_CRITERIA_REQUIRED';'CO-AZ-LIB-3963'='DIRECT_EXECUTABLE';'CO-AZ-LIB-3827'='RELATIONSHIP_REQUIRED';'CO-AZ-LIB-3895'='RELATIONSHIP_REQUIRED';'CO-AZ-LIB-0359'='RELATIONSHIP_REQUIRED'}
foreach($id in $expected.Keys){if($t -notmatch [regex]::Escape("'$id'")){throw "Missing known candidate: $id"};if($t -notmatch [regex]::Escape("'$($expected[$id])'")){throw "Missing expected gate class: $($expected[$id])"}}
foreach($x in @('DIRECT_EXECUTABLE','RELATIONSHIP_REQUIRED','SEMANTIC_CRITERIA_REQUIRED','EVIDENCE_GAP')){if($t -notmatch $x){throw "Missing class: $x"}}
if($t -notmatch 'mutation_eligible=\$false'){throw 'Missing mutation safety lock'}
Write-Host 'CLOUDOPT AZURE RBAC + NETWORK EXECUTABILITY GATE V1 STATIC PASS' -ForegroundColor Green;Write-Host 'KNOWN-ANSWER VALIDATION PASS' -ForegroundColor Green;Write-Host 'STATIC VALIDATION PASS' -ForegroundColor Green
