param([string]$Root='C:\CloudOpt\cloudopt-0.2.0-alpha')
$ErrorActionPreference='Stop'
$reviewPath=Join-Path $Root 'backend\data\azure_authoritative_rbac_network_semantic_review\latest.json'
$assessmentPath=Join-Path $Root 'backend\data\azure_production_evidence\latest.json'
if(-not(Test-Path $reviewPath)){throw "Missing review: $reviewPath"};if(-not(Test-Path $assessmentPath)){throw "Missing assessment: $assessmentPath"}
$r=Get-Content $reviewPath -Raw|ConvertFrom-Json;$p=Get-Content $assessmentPath -Raw|ConvertFrom-Json
$supported=@($r.records|Where-Object{$_.decision -eq 'SUPPORTED'})
if($supported.Count -ne 5){throw "Expected exactly 5 SUPPORTED candidates from v1.1; found $($supported.Count)"}
function Gate($x){
 switch([string]$x.control_id){
  'CO-AZ-LIB-0078' {return @('SEMANTIC_CRITERIA_REQUIRED','RBAC assignments/definitions/scope exist, but least-privilege requires an explicit approved role/scope criterion before PASS/FAIL.')}
  'CO-AZ-LIB-3963' {return @('DIRECT_EXECUTABLE','NSG network restriction can be evaluated from NSG rule/association evidence when the evidence contract exposes rule direction, access, protocol, source/destination prefixes and ports.')}
  'CO-AZ-LIB-3827' {return @('RELATIONSHIP_REQUIRED','Public IP exposure requires association to NIC/load balancer/frontend and downstream NSG/subnet/route controls before a defensible restriction result.')}
  'CO-AZ-LIB-3895' {return @('RELATIONSHIP_REQUIRED','VNet restriction requires subnet/NSG/route/private-endpoint/service-endpoint relationships rather than a single VNet property.')}
  'CO-AZ-LIB-0359' {return @('RELATIONSHIP_REQUIRED','Network Core is an aggregate concept and requires correlated VNet/subnet/NSG/route/public exposure relationships.')}
  default {return @('EVIDENCE_GAP','Supported semantic has no approved executable evidence mapping.')}
 }
}
$records=@($supported|ForEach-Object{$g=Gate $_;[pscustomobject]@{control_id=$_.control_id;service_pack=$_.service_pack;title=$_.title;semantic_decision=$_.decision;executability=$g[0];rationale=$g[1];evidence_surface=$_.evidence_surface;source_ids=@($_.source_ids);source_assessment_run_id=$p.assessment_run_id;review_state='PROPOSED';mutation_eligible=$false}})
$summary=@($records|Group-Object executability|Sort-Object Count -Descending|ForEach-Object{[pscustomobject]@{executability=$_.Name;count=$_.Count}})
$outDir=Join-Path $Root 'backend\data\azure_rbac_network_executability_gate';New-Item -ItemType Directory -Force -Path $outDir|Out-Null
$out=[ordered]@{schema='cloudopt.azure.rbac-network-executability-gate.v1';generated_at=(Get-Date).ToString('o');source_review_schema=$r.schema;source_assessment_run_id=$p.assessment_run_id;input_supported=$supported.Count;evaluated=$records.Count;summary=$summary;records=$records;promotion_gate=[ordered]@{required_state='APPROVED';mutation_eligible_default=$false;direct_executable_candidates=@($records|Where-Object executability -eq 'DIRECT_EXECUTABLE'|ForEach-Object control_id);approved=0};truth_guardrail='Executability classification only. DIRECT_EXECUTABLE is not PASS/FAIL and performs no production mutation. Relationship and semantic requirements must be closed before promotion.'}
$out|ConvertTo-Json -Depth 12|Set-Content (Join-Path $outDir 'latest.json') -Encoding UTF8;$records|Export-Csv (Join-Path $outDir 'latest.csv') -NoTypeInformation -Encoding UTF8
Write-Host 'CLOUDOPT AZURE RBAC + NETWORK EXECUTABILITY GATE V1 COMPLETE' -ForegroundColor Green;Write-Host "Input SUPPORTED candidates: $($supported.Count)";$summary|Format-Table -AutoSize;Write-Output ([pscustomobject]$out)
