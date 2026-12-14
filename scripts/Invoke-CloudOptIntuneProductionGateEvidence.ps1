param([string]$Output='C:\CloudOpt\cloudopt-0.2.0-alpha\backend\data\m365_intune_gate_live.json')
$ErrorActionPreference='Stop'
$Scopes=@('DeviceManagementConfiguration.Read.All','DeviceManagementServiceConfig.Read.All','DeviceManagementApps.Read.All','DeviceManagementManagedDevices.Read.All')
Connect-MgGraph -Scopes $Scopes -NoWelcome
$ctx=Get-MgContext;if(!$ctx){throw 'Microsoft Graph context unavailable'}
function Probe([string]$Name,[string]$Uri){
 try{$r=Invoke-MgGraphRequest -Method GET -Uri $Uri;$rows=if($null-ne$r.value){@($r.value)}else{@($r)};return [ordered]@{name=$Name;state='COLLECTED';rows=$rows;reason=$null}}
 catch{$m=$_.Exception.Message;$s=if($m-match '403|Forbidden|denied|insufficient'){'PERMISSION_REQUIRED'}elseif($m-match '404|not found'){'API_NOT_AVAILABLE'}elseif($m-match 'license|subscription'){'NOT_LICENSED'}else{'COLLECTION_ERROR'};return [ordered]@{name=$Name;state=$s;rows=@();reason=$m}}
}
$sets=@(
 Probe 'apple_push_notification_certificate' 'https://graph.microsoft.com/v1.0/deviceManagement/applePushNotificationCertificate'
 Probe 'apple_dep_onboarding_settings' 'https://graph.microsoft.com/v1.0/deviceManagement/depOnboardingSettings'
 Probe 'apple_vpp_tokens' 'https://graph.microsoft.com/v1.0/deviceAppManagement/vppTokens'
 Probe 'android_device_owner_enrollment_profiles' 'https://graph.microsoft.com/v1.0/deviceManagement/androidDeviceOwnerEnrollmentProfiles'
 Probe 'certificate_connector_details' 'https://graph.microsoft.com/beta/deviceManagement/certificateConnectorDetails'
 Probe 'windows_feature_update_profiles' 'https://graph.microsoft.com/beta/deviceManagement/windowsFeatureUpdateProfiles'
)
function One([string]$name){return $sets|Where-Object name -eq $name|Select-Object -First 1}
function DecidePresence($set,[scriptblock]$Healthy){
 if($set.state-ne'COLLECTED'){return [ordered]@{state=$set.state;count=0;healthy=$null;reason=$set.reason}}
 $rows=@($set.rows);if($rows.Count-eq0){return [ordered]@{state='ABSENT_VERIFIED';count=0;healthy=$null;reason='Authoritative API returned an empty collection.'}}
 $ok=& $Healthy $rows;return [ordered]@{state=if($ok){'PRESENT_HEALTHY'}else{'PRESENT_REVIEW_REQUIRED'};count=$rows.Count;healthy=[bool]$ok;reason='Authoritative API returned capability objects.'}
}
$now=[datetime]::UtcNow
$apns=One 'apple_push_notification_certificate';$apnsRows=@($apns.rows);$apnsDecision=if($apns.state-ne'COLLECTED'){@{state=$apns.state;count=0;healthy=$null;reason=$apns.reason}}elseif($apnsRows.Count-eq0){@{state='ABSENT_VERIFIED';count=0;healthy=$null;reason='Authoritative APNS API returned no certificate.'}}else{$x=$apnsRows[0];$exp=$null;try{$exp=[datetime]$x.expirationDateTime}catch{};$ok=$exp-and(($exp.ToUniversalTime()-$now).TotalDays-gt30);@{state=if($ok){'PRESENT_HEALTHY'}else{'PRESENT_REVIEW_REQUIRED'};count=1;healthy=[bool]$ok;expiration_date_time=$x.expirationDateTime;reason='APNS certificate returned by authoritative API.'}}
$dep=DecidePresence (One 'apple_dep_onboarding_settings') {param($rows) foreach($x in $rows){$e=$null;try{$e=[datetime]$x.tokenExpirationDateTime}catch{};if(!$e-or(($e.ToUniversalTime()-$now).TotalDays-le30)){return $false}};return $true}
$vpp=DecidePresence (One 'apple_vpp_tokens') {param($rows) foreach($x in $rows){$e=$null;try{$e=[datetime]$x.expirationDateTime}catch{};if(($x.state-and([string]$x.state-ne'valid'))-or!$e-or(($e.ToUniversalTime()-$now).TotalDays-le30)){return $false}};return $true}
$android=DecidePresence (One 'android_device_owner_enrollment_profiles') {param($rows) return $true}
$cert=DecidePresence (One 'certificate_connector_details') {param($rows) foreach($x in $rows){if(([string]$x.status)-match 'error|inactive|unhealthy'){return $false}};return $true}
$win=DecidePresence (One 'windows_feature_update_profiles') {param($rows) foreach($x in $rows){if([string]::IsNullOrWhiteSpace([string]$x.featureUpdateVersion)){return $false}};return $true}
$controls=[ordered]@{
 'CO-M365-END-MT-1092'=$apnsDecision
 'CO-M365-END-MT-1093'=$dep
 'CO-M365-END-MT-1094'=$vpp
 'CO-M365-END-MT-1095'=$android
 'CO-M365-END-MT-1097'=$cert
 'CO-M365-END-MT-1102'=$win
}
$r=[ordered]@{schema_version='1.0';source='LIVE_MICROSOFT_GRAPH_INTUNE';tenant_id=$ctx.TenantId;account=$ctx.Account;collected_at=(Get-Date).ToUniversalTime().ToString('o');controls=$controls;collections=@($sets|%{[ordered]@{name=$_.name;state=$_.state;rows=@($_.rows).Count;reason=$_.reason}})}
New-Item -ItemType Directory -Force -Path (Split-Path $Output -Parent)|Out-Null;$r|ConvertTo-Json -Depth 30|Set-Content $Output -Encoding UTF8
Write-Host 'INTUNE PRODUCTION GATE COLLECTION COMPLETE' -ForegroundColor Green
foreach($id in $controls.Keys){$x=$controls[$id];Write-Host "$id | $($x.state) | count=$($x.count) | healthy=$($x.healthy) | $($x.reason)"}
