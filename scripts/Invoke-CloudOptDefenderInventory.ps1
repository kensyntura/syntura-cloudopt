param([string]$Output='C:\CloudOpt\cloudopt-0.2.0-alpha\backend\data\m365_defender_live.json')
$ErrorActionPreference='Stop'
$Scopes=@('SecurityIncident.Read.All','SecurityAlert.Read.All')
Connect-MgGraph -Scopes $Scopes -NoWelcome
$ctx=Get-MgContext;if(!$ctx){throw 'Microsoft Graph context unavailable'}
function All([string]$Uri){$a=@();do{$p=Invoke-MgGraphRequest -Method GET -Uri $Uri;$a+=@($p.value);$Uri=$p.'@odata.nextLink'}while($Uri);return $a}
function Safe([string]$Name,[string]$Uri){try{$r=@(All $Uri);return [ordered]@{name=$Name;state='COLLECTED';rows=$r;reason=$null}}catch{$m=$_.Exception.Message;$state=if($m-match 'Forbidden|403|Authorization_RequestDenied|insufficient'){ 'PERMISSION_REQUIRED' }elseif($m-match 'license|Licensed|subscription'){ 'NOT_LICENSED' }elseif($m-match '404|Not Found'){ 'NOT_ENABLED_OR_EMPTY' }else{'NOT_COLLECTED'};return [ordered]@{name=$Name;state=$state;rows=@();reason=$m}}}
$Sets=@(
 Safe 'xdr_incidents' 'https://graph.microsoft.com/v1.0/security/incidents?$top=100'
 Safe 'security_alerts_v2' 'https://graph.microsoft.com/v1.0/security/alerts_v2?$top=100'
)
$Incidents=@(($Sets|Where-Object name -eq 'xdr_incidents').rows);$Alerts=@(($Sets|Where-Object name -eq 'security_alerts_v2').rows)
$Result=[ordered]@{schema_version='1.0';source='LIVE_MICROSOFT_GRAPH';collected_at=(Get-Date).ToUniversalTime().ToString('o');tenant_id=$ctx.TenantId;account=$ctx.Account;collections=@($Sets|ForEach-Object{[ordered]@{name=$_.name;state=$_.state;rows=@($_.rows).Count;reason=$_.reason}});incidents=$Incidents;alerts=$Alerts}
New-Item -ItemType Directory -Force -Path (Split-Path $Output -Parent)|Out-Null;$Result|ConvertTo-Json -Depth 35|Set-Content $Output -Encoding UTF8
Write-Host "DEFENDER LIVE PASS | Incidents=$($Incidents.Count) Alerts=$($Alerts.Count)" -ForegroundColor Green
foreach($c in $Result.collections){Write-Host "$($c.name) | $($c.state) | rows=$($c.rows) | $($c.reason)"}
