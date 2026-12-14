param([string]$Root='C:\CloudOpt\cloudopt-0.2.0-alpha')
$ErrorActionPreference='Stop'
function State([bool]$ok){if($ok){return 'PASS'}else{return 'BLOCKED'}}
$latest=Join-Path $Root 'backend\data\azure_production_evidence\latest.json';if(-not(Test-Path $latest)){throw "Missing assessment: $latest"};$p=Get-Content $latest -Raw|ConvertFrom-Json;$r=$p.customer_ready_closure;if(-not $r){throw 'Customer-ready closure missing'};$g=$r.gates
$frontend=Join-Path $Root 'frontend';$package=Join-Path $frontend 'package.json';$dist=Join-Path $frontend 'dist'
$reports=@(Get-ChildItem $Root -Recurse -File -ErrorAction SilentlyContinue|Where-Object{$_.Name -match 'report' -and $_.Extension -in @('.py','.ps1','.js','.jsx','.ts','.tsx','.html','.pdf','.xlsx') -and $_.FullName -notmatch '\\backups\\|\\node_modules\\|\\.venv\\|\\backend\\data\\'})
$attestation=@(Get-ChildItem $Root -Recurse -File -ErrorAction SilentlyContinue|Where-Object{$_.Name -match 'attest|customer.?evidence' -and $_.FullName -notmatch '\\backups\\|\\node_modules\\|\\.venv\\|\\backend\\data\\'})
$backendPass=($p.g2.state -eq 'PASS' -and $p.truth_quality.pass_without_evidence_basis -eq 0 -and $p.truth_quality.fail_without_object_evidence -eq 0);$evidencePass=($g.g3_machine_verifiable_evidence -eq 'PASS' -and $g.g4_applicable_controls_classified -eq 'PASS' -and $g.g5_unexplained_partial_zero -eq 'PASS' -and $g.g6_truth_violations_zero -eq 'PASS')
$guiPresent=Test-Path $package;$guiBuilt=Test-Path $dist;$reportPresent=$reports.Count -gt 0;$customerWorkflowPresent=$attestation.Count -gt 0
# RC1.2 scans for credential VALUES, not variable/key NAMES. Environment-variable reads and OAuth field names are safe references.
$scanFiles=@(Get-ChildItem (Join-Path $Root 'backend\app') -Recurse -File -Include *.py,*.json -ErrorAction SilentlyContinue)
$secretHits=@()
$patterns=@(
 '(?i)-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----',
 '(?i)(client_secret|clientSecret|password|api[_-]?key)\s*[=:]\s*["''][^"''\s$][^"'']{7,}["'']',
 '(?i)Bearer\s+[A-Za-z0-9_\-\.]{20,}'
)
foreach($f in $scanFiles){$lineNo=0;Get-Content $f.FullName|ForEach-Object{$lineNo++;$line=$_;foreach($pat in $patterns){if($line -match $pat){$secretHits+=[pscustomobject]@{path=$f.FullName;line_number=$lineNo;pattern=$pat;line=$line.Trim()}}}}}
$gates=[ordered]@{backend=(State $backendPass);evidence_readiness=(State $evidencePass);gui_source=(State $guiPresent);gui_build=(State $guiBuilt);customer_workflow=(State $customerWorkflowPresent);reporting=(State $reportPresent);secret_scan=(State ($secretHits.Count -eq 0))}
$overall='CUSTOMER_RELEASE_READY';foreach($v in $gates.Values){if($v -ne 'PASS'){$overall='CUSTOMER_RELEASE_BLOCKED'}}
$out=[ordered]@{schema='cloudopt.azure.customer-release-candidate.rc1.2';generated_at=(Get-Date).ToString('o');source_assessment_run_id=$p.assessment_run_id;backend=[ordered]@{applicable=$p.assessment.applicable;resolved=$p.assessment.resolved;legacy_coverage_pct=$p.assessment.resolved_evidence_coverage_pct;machine_verifiable_coverage_pct=$r.machine_verifiable_coverage_pct};gates=$gates;inventory=[ordered]@{frontend_package=$package;frontend_dist=$dist;report_artifacts=@($reports.FullName);customer_workflow_artifacts=@($attestation.FullName);secret_hits=$secretHits.Count;secret_findings=$secretHits};overall=$overall;truth_guardrail='RC1.2 secret scan targets embedded credential values/private-key material while allowing secret variable names, environment-variable reads, and OAuth parameter keys. Release remains fail-closed.'}
$outDir=Join-Path $Root 'backend\data\azure_customer_release_candidate_rc1';New-Item -ItemType Directory -Force -Path $outDir|Out-Null;$out|ConvertTo-Json -Depth 12|Set-Content (Join-Path $outDir 'latest.json') -Encoding UTF8
Write-Host 'CLOUDOPT AZURE 1.0 CUSTOMER RELEASE CANDIDATE RC1.2' -ForegroundColor Cyan;$gates.GetEnumerator()|ForEach-Object{[pscustomobject]@{gate=$_.Key;state=$_.Value}}|Format-Table -AutoSize;$color=if($overall -eq 'CUSTOMER_RELEASE_READY'){'Green'}else{'Yellow'};Write-Host "Overall: $overall" -ForegroundColor $color;Write-Output ([pscustomobject]$out)
