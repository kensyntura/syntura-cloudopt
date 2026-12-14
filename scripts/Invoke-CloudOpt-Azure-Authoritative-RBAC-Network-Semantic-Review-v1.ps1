param([string]$Root='C:\CloudOpt\cloudopt-0.2.0-alpha')
$ErrorActionPreference='Stop'
$matrixPath=Join-Path $Root 'backend\config\azure\authoritative-rbac-network-semantic-review.v1.json'
$inputPath=Join-Path $Root 'backend\data\azure_semantic_applicability_reconciliation\latest.json'
if(-not(Test-Path $matrixPath)){throw "Missing matrix: $matrixPath"};if(-not(Test-Path $inputPath)){throw "Missing reconciliation: $inputPath"}
$m=Get-Content $matrixPath -Raw|ConvertFrom-Json;$s=Get-Content $inputPath -Raw|ConvertFrom-Json
$candidates=@($s.records|Where-Object{$_.disposition -eq 'VALID_FOR_SERVICE' -and $_.reason_code -in @('RBAC_SEMANTIC_CRITERIA_REQUIRED','NETWORK_SEMANTIC_CRITERIA_REQUIRED')})
$reviews=@($candidates|ForEach-Object{
 $concept=if($_.title -match 'Least Privilege'){'Least Privilege'}elseif($_.title -match 'Network Restriction'){'Network Restriction'}elseif($_.reason_code -eq 'RBAC_SEMANTIC_CRITERIA_REQUIRED'){'Least Privilege'}else{'Network Restriction'}
 $rule=@($m.rules|Where-Object{$_.concept -eq $concept -and $_.service_pack -eq $_.service_pack})[0]
 if(-not $rule){$rule=@($m.rules|Where-Object{$_.concept -eq $concept -and $_.service_pack -eq '*'})[0]}
 $decision=if($rule){$rule.decision}else{'CONTEXT_DEPENDENT'}
 [pscustomobject]@{control_id=$_.control_id;service_pack=$_.service_pack;title=$_.title;reason_code=$_.reason_code;concept=$concept;decision=$decision;evidence_surface=if($rule){$rule.evidence_surface}else{'Requires authoritative service-specific review'};source_ids=if($rule){@($rule.source_ids)}else{@()};review_state='PROPOSED';mutation_eligible=$false}
})
$summary=@($reviews|Group-Object decision|Sort-Object Count -Descending|ForEach-Object{[pscustomobject]@{decision=$_.Name;count=$_.Count}})
$outDir=Join-Path $Root 'backend\data\azure_authoritative_rbac_network_semantic_review';New-Item -ItemType Directory -Force -Path $outDir|Out-Null
$out=[ordered]@{schema='cloudopt.azure.authoritative-rbac-network-semantic-review-result.v1';generated_at=(Get-Date).ToString('o');source_assessment_run_id=$s.source_assessment_run_id;input_candidates=$candidates.Count;reviewed=$reviews.Count;summary=$summary;records=$reviews;sources=$m.sources;promotion_gate=[ordered]@{review_state='PROPOSED';mutation_eligible=$false;approved=0};truth_guardrail=$m.truth_guardrail}
$out|ConvertTo-Json -Depth 12|Set-Content (Join-Path $outDir 'latest.json') -Encoding UTF8;$reviews|Export-Csv (Join-Path $outDir 'latest.csv') -NoTypeInformation -Encoding UTF8
Write-Host 'CLOUDOPT AZURE AUTHORITATIVE RBAC + NETWORK SEMANTIC REVIEW V1 COMPLETE' -ForegroundColor Green;Write-Host "Input candidates: $($candidates.Count)";$summary|Format-Table -AutoSize;Write-Output ([pscustomobject]$out)
