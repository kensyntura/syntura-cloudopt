param([string]$Output='C:\CloudOpt\cloudopt-0.2.0-alpha\backend\data\m365_intune_live.json')
$ErrorActionPreference='Stop'
$Scopes=@('DeviceManagementManagedDevices.Read.All','DeviceManagementConfiguration.Read.All','DeviceManagementServiceConfig.Read.All')
Connect-MgGraph -Scopes $Scopes -NoWelcome
$ctx=Get-MgContext;if(!$ctx){throw 'Microsoft Graph context unavailable'}
function All([string]$Uri){$a=@();do{$p=Invoke-MgGraphRequest -Method GET -Uri $Uri;$a+=@($p.value);$Uri=$p.'@odata.nextLink'}while($Uri);return $a}
function Safe([string]$Name,[string]$Uri){try{return @{name=$Name;state='COLLECTED';rows=@(All $Uri);reason=$null}}catch{return @{name=$Name;state='NOT_COLLECTED';rows=@();reason=$_.Exception.Message}}}
$sets=@(
 Safe 'managed_devices' 'https://graph.microsoft.com/v1.0/deviceManagement/managedDevices?$top=999'
 Safe 'compliance_policies' 'https://graph.microsoft.com/v1.0/deviceManagement/deviceCompliancePolicies'
 Safe 'device_configurations' 'https://graph.microsoft.com/v1.0/deviceManagement/deviceConfigurations'
 Safe 'autopilot_devices' 'https://graph.microsoft.com/v1.0/deviceManagement/windowsAutopilotDeviceIdentities?$top=999'
)
$devices=@(($sets|? name -eq 'managed_devices').rows);$now=Get-Date;$rows=@();foreach($d in $devices){$last=$null;try{$last=[datetime]$d.lastSyncDateTime}catch{};$age=if($last){[int](($now.ToUniversalTime()-$last.ToUniversalTime()).TotalDays)}else{$null};$rows+=[ordered]@{id=$d.id;device_name=$d.deviceName;user_principal_name=$d.userPrincipalName;operating_system=$d.operatingSystem;os_version=$d.osVersion;compliance_state=$d.complianceState;management_agent=$d.managementAgent;managed_device_owner_type=$d.managedDeviceOwnerType;enrolled_date_time=$d.enrolledDateTime;last_sync_date_time=$d.lastSyncDateTime;last_sync_age_days=$age;encrypted=$d.isEncrypted;azure_ad_registered=$d.azureADRegistered;device_registration_state=$d.deviceRegistrationState}}
$Result=[ordered]@{schema_version='1.0';source='LIVE_MICROSOFT_GRAPH';collected_at=(Get-Date).ToUniversalTime().ToString('o');tenant_id=$ctx.TenantId;account=$ctx.Account;collections=@($sets|%{[ordered]@{name=$_.name;state=$_.state;rows=@($_.rows).Count;reason=$_.reason}});devices=$rows;compliance_policies=@(($sets|? name -eq 'compliance_policies').rows);device_configurations=@(($sets|? name -eq 'device_configurations').rows);autopilot_devices=@(($sets|? name -eq 'autopilot_devices').rows)}
New-Item -ItemType Directory -Force -Path (Split-Path $Output -Parent)|Out-Null;$Result|ConvertTo-Json -Depth 30|Set-Content $Output -Encoding UTF8;Write-Host "INTUNE LIVE PASS | Devices=$($rows.Count) CompliancePolicies=$($Result.compliance_policies.Count) Configurations=$($Result.device_configurations.Count) Autopilot=$($Result.autopilot_devices.Count)" -ForegroundColor Green;$Result.collections|Format-Table name,state,rows,reason -Wrap -AutoSize
