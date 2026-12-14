param([string]$Output='C:\CloudOpt\cloudopt-0.2.0-alpha\backend\data\m365_copilot_parity_live.json')
$ErrorActionPreference='Stop'
$Scopes=@('IdentityRiskyUser.Read.All','IdentityRiskEvent.Read.All','Policy.Read.All','Organization.Read.All')
Connect-MgGraph -Scopes $Scopes -NoWelcome
$ctx=Get-MgContext;if(!$ctx){throw 'Microsoft Graph context unavailable'}
function All([string]$Uri){$a=@();do{$p=Invoke-MgGraphRequest -Method GET -Uri $Uri;$a+=@($p.value);$Uri=$p.'@odata.nextLink'}while($Uri);return $a}
function Collect([string]$Name,[string]$Uri){try{$r=@(All $Uri);return @{name=$Name;state='COLLECTED';rows=$r;reason=$null}}catch{$m=$_.Exception.Message;$s=if($m-match '403|Forbidden|denied|insufficient'){'PERMISSION_REQUIRED'}elseif($m-match '404|not found'){'API_NOT_AVAILABLE'}else{'NOT_COLLECTED'};return @{name=$Name;state=$s;rows=@();reason=$m}}}
$sets=@(
 Collect 'risky_users' 'https://graph.microsoft.com/v1.0/identityProtection/riskyUsers?$top=999'
 Collect 'risk_detections' 'https://graph.microsoft.com/v1.0/identityProtection/riskDetections?$top=999'
 Collect 'conditional_access' 'https://graph.microsoft.com/v1.0/identity/conditionalAccess/policies?$top=999'
 Collect 'authorization_policy' 'https://graph.microsoft.com/v1.0/policies/authorizationPolicy'
 Collect 'organization' 'https://graph.microsoft.com/v1.0/organization'
)
# Specialized workloads are capability probes. Unsupported/permission-bound states remain explicit.
$sets+=Collect 'power_platform_environments' 'https://graph.microsoft.com/beta/admin/powerplatform/environments?$top=999'
$sets+=Collect 'power_platform_dlp' 'https://graph.microsoft.com/beta/admin/powerplatform/dataPolicies?$top=999'
$sets+=Collect 'copilot_studio_inventory' 'https://graph.microsoft.com/beta/copilot/admin/agents?$top=999'
$sets+=Collect 'agent365_inventory' 'https://graph.microsoft.com/beta/copilot/admin/agentPackages?$top=999'
$sets+=Collect 'purview_dlp' 'https://graph.microsoft.com/beta/security/dataSecurityAndGovernance/dataPolicies?$top=999'
$sets+=Collect 'purview_labels' 'https://graph.microsoft.com/beta/security/informationProtection/sensitivityLabels?$top=999'
$collections=@{};foreach($s in $sets){$collections[$s.name]=@{state=$s.state;rows=@($s.rows).Count;reason=$s.reason}}
$r=[ordered]@{schema_version='1.0';source='LIVE_MICROSOFT_APIS';collected_at=(Get-Date).ToUniversalTime().ToString('o');tenant_id=$ctx.TenantId;account=$ctx.Account;collections=$collections;entra=@{risky_users=@(($sets|? name -eq 'risky_users').rows);risk_detections=@(($sets|? name -eq 'risk_detections').rows);conditional_access=@(($sets|? name -eq 'conditional_access').rows)};power_platform=@{};copilot_studio=@{};agent365=@{};purview=@{}}
$r|ConvertTo-Json -Depth 30|Set-Content $Output -Encoding UTF8
Write-Host 'COPILOT PARITY COLLECTION COMPLETE' -ForegroundColor Green
foreach($k in $collections.Keys|Sort-Object){$x=$collections[$k];Write-Host "$k | $($x.state) | rows=$($x.rows) | $($x.reason)"}
