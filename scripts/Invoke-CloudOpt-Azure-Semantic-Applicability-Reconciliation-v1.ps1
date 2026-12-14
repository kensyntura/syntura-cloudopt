param(
 [string]$Root='C:\CloudOpt\cloudopt-0.2.0-alpha',
 [string]$InputPath=''
)
$ErrorActionPreference='Stop'
if(-not $InputPath){$InputPath=Join-Path $Root 'backend\data\azure_other_partial_semantic_reconciliation\latest.json'}
if(-not(Test-Path $InputPath)){throw "Analyzer result not found: $InputPath"}
$a=Get-Content $InputPath -Raw|ConvertFrom-Json
$allowed=@('VALID_FOR_SERVICE','INVALID_FOR_SERVICE','REQUIRES_AUTHORITATIVE_DEFINITION','REQUIRES_RESOURCE_RELATIONSHIP','REQUIRES_CUSTOMER_CONTEXT')
$workload=@('app_service','application_insights','azure_ai','log_analytics','managed_disks','sql_database','virtual_machines')
$network=@('network_core','nsg','public_ip','vnet','ddos')
$governance=@('advisor','cost_management','defender_security','entra_rbac','management_governance')
function Resolve-Disposition($r){
 $sp=[string]$r.service_pack; $title=[string]$r.title; $reason=[string]$r.reason_code
 if($reason -eq 'RELATIONSHIP_MAPPING_REQUIRED'){return 'REQUIRES_RESOURCE_RELATIONSHIP'}
 if($reason -eq 'BACKUP_SCOPE_EVIDENCE_INCOMPLETE'){return 'REQUIRES_RESOURCE_RELATIONSHIP'}
 if($reason -match 'THRESHOLD_METADATA_REQUIRED'){return 'REQUIRES_AUTHORITATIVE_DEFINITION'}
 if($reason -eq 'RBAC_SEMANTIC_CRITERIA_REQUIRED'){
   if($sp -eq 'entra_rbac' -or $title -match 'RBAC|Privilege|Role|Assignment|Access'){return 'VALID_FOR_SERVICE'}
   return 'REQUIRES_AUTHORITATIVE_DEFINITION'
 }
 if($reason -eq 'NETWORK_SEMANTIC_CRITERIA_REQUIRED'){
   if($network -contains $sp -or $title -match 'Network|NSG|Subnet|Public|DDoS|Restriction|Exposure'){return 'VALID_FOR_SERVICE'}
   return 'REQUIRES_AUTHORITATIVE_DEFINITION'
 }
 return 'REQUIRES_AUTHORITATIVE_DEFINITION'
}
$records=@($a.records|ForEach-Object{
 $disp=Resolve-Disposition $_
 [pscustomobject]@{
  control_id=$_.control_id; pillar=$_.pillar; service_pack=$_.service_pack; title=$_.title; reason_code=$_.reason_code; prior_classification=$_.classification;
  disposition=$disp; review_state='PROPOSED'; authoritative_reference=$null; reviewer=$null; reviewed_at=$null;
  mutation_eligible=$false
 }
})
$summary=@($records|Group-Object disposition|Sort-Object Count -Descending|ForEach-Object{[pscustomobject]@{disposition=$_.Name;count=$_.Count}})
$concepts=@($records|ForEach-Object{$t=[string]$_.title;$c=if($t -match ':\s*(.+)$'){$Matches[1]}else{$t};[pscustomobject]@{concept=$c;service_pack=$_.service_pack;disposition=$_.disposition;control_id=$_.control_id}}|Group-Object concept|Sort-Object Count -Descending|ForEach-Object{$g=$_.Group;[pscustomobject]@{concept=$_.Name;count=$_.Count;service_packs=@($g.service_pack|Sort-Object -Unique);proposed_dispositions=@($g.disposition|Sort-Object -Unique)}})
$outDir=Join-Path $Root 'backend\data\azure_semantic_applicability_reconciliation'
New-Item -ItemType Directory -Force -Path $outDir|Out-Null
$out=[ordered]@{
 schema='cloudopt.azure.semantic-applicability-reconciliation.v1'; generated_at=(Get-Date).ToString('o'); source_assessment_run_id=$a.source_assessment_run_id;
 input_records=$records.Count; allowed_dispositions=$allowed; summary=$summary; concepts=$concepts; records=$records;
 promotion_gate=[ordered]@{required_review_state='APPROVED';required_authoritative_reference=$true;mutation_eligible_default=$false;approved_records=0};
 truth_guardrail='Proposal-only semantic applicability analysis. INVALID_FOR_SERVICE does not become NOT_APPLICABLE until independently reviewed, source-grounded, approved, and promoted. This tool cannot change assessment outcomes or the denominator.'
}
$out|ConvertTo-Json -Depth 12|Set-Content (Join-Path $outDir 'latest.json') -Encoding UTF8
$records|Export-Csv (Join-Path $outDir 'latest.csv') -NoTypeInformation -Encoding UTF8
Write-Host 'CLOUDOPT AZURE SEMANTIC APPLICABILITY RECONCILIATION V1 COMPLETE' -ForegroundColor Green
Write-Host "Input records: $($records.Count)"
$summary|Format-Table -AutoSize
Write-Output ([pscustomobject]$out)
