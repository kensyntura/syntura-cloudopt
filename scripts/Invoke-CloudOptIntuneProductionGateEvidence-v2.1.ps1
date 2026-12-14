$ErrorActionPreference = 'Stop'
$CloudOptRoot = 'C:\CloudOpt\cloudopt-0.2.0-alpha'
$OutPath = Join-Path $CloudOptRoot 'backend\data\m365_intune_production_gate_v21.json'
$Scopes = @('DeviceManagementServiceConfig.Read.All','DeviceManagementConfiguration.Read.All','DeviceManagementManagedDevices.Read.All')
Import-Module Microsoft.Graph.Authentication -ErrorAction Stop
Connect-MgGraph -Scopes $Scopes -NoWelcome

function Probe {
  param([string]$Uri,[switch]$Single)
  try {
    $r = Invoke-MgGraphRequest -Method GET -Uri $Uri -OutputType PSObject
    if ($Single) {
      $o = if ($r.PSObject.Properties.Name -contains 'value') { $r.value } else { $r }
      if ($null -eq $o) { return @{state='ABSENT_VERIFIED';count=0;data=$null;reason='Authoritative API returned no object.'} }
      return @{state='PRESENT_REVIEW_REQUIRED';count=1;data=$o;reason='Authoritative API returned a configured object.'}
    }
    $v = if ($r.PSObject.Properties.Name -contains 'value') { @($r.value) } else { @($r) }
    if ($v.Count -eq 0) { return @{state='ABSENT_VERIFIED';count=0;data=@();reason='Authoritative API returned an empty collection.'} }
    return @{state='PRESENT_REVIEW_REQUIRED';count=$v.Count;data=$v;reason='Authoritative API returned configured objects.'}
  } catch {
    $m=$_.Exception.Message
    $s='COLLECTION_ERROR'
    if ($m -match 'Forbidden|403|Insufficient privileges|Authorization_RequestDenied') {$s='PERMISSION_REQUIRED'}
    elseif ($m -match 'NotFound|404') {$s='API_NOT_AVAILABLE'}
    return @{state=$s;count=0;data=$null;reason=$m}
  }
}

$results=[ordered]@{}

# APNS - preserve explained API limitation if unavailable.
$apns=Probe -Single -Uri 'https://graph.microsoft.com/v1.0/deviceManagement/applePushNotificationCertificate'
if($apns.state -eq 'API_NOT_AVAILABLE') { $apns=Probe -Single -Uri 'https://graph.microsoft.com/beta/deviceManagement/applePushNotificationCertificate' }
if($apns.state -eq 'PRESENT_REVIEW_REQUIRED' -and $apns.data.expirationDateTime){
  $expiry=[datetimeoffset]$apns.data.expirationDateTime
  $days=[math]::Floor(($expiry-[datetimeoffset]::UtcNow).TotalDays)
  $apns.days_remaining=$days
  $apns.state=if($days -gt 30){'PRESENT_HEALTHY'}else{'PRESENT_UNHEALTHY'}
  $apns.reason="APNS configured; $days day(s) remain until expiration."
}
$results['CO-M365-END-MT-1092']=$apns

# ADE/DEP
$results['CO-M365-END-MT-1093'] = Probe -Uri 'https://graph.microsoft.com/beta/deviceManagement/depOnboardingSettings'

# VPP
$results['CO-M365-END-MT-1094'] = Probe -Uri 'https://graph.microsoft.com/beta/deviceAppManagement/vppTokens'

# Android Enterprise: notBound is explicitly unhealthy/not configured, never healthy.
$android=Probe -Single -Uri 'https://graph.microsoft.com/beta/deviceManagement/androidManagedStoreAccountEnterpriseSettings'
if($android.state -eq 'PRESENT_REVIEW_REQUIRED'){
  $bind=[string]$android.data.bindStatus
  $android.bind_status=$bind
  if($bind -match '^bound$|success|active'){
    $android.state='PRESENT_HEALTHY'; $android.reason="Android Enterprise configured; bindStatus=$bind."
  } elseif($bind -match 'notBound|unbound|none|unknown|disabled') {
    $android.state='PRESENT_UNHEALTHY'; $android.reason="Android Enterprise object exists but is not bound; bindStatus=$bind."
  } else {
    $android.state='PRESENT_REVIEW_REQUIRED'; $android.reason="Android Enterprise object exists; bindStatus=$bind requires review."
  }
}
$results['CO-M365-END-MT-1095']=$android

# Certificate connectors: dedicated endpoint first. If it errors, query Intune organization and inspect certificateConnectorSetting.
$cert=Probe -Uri 'https://graph.microsoft.com/beta/deviceManagement/certificateConnectorDetails'
if($cert.state -in @('COLLECTION_ERROR','API_NOT_AVAILABLE')){
  $org=Probe -Uri 'https://graph.microsoft.com/beta/deviceManagement/organization'
  if($org.state -eq 'PRESENT_REVIEW_REQUIRED'){
    $settings=@($org.data | ForEach-Object { $_.certificateConnectorSetting } | Where-Object { $null -ne $_ })
    if($settings.Count -eq 0){
      $cert=@{state='ABSENT_VERIFIED';count=0;data=@();reason='Intune organization evidence contains no certificateConnectorSetting.';fallback='organization'}
    } else {
      $setting=$settings[0]
      $status=[string]$setting.status
      $last=[string]$setting.lastConnectorConnectionTime
      $ver=[string]$setting.connectorVersion
      $cert=@{state='PRESENT_REVIEW_REQUIRED';count=$settings.Count;data=$settings;reason="Certificate connector setting exists; status=$status version=$ver lastConnection=$last.";fallback='organization'}
      if($status -match 'success|healthy|connected|1'){$cert.state='PRESENT_HEALTHY'}
    }
  } elseif($org.state -eq 'PERMISSION_REQUIRED') { $cert=$org }
}
$results['CO-M365-END-MT-1097']=$cert

# Windows Feature Update
$results['CO-M365-END-MT-1102'] = Probe -Uri 'https://graph.microsoft.com/beta/deviceManagement/windowsFeatureUpdateProfiles'

$payload=[ordered]@{schema_version='2.1';collected_at=(Get-Date).ToUniversalTime().ToString('o');tenant_id=(Get-MgContext).TenantId;controls=$results;policy=@{not_applicable_requires_absent_verified=$true;present_unhealthy_remains_in_scope=$true;api_limitation_is_explained_but_not_pass_fail=$true}}
New-Item -ItemType Directory -Force -Path (Split-Path $OutPath -Parent) | Out-Null
$payload | ConvertTo-Json -Depth 50 | Set-Content -LiteralPath $OutPath -Encoding UTF8
Write-Host 'INTUNE PRODUCTION GATE V2.1 COLLECTION COMPLETE' -ForegroundColor Green
foreach($id in $results.Keys){$r=$results[$id];Write-Host "$id | $($r.state) | count=$($r.count) | $($r.reason)"}
Write-Host "Snapshot: $OutPath"
