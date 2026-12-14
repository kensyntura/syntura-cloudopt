param([string]$Root='C:\CloudOpt\cloudopt-0.2.0-alpha')
$ErrorActionPreference='Stop'
$assessment=Join-Path $Root 'backend\data\azure_production_evidence\latest.json'
if(-not(Test-Path $assessment)){throw "Missing assessment: $assessment"}
$p=Get-Content $assessment -Raw|ConvertFrom-Json
$targets=@($p.results|Where-Object{$_.state -eq 'PARTIAL' -and $_.reason_code -in @('METRIC_THRESHOLD_METADATA_REQUIRED','COST_OPPORTUNITY_REQUIRES_UTILIZATION')})
if($targets.Count -ne 136){throw "Expected 136 target controls; found $($targets.Count)"}
$monitor=@($p.evidence.sources.monitor.data.metrics);if(-not $monitor){$monitor=@($p.evidence.sources.monitor.data.records)}
$cost=@($p.evidence.sources.cost.data)
function MetricNames($r){@($r.evaluator.args.metric,$r.evaluator.args.metric_name,$r.evaluator.args.name)|Where-Object{$_}|ForEach-Object{[string]$_}}
$records=@($targets|ForEach-Object{
 $r=$_;$class='INSUFFICIENT_DEFINITION';$decision='PARTIAL';$reason=$r.reason_code;$refs=@();$basis='No approved threshold or complete cost/utilization correlation.'
 if($r.reason_code -eq 'METRIC_THRESHOLD_METADATA_REQUIRED'){
  $args=$r.evaluator.args;$threshold=$args.threshold;if($null -eq $threshold){$threshold=$args.value};$op=[string]$args.operator;if(-not $op){$op=[string]$args.comparison}
  $names=MetricNames $r;$samples=@($monitor|Where-Object{$names -contains [string]$(if($_.metric){$_.metric}elseif($_.metric_name){$_.metric_name}elseif($_.name){$_.name}else{$_.metricName})})
  if($null -ne $threshold -and $op -and $samples.Count){$class='AUTHORITATIVE_THRESHOLD';$basis='Evaluator contains an explicit threshold/operator and matching native samples.'}
  elseif($samples.Count){$class='BASELINE_COMPARISON';$basis='Matching samples exist, but no approved threshold/operator exists; remains PARTIAL.'}
 }
 else{
  $class='COST_UTILIZATION_CORRELATION_REQUIRED';$costRows=@($cost);$utilRows=@($monitor)
  if($costRows.Count -and $utilRows.Count){$class='CORRELATION_CANDIDATE';$basis='Cost and utilization datasets exist, but resource-ID/SKU correlation must be proven before any outcome.'}
 }
 [pscustomobject]@{control_id=$r.control_id;service_pack=$r.service_pack;title=$r.title;source_reason=$r.reason_code;closure_class=$class;proposed_state=$decision;proposed_reason=$reason;evidence_references=$refs;rationale=$basis;review_state='PROPOSED';mutation_eligible=$false}
})
$summary=@($records|Group-Object closure_class|Sort-Object Count -Descending|ForEach-Object{[pscustomobject]@{class=$_.Name;count=$_.Count}})
$outDir=Join-Path $Root 'backend\data\azure_metrics_cost_closure_rc1';New-Item -ItemType Directory -Force -Path $outDir|Out-Null
$out=[ordered]@{schema='cloudopt.azure.metrics-cost-closure.rc1';generated_at=(Get-Date).ToString('o');source_assessment_run_id=$p.assessment_run_id;input_targets=$targets.Count;metric_targets=@($targets|Where-Object reason_code -eq 'METRIC_THRESHOLD_METADATA_REQUIRED').Count;cost_targets=@($targets|Where-Object reason_code -eq 'COST_OPPORTUNITY_REQUIRES_UTILIZATION').Count;monitor_records=$monitor.Count;cost_records=$cost.Count;summary=$summary;records=$records;promotion_manifest=[ordered]@{approved_control_ids=@();mutation_eligible_default=$false};truth_guardrail='RC1 covers all 136 controls in one workstream but cannot fabricate thresholds or infer optimization from cost alone. Only controls with explicit approved criteria and object correlation may later be promoted.'}
$out|ConvertTo-Json -Depth 14|Set-Content (Join-Path $outDir 'latest.json') -Encoding UTF8;$records|Export-Csv (Join-Path $outDir 'latest.csv') -NoTypeInformation -Encoding UTF8
Write-Host 'CLOUDOPT AZURE METRICS + COST CLOSURE RC1 COMPLETE' -ForegroundColor Green;Write-Host "Targets: $($targets.Count) (Metrics $($out.metric_targets), Cost $($out.cost_targets))";Write-Host "Evidence: Monitor $($monitor.Count), Cost $($cost.Count)";$summary|Format-Table -AutoSize;Write-Output ([pscustomobject]$out)
