$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'
$mPath=Join-Path $Root 'backend\config\azure\authoritative-rbac-network-semantic-review.v1.json'
$sPath=Join-Path $Root 'scripts\Invoke-CloudOpt-Azure-Authoritative-RBAC-Network-Semantic-Review-v1.1.ps1'
if(-not(Test-Path $mPath)){throw 'Missing semantic matrix'};if(-not(Test-Path $sPath)){throw 'Missing v1.1 review script'}
[scriptblock]::Create((Get-Content $sPath -Raw))|Out-Null
$m=Get-Content $mPath -Raw|ConvertFrom-Json
function Decide([string]$concept,[string]$sp){$exact=@($m.rules|Where-Object{$_.concept -eq $concept -and $_.service_pack -eq $sp});$fallback=@($m.rules|Where-Object{$_.concept -eq $concept -and $_.service_pack -eq '*'});if($exact.Count){return $exact[0].decision};if($fallback.Count){return $fallback[0].decision};return 'CONTEXT_DEPENDENT'}
$tests=@(
 @('Least Privilege','entra_rbac','SUPPORTED'),
 @('Network Restriction','entra_rbac','NOT_SUPPORTED'),
 @('Network Restriction','advisor','NOT_SUPPORTED'),
 @('Network Restriction','cost_management','NOT_SUPPORTED'),
 @('Network Restriction','network_core','SUPPORTED'),
 @('Network Restriction','nsg','SUPPORTED'),
 @('Network Restriction','vnet','SUPPORTED'),
 @('Network Restriction','app_service','CONTEXT_DEPENDENT'),
 @('Network Restriction','sql_database','CONTEXT_DEPENDENT'),
 @('Network Restriction','virtual_machines','CONTEXT_DEPENDENT')
)
foreach($t in $tests){$actual=Decide $t[0] $t[1];if($actual -ne $t[2]){throw "Known-answer failure: $($t[0]) / $($t[1]) expected $($t[2]) got $actual"}}
Write-Host 'CLOUDOPT AZURE AUTHORITATIVE RBAC + NETWORK SEMANTIC REVIEW V1.1 STATIC PASS' -ForegroundColor Green
Write-Host 'KNOWN-ANSWER VALIDATION PASS' -ForegroundColor Green
Write-Host 'STATIC VALIDATION PASS' -ForegroundColor Green
