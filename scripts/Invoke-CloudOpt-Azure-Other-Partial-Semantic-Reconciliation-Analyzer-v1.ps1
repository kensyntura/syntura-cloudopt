param(
 [string]$Root='C:\CloudOpt\cloudopt-0.2.0-alpha',
 [string]$InputPath=''
)
$ErrorActionPreference='Stop'
if(-not $InputPath){$InputPath=Join-Path $Root 'backend\data\azure_production_evidence\latest.json'}
if(-not(Test-Path $InputPath)){throw "Assessment not found: $InputPath"}
$p=Get-Content $InputPath -Raw|ConvertFrom-Json
$rows=@($p.results|Where-Object{$_.state -eq 'PARTIAL' -and $_.unresolved_class -eq 'OTHER_PARTIAL'})
function Classify($r){
 $reason=[string]$r.reason_code; $title=[string]$r.title; $eval=[string]$r.evaluator.type
 if($reason -match 'SEMANTIC|CRITERIA|THRESHOLD|DEFINITION'){return 'SEMANTIC_CRITERIA_REQUIRED'}
 if($reason -match 'CUSTOMER|ATTEST'){return 'CUSTOMER_EVIDENCE'}
 if($reason -match 'ADVISOR'){return 'ADVISORY'}
 if($reason -match 'NOT_AUTOMAT|MANUAL'){return 'NOT_AUTOMATABLE'}
 if($reason -match 'NOT_APPLICABLE|SCOPE'){return 'POTENTIAL_NOT_APPLICABLE'}
 if($reason -match 'EVIDENCE_REQUIRED|NOT_COLLECTED|COLLECTION|SOURCE|METRIC|MONITOR|BACKUP|DIAGNOSTIC'){return 'NATIVE_EVIDENCE_GAP'}
 if(-not $eval -or $reason -match 'EVALUATOR|UNSUPPORTED_OPERATOR|CONTRACT'){return 'EVALUATOR_GAP'}
 if($title -match 'Recovery Objectives|Load Testing|Utilization|Threshold|Optimization'){return 'GENERATED_SEMANTIC'}
 return 'REVIEW_REQUIRED'
}
$classified=@($rows|ForEach-Object{
 [pscustomobject]@{control_id=$_.control_id;pillar=$_.pillar;service_pack=$_.service_pack;title=$_.title;state=$_.state;reason_code=$_.reason_code;evaluator_type=$_.evaluator.type;classification=(Classify $_)}
})
# Pattern key intentionally removes service-pack prefix to expose template expansion.
$patterns=@($classified|ForEach-Object{
 $t=[string]$_.title
 $concept=if($t -match ':\s*(.+)$'){$Matches[1]}else{$t}
 [pscustomobject]@{concept=$concept;classification=$_.classification;service_pack=$_.service_pack;control_id=$_.control_id;reason_code=$_.reason_code}
})
$summary=@($classified|Group-Object classification|Sort-Object Count -Descending|ForEach-Object{[pscustomobject]@{classification=$_.Name;count=$_.Count}})
$patternSummary=@($patterns|Group-Object concept|Sort-Object Count -Descending|ForEach-Object{
 $g=$_.Group; [pscustomobject]@{concept=$_.Name;count=$_.Count;service_packs=@($g.service_pack|Sort-Object -Unique);classifications=@($g.classification|Sort-Object -Unique);reason_codes=@($g.reason_code|Sort-Object -Unique)}
})
$outDir=Join-Path $Root 'backend\data\azure_other_partial_semantic_reconciliation'
New-Item -ItemType Directory -Force -Path $outDir|Out-Null
$out=[ordered]@{
 schema='cloudopt.azure.other-partial-semantic-reconciliation.v1'; generated_at=(Get-Date).ToString('o'); source_assessment_run_id=$p.assessment_run_id; input_other_partial=$rows.Count; classified=$classified.Count; summary=$summary; patterns=$patternSummary; records=$classified;
 truth_guardrail='Analyzer only. No evaluator mutation, no applicability mutation, no PASS or FAIL creation, and no denominator change.'
}
$out|ConvertTo-Json -Depth 12|Set-Content (Join-Path $outDir 'latest.json') -Encoding UTF8
$classified|Export-Csv (Join-Path $outDir 'latest.csv') -NoTypeInformation -Encoding UTF8
Write-Host 'CLOUDOPT AZURE OTHER_PARTIAL SEMANTIC RECONCILIATION ANALYZER V1 COMPLETE' -ForegroundColor Green
Write-Host "Input OTHER_PARTIAL: $($rows.Count)"
$summary|Format-Table -AutoSize
Write-Output ([pscustomobject]$out)
