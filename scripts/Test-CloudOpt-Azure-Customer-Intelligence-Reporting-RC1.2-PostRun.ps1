$ErrorActionPreference='Stop'
$m=Invoke-RestMethod 'http://localhost:8000/api/azure/customer-reporting/status'
if($m.release -notmatch 'RC1.2'){throw 'RC1.2 runtime not loaded'}
$j=Get-Content 'C:\CloudOpt\cloudopt-0.2.0-alpha\backend\data\azure_customer_reporting\latest.json' -Raw | ConvertFrom-Json
if($j.release -notmatch 'RC1.2'){throw 'RC1.2 manifest not generated'}
if($j.quality_gate.state -ne 'PASS'){throw 'Quality gate did not pass'}
if($j.semantic_correlation.state -ne 'PASS'){throw 'Semantic correlation did not pass'}
$c=Import-Csv 'C:\CloudOpt\cloudopt-0.2.0-alpha\backend\data\azure_customer_reporting\CloudOpt-Azure-Recommendations.csv'
if($c | Where-Object {$_.Resource -match '^[0-9a-f]{10,}$'}){throw 'Opaque resource remains'}
if($c | Where-Object {$_.Confidence -eq 'HIGH'}){throw 'Legacy undifferentiated HIGH confidence remains'}
if($c | Group-Object Resource,Title | Where-Object Count -gt 1){throw 'Duplicate resource/title remains'}
Write-Host 'CLOUDOPT AZURE CUSTOMER INTELLIGENCE & REPORTING RC1.2 POST-RUN PASS'
Write-Host "Semantically correlated recommendations: $($c.Count)"
Write-Host "Signals before correlation: $($j.semantic_correlation.signals_before)"
Write-Host "Duplicates merged: $($j.semantic_correlation.duplicates_merged)"
Write-Host "Opaque resources excluded: $($j.semantic_correlation.opaque_resources_excluded)"
Write-Host 'EVIDENCE-AWARE CONFIDENCE PASS'
Write-Host 'ZERO OPAQUE / LEGACY-HIGH / DUPLICATE RECOMMENDATIONS PASS'
