param([string]$Root='C:\CloudOpt\cloudopt-0.2.0-alpha')
$ErrorActionPreference='Stop'
$src=Join-Path $Root 'backend\data\azure_catalogue_semantic_rationalization\latest.json'
if(-not(Test-Path $src)){throw "Missing rationalization output: $src"}
$c=Get-Content $src -Raw|ConvertFrom-Json
$proposed=@($c.records|Where-Object rationalized_class -eq 'PROPOSED_NOT_APPLICABLE')
# RC1 Tier A: only mechanically generated combinations with no coherent service-level meaning.
$tierA=@($proposed|Where-Object{
 $concept=[string]$_.concept;$sp=[string]$_.service_pack
 $metricConcept=$concept -in @('Database Utilization','Connection Saturation','Memory Headroom','Cpu Headroom','Instance Capacity','Io Performance','Queue Depth','Storage Capacity','Rightsizing','Idle Resource Detection','Latency','Sku Efficiency')
 $clearlyNonWorkload=$sp -in @('advisor','cost_management','defender_security','entra_rbac','management_governance')
 $networkContainer=$sp -in @('nsg','network_core','vnet','ddos')
 ($metricConcept -and ($clearlyNonWorkload -or $networkContainer)) -or
 ($concept -in @('Recovery Objectives','Load Testing') -and $sp -in @('advisor','cost_management','defender_security','entra_rbac','management_governance','network_core','nsg','public_ip','vnet','ddos')) -or
 ($concept -eq 'Network Restriction' -and $sp -in @('advisor','cost_management','defender_security','entra_rbac','management_governance'))
})
$tierB=@($proposed|Where-Object{$tierA.control_id -notcontains $_.control_id})
$approved=@($tierA|ForEach-Object{[pscustomobject]@{control_id=$_.control_id;title=$_.title;service_pack=$_.service_pack;concept=$_.concept;promotion_state='APPROVED';target_state='NOT_APPLICABLE';reason_code='SEMANTIC_NOT_APPLICABLE';evidence_basis='Catalogue Semantic Rationalization RC1 Tier A';rationale=$_.rationale;source_assessment_run_id=$c.source_assessment_run_id}})
$review=@($tierB|ForEach-Object{[pscustomobject]@{control_id=$_.control_id;title=$_.title;service_pack=$_.service_pack;concept=$_.concept;promotion_state='REVIEW_REQUIRED';target_state='PARTIAL';reason_code='SEMANTIC_REVIEW_REQUIRED';rationale='RC1 conservative promotion did not approve this combination.'}})
$outDir=Join-Path $Root 'backend\config\azure';New-Item -ItemType Directory -Force -Path $outDir|Out-Null
$out=[ordered]@{schema='cloudopt.azure.catalogue-semantic-promotion.rc1';release='Catalogue Semantic Promotion RC1';generated_at=(Get-Date).ToString('o');source_assessment_run_id=$c.source_assessment_run_id;source_proposals=$proposed.Count;tier_a_approved=$approved.Count;tier_b_review_required=$review.Count;approved=$approved;review_required=$review;application_contract=[ordered]@{match='control_id';approved_target_state='NOT_APPLICABLE';approved_reason_code='SEMANTIC_NOT_APPLICABLE';review_target_state='PARTIAL';idempotent=$true};truth_guardrail='Only explicitly listed Tier A control IDs may become NOT_APPLICABLE. Tier B remains PARTIAL. No PASS or FAIL is created. Production engine must consume this manifest by exact control_id.'}
$out|ConvertTo-Json -Depth 12|Set-Content (Join-Path $outDir 'catalogue-semantic-promotion.rc1.json') -Encoding UTF8
Write-Host 'CLOUDOPT AZURE CATALOGUE SEMANTIC PROMOTION RC1 MANIFEST BUILT' -ForegroundColor Green
Write-Host "Source proposals: $($proposed.Count)"
Write-Host "Tier A approved: $($approved.Count)"
Write-Host "Tier B review required: $($review.Count)"
Write-Output ([pscustomobject]$out)
