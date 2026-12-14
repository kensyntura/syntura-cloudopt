param([string]$Root='C:\CloudOpt\cloudopt-0.2.0-alpha')
$ErrorActionPreference='Stop'
$matrixPath=Join-Path $Root 'backend\config\azure\authoritative-rbac-network-semantic-review.v1.json'
$inputPath=Join-Path $Root 'backend\data\azure_semantic_applicability_reconciliation\latest.json'
if(-not(Test-Path $matrixPath)){throw "Missing matrix: $matrixPath"}
if(-not(Test-Path $inputPath)){throw "Missing reconciliation: $inputPath"}
$m=Get-Content $matrixPath -Raw|ConvertFrom-Json
$s=Get-Content $inputPath -Raw|ConvertFrom-Json
$candidates=@($s.records|Where-Object{$_.disposition -eq 'VALID_FOR_SERVICE' -and $_.reason_code -in @('RBAC_SEMANTIC_CRITERIA_REQUIRED','NETWORK_SEMANTIC_CRITERIA_REQUIRED')})
$reviews=@($candidates|ForEach-Object{
 $candidate=$_
 $candidateServicePack=[string]$candidate.service_pack
 $concept=if($candidate.title -match 'Least Privilege'){'Least Privilege'}elseif($candidate.title -match 'Network Restriction'){'Network Restriction'}elseif($candidate.reason_code -eq 'RBAC_SEMANTIC_CRITERIA_REQUIRED'){'Least Privilege'}else{'Network Restriction'}
 $exact=@($m.rules|Where-Object{$_.concept -eq $concept -and $_.service_pack -eq $candidateServicePack})
 $fallback=@($m.rules|Where-Object{$_.concept -eq $concept -and $_.service_pack -eq '*'})
 $rule=if($exact.Count -gt 0){$exact[0]}elseif($fallback.Count -gt 0){$fallback[0]}else{$null}
 $decision=if($rule){$rule.decision}else{'CONTEXT_DEPENDENT'}
 [pscustomobject]@{control_id=$candidate.control_id;service_pack=$candidateServicePack;title=$candidate.title;reason_code=$candidate.reason_code;concept=$concept;decision=$decision;evidence_surface=if($rule){$rule.evidence_surface}else{'Requires authoritative service-specific review'};source_ids=if($rule){@($rule.source_ids)}else{@()};matched_rule_service_pack=if($rule){$rule.service_pack}else{$null};match_type=if($exact.Count -gt 0){'EXACT'}elseif($fallback.Count -gt 0){'FALLBACK'}else{'NONE'};review_state='PROPOSED';mutation_eligible=$false}
})
$summary=@($reviews|Group-Object decision|Sort-Object Count -Descending|ForEach-Object{[pscustomobject]@{decision=$_.Name;count=$_.Count}})
$outDir=Join-Path $Root 'backend\data\azure_authoritative_rbac_network_semantic_review';New-Item -ItemType Directory -Force -Path $outDir|Out-Null
$out=[ordered]@{schema='cloudopt.azure.authoritative-rbac-network-semantic-review-result.v1.1';release='Exact Scope Matching Fix';generated_at=(Get-Date).ToString('o');source_assessment_run_id=$s.source_assessment_run_id;input_candidates=$candidates.Count;reviewed=$reviews.Count;summary=$summary;records=$reviews;sources=$m.sources;promotion_gate=[ordered]@{review_state='PROPOSED';mutation_eligible=$false;approved=0};truth_guardrail='Review only. Exact service-pack rules take precedence over wildcard fallback. No assessment, applicability, registry, evaluator, or denominator mutation.'}
$out|ConvertTo-Json -Depth 12|Set-Content (Join-Path $outDir 'latest.json') -Encoding UTF8
$reviews|Export-Csv (Join-Path $outDir 'latest.csv') -NoTypeInformation -Encoding UTF8
Write-Host 'CLOUDOPT AZURE AUTHORITATIVE RBAC + NETWORK SEMANTIC REVIEW V1.1 COMPLETE' -ForegroundColor Green
Write-Host "Input candidates: $($candidates.Count)"
$summary|Format-Table -AutoSize
Write-Output ([pscustomobject]$out)
