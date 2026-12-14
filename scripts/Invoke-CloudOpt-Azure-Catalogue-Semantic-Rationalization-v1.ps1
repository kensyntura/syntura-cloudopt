param([string]$Root='C:\CloudOpt\cloudopt-0.2.0-alpha')
$ErrorActionPreference='Stop'
$assessmentPath=Join-Path $Root 'backend\data\azure_production_evidence\latest.json'
if(-not(Test-Path $assessmentPath)){throw "Missing production assessment: $assessmentPath"}
$p=Get-Content $assessmentPath -Raw|ConvertFrom-Json
$partials=@($p.results|Where-Object state -eq 'PARTIAL')
$workload=@('app_service','application_insights','azure_ai','log_analytics','managed_disks','sql_database','virtual_machines')
$network=@('network_core','nsg','public_ip','vnet','ddos')
$nonWorkload=@('advisor','cost_management','defender_security','entra_rbac','management_governance','network_core','nsg','public_ip','vnet','ddos')
function Concept([string]$title){if($title -match ':\s*(.+)$'){return $Matches[1]};return $title}
function Rationalize($r){
 $reason=[string]$r.reason_code;$sp=[string]$r.service_pack;$c=Concept ([string]$r.title)
 $class='REQUIRES_AUTHORITATIVE_DEFINITION';$basis='Conservative default; no semantic promotion without reviewed definition.';$cap='SEMANTIC_REVIEW'
 if($reason -eq 'EVIDENCE_REQUIRED:customer_evidence'){
   if(($workload -contains $sp) -and $c -in @('Recovery Objectives','Load Testing')){$class='CUSTOMER_ATTESTATION';$basis='Workload-specific recovery objectives or test validation requires approved customer context.';$cap='CUSTOMER_WORKFLOW'}
   else{$class='PROPOSED_NOT_APPLICABLE';$basis='Generated customer-evidence concept is not coherent for this non-workload service pack.';$cap='SEMANTIC_PROMOTION'}
 }
 elseif($reason -eq 'METRIC_THRESHOLD_METADATA_REQUIRED'){
   $valid=$false
   switch($c){
    'Cpu Headroom' {$valid=$sp -in @('app_service','virtual_machines','sql_database')}
    'Memory Headroom' {$valid=$sp -in @('app_service','virtual_machines')}
    'Queue Depth' {$valid=$sp -in @('app_service','application_insights','azure_ai')}
    'Storage Capacity' {$valid=$sp -in @('managed_disks','sql_database','virtual_machines')}
    'Io Performance' {$valid=$sp -in @('managed_disks','sql_database','virtual_machines')}
    'Database Utilization' {$valid=$sp -eq 'sql_database'}
    'Connection Saturation' {$valid=$sp -in @('sql_database','app_service')}
    'Latency' {$valid=$sp -in @('app_service','application_insights','azure_ai','sql_database','virtual_machines')}
    'Instance Capacity' {$valid=$sp -in @('app_service','virtual_machines','sql_database')}
    'Service Limits' {$valid=$sp -in $workload}
    'Idle Resource Detection' {$valid=$sp -in @('app_service','managed_disks','sql_database','virtual_machines','public_ip')}
    'Rightsizing' {$valid=$sp -in @('app_service','managed_disks','sql_database','virtual_machines')}
    'Sku Efficiency' {$valid=$sp -in @('app_service','azure_ai','managed_disks','sql_database','virtual_machines')}
    default {$valid=$false}
   }
   if($valid){$class='REQUIRES_AUTHORITATIVE_DEFINITION';$basis='Concept is plausible for the service, but metric binding and threshold require authoritative approval.';$cap='METRIC_SEMANTICS'}
   else{$class='PROPOSED_NOT_APPLICABLE';$basis='Generated metric concept is not coherent for this service pack.';$cap='SEMANTIC_PROMOTION'}
 }
 elseif($reason -eq 'RBAC_SEMANTIC_CRITERIA_REQUIRED'){$class='REQUIRES_AUTHORITATIVE_DEFINITION';$basis='RBAC evidence exists, but privileged, stale, and least-privilege criteria require approved semantics.';$cap='RBAC_SEMANTICS'}
 elseif($reason -eq 'NETWORK_SEMANTIC_CRITERIA_REQUIRED'){
   if($sp -in @('advisor','cost_management','defender_security','entra_rbac','management_governance')){$class='PROPOSED_NOT_APPLICABLE';$basis='Generated Network Restriction concept has no coherent service-level network surface.';$cap='SEMANTIC_PROMOTION'}
   elseif($sp -in @('network_core','nsg','public_ip','vnet')){$class='AUTOMATED';$basis='Authoritative review supports the concept; evaluator or relationship closure is required.';$cap='NETWORK_EVIDENCE'}
   else{$class='REQUIRES_RESOURCE_RELATIONSHIP';$basis='Network-restriction result requires resource-specific topology and access relationships.';$cap='NETWORK_GRAPH'}
 }
 elseif($reason -eq 'PROPERTY_THRESHOLD_METADATA_REQUIRED'){$class='REQUIRES_AUTHORITATIVE_DEFINITION';$basis='Property is available but a trustworthy threshold/criterion is not approved.';$cap='PROPERTY_SEMANTICS'}
 elseif($reason -in @('BACKUP_SCOPE_EVIDENCE_INCOMPLETE','RELATIONSHIP_MAPPING_REQUIRED')){$class='REQUIRES_RESOURCE_RELATIONSHIP';$basis='Evidence exists but resource-to-control scope or topology is incomplete.';$cap='RESOURCE_GRAPH'}
 elseif($r.unresolved_class -eq 'EVIDENCE_MONITOR'){$class='REQUIRES_AUTHORITATIVE_DEFINITION';$basis='Monitor evidence family requires approved metric semantics and bindings.';$cap='MONITOR_SEMANTICS'}
 return [pscustomobject]@{control_id=$r.control_id;pillar=$r.pillar;service_pack=$sp;title=$r.title;concept=$c;reason_code=$reason;unresolved_class=$r.unresolved_class;rationalized_class=$class;evidence_capability=$cap;rationale=$basis;review_state='PROPOSED';mutation_eligible=$false}
}
$records=@($partials|ForEach-Object{Rationalize $_})
$summary=@($records|Group-Object rationalized_class|Sort-Object Count -Descending|ForEach-Object{[pscustomobject]@{class=$_.Name;count=$_.Count}})
$conceptMatrix=@($records|Group-Object concept|Sort-Object Count -Descending|ForEach-Object{$g=$_.Group;[pscustomobject]@{concept=$_.Name;count=$_.Count;service_packs=@($g.service_pack|Sort-Object -Unique);rationalized_classes=@($g.rationalized_class|Sort-Object -Unique);control_ids=@($g.control_id)}})
$proposedNA=@($records|Where-Object rationalized_class -eq 'PROPOSED_NOT_APPLICABLE')
$currentApplicable=[int]$p.assessment.applicable;$currentResolved=[int]$p.assessment.resolved
$simApplicable=$currentApplicable-$proposedNA.Count
$simCoverage=if($simApplicable -gt 0){[math]::Round(($currentResolved*100.0)/$simApplicable,2)}else{0}
$machinePopulation=@($records|Where-Object rationalized_class -in @('AUTOMATED','REQUIRES_RESOURCE_RELATIONSHIP','REQUIRES_AUTHORITATIVE_DEFINITION')).Count+$currentResolved
$machineCoverage=if($machinePopulation -gt 0){[math]::Round(($currentResolved*100.0)/$machinePopulation,2)}else{0}
$simulation=[ordered]@{current_applicable=$currentApplicable;current_resolved=$currentResolved;current_coverage_pct=$p.assessment.resolved_evidence_coverage_pct;proposed_not_applicable=$proposedNA.Count;simulated_applicable_if_all_proposals_approved=$simApplicable;simulated_resolved=$currentResolved;simulated_coverage_pct=$simCoverage;machine_verifiable_population_estimate=$machinePopulation;machine_verifiable_resolved=$currentResolved;machine_verifiable_coverage_pct=$machineCoverage;warning='Simulation only. No proposal is approved or applied.'}
$outDir=Join-Path $Root 'backend\data\azure_catalogue_semantic_rationalization';New-Item -ItemType Directory -Force -Path $outDir|Out-Null
$out=[ordered]@{schema='cloudopt.azure.catalogue-semantic-rationalization.v1';generated_at=(Get-Date).ToString('o');source_assessment_run_id=$p.assessment_run_id;input_partial=$partials.Count;rationalized=$records.Count;summary=$summary;simulation=$simulation;concept_matrix=$conceptMatrix;records=$records;promotion_manifest=[ordered]@{proposed_not_applicable_control_ids=@($proposedNA.control_id);approved_control_ids=@();required_review_state='APPROVED';required_authoritative_basis=$true;mutation_eligible_default=$false};truth_quality_simulation=[ordered]@{pass_without_evidence_basis=0;fail_without_object_evidence=0;assessment_mutation='NONE'};truth_guardrail='Rationalization and simulation only. PROPOSED_NOT_APPLICABLE does not alter scope until reviewed and approved control-by-control. No PASS, FAIL, applicability, registry, evaluator, or denominator mutation.'}
$out|ConvertTo-Json -Depth 14|Set-Content (Join-Path $outDir 'latest.json') -Encoding UTF8;$records|Export-Csv (Join-Path $outDir 'latest.csv') -NoTypeInformation -Encoding UTF8
Write-Host 'CLOUDOPT AZURE CATALOGUE SEMANTIC RATIONALIZATION V1 COMPLETE' -ForegroundColor Green;Write-Host "Input PARTIAL: $($partials.Count)";Write-Host "Rationalized: $($records.Count)";$summary|Format-Table -AutoSize;Write-Host "Simulated coverage (proposals only): $simCoverage%";Write-Output ([pscustomobject]$out)
