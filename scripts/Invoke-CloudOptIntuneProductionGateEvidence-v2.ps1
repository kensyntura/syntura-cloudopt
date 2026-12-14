$ErrorActionPreference = "Stop"
$CloudOptRoot = "C:\CloudOpt\cloudopt-0.2.0-alpha"
$OutPath = Join-Path $CloudOptRoot "backend\data\m365_intune_production_gate_v2.json"
$Scopes = @("DeviceManagementServiceConfig.Read.All","DeviceManagementConfiguration.Read.All","DeviceManagementManagedDevices.Read.All")

Import-Module Microsoft.Graph.Authentication -ErrorAction Stop
Connect-MgGraph -Scopes $Scopes -NoWelcome

function Invoke-GraphProbe {
    param([string]$Uri,[switch]$SingleObject)
    try {
        $r = Invoke-MgGraphRequest -Method GET -Uri $Uri -OutputType PSObject
        if ($SingleObject) {
            if ($null -eq $r) { return @{state='ABSENT_VERIFIED';count=0;data=$null;reason='Authoritative API returned no object.'} }
            $obj = if ($r.PSObject.Properties.Name -contains 'value') { $r.value } else { $r }
            if ($null -eq $obj) { return @{state='ABSENT_VERIFIED';count=0;data=$null;reason='Authoritative API returned no object.'} }
            $id = [string]$obj.id
            $exp = [string]$obj.expirationDateTime
            $appleId = [string]$obj.appleIdentifier
            if ([string]::IsNullOrWhiteSpace($id) -and [string]::IsNullOrWhiteSpace($exp) -and [string]::IsNullOrWhiteSpace($appleId)) {
                return @{state='ABSENT_VERIFIED';count=0;data=$obj;reason='Authoritative API returned an unconfigured object.'}
            }
            return @{state='PRESENT_REVIEW_REQUIRED';count=1;data=$obj;reason='Capability is configured; control health must be evaluated from returned properties.'}
        }
        $items = @()
        if ($null -ne $r) {
            if ($r.PSObject.Properties.Name -contains 'value') { $items=@($r.value) } else { $items=@($r) }
        }
        if ($items.Count -eq 0) { return @{state='ABSENT_VERIFIED';count=0;data=@();reason='Authoritative API returned an empty collection.'} }
        return @{state='PRESENT_REVIEW_REQUIRED';count=$items.Count;data=$items;reason='Capability objects are present; control health must be evaluated from returned properties.'}
    } catch {
        $msg=$_.Exception.Message
        $state='COLLECTION_ERROR'
        if ($msg -match 'Forbidden|403|Authorization_RequestDenied|Insufficient privileges') {$state='PERMISSION_REQUIRED'}
        elseif ($msg -match 'NotFound|404') {$state='API_NOT_AVAILABLE'}
        return @{state=$state;count=0;data=$null;reason=$msg}
    }
}

function First-SuccessfulProbe {
    param([array]$Uris,[switch]$SingleObject)
    $attempts=@()
    foreach($u in $Uris){
        $p=Invoke-GraphProbe -Uri $u -SingleObject:$SingleObject
        $attempts += @{uri=$u;state=$p.state;reason=$p.reason}
        if($p.state -notin @('API_NOT_AVAILABLE','COLLECTION_ERROR')){ $p.attempts=$attempts; return $p }
    }
    $last=Invoke-GraphProbe -Uri $Uris[-1] -SingleObject:$SingleObject
    $last.attempts=$attempts
    return $last
}

$results=[ordered]@{}

# MT-1092: APNS is a singleton resource.
$apns=First-SuccessfulProbe -SingleObject -Uris @(
 'https://graph.microsoft.com/v1.0/deviceManagement/applePushNotificationCertificate',
 'https://graph.microsoft.com/beta/deviceManagement/applePushNotificationCertificate'
)
if($apns.state -eq 'PRESENT_REVIEW_REQUIRED' -and $apns.data){
    $expiry=$null
    try{$expiry=[datetimeoffset]$apns.data.expirationDateTime}catch{}
    if($expiry){
        $days=[math]::Floor(($expiry-[datetimeoffset]::UtcNow).TotalDays)
        $apns.days_remaining=$days
        $apns.state= if($days -gt 30){'PRESENT_HEALTHY'}else{'PRESENT_UNHEALTHY'}
        $apns.reason="APNS certificate is configured; $days day(s) remain until expiration."
    }
}
$results['CO-M365-END-MT-1092']=$apns

# MT-1093: Apple ADE / DEP. Preview endpoint may be required.
$ade=First-SuccessfulProbe -Uris @(
 'https://graph.microsoft.com/beta/deviceManagement/depOnboardingSettings',
 'https://graph.microsoft.com/beta/deviceManagement/deviceEnrollmentConfigurations'
)
$results['CO-M365-END-MT-1093']=$ade

# MT-1094: Apple VPP.
$vpp=First-SuccessfulProbe -Uris @(
 'https://graph.microsoft.com/beta/deviceAppManagement/vppTokens'
)
$results['CO-M365-END-MT-1094']=$vpp

# MT-1095: Android Enterprise tenant binding/status.
$android=First-SuccessfulProbe -SingleObject -Uris @(
 'https://graph.microsoft.com/beta/deviceManagement/androidManagedStoreAccountEnterpriseSettings'
)
if($android.state -eq 'PRESENT_REVIEW_REQUIRED' -and $android.data){
    $bind=[string]$android.data.bindStatus
    if($bind){
        $android.bind_status=$bind
        $android.state= if($bind -match 'bound|success|active'){'PRESENT_HEALTHY'}else{'PRESENT_UNHEALTHY'}
        $android.reason="Android Enterprise is configured; bindStatus=$bind."
    }
}
$results['CO-M365-END-MT-1095']=$android

# MT-1097: Certificate connectors. Dedicated inventory first, organization connector setting as documented fallback.
$cert=First-SuccessfulProbe -Uris @(
 'https://graph.microsoft.com/beta/deviceManagement/certificateConnectorDetails',
 'https://graph.microsoft.com/beta/deviceManagement/organization'
)
# Organization fallback may contain certificateConnectorSetting; classify absent only when explicitly null/missing.
if($cert.state -eq 'PRESENT_REVIEW_REQUIRED' -and $cert.data){
    $objects=@($cert.data)
    $settings=@($objects | ForEach-Object { $_.certificateConnectorSetting } | Where-Object { $null -ne $_ })
    if($cert.attempts[-1].uri -like '*/organization' -and $settings.Count -eq 0){
        $cert.state='ABSENT_VERIFIED'; $cert.count=0; $cert.reason='Organization endpoint returned no certificateConnectorSetting.'
    }
}
$results['CO-M365-END-MT-1097']=$cert

# MT-1102: Windows Feature Update policy inventory.
$wfu=First-SuccessfulProbe -Uris @(
 'https://graph.microsoft.com/beta/deviceManagement/windowsFeatureUpdateProfiles'
)
$results['CO-M365-END-MT-1102']=$wfu

$payload=[ordered]@{
 schema_version='2.0'
 collected_at=(Get-Date).ToUniversalTime().ToString('o')
 tenant_id=(Get-MgContext).TenantId
 account=(Get-MgContext).Account
 controls=$results
 policy=@{
  absent_verified_may_map_not_applicable=$true
  present_states_remain_in_scope=$true
  unknown_or_error_remains_in_scope=$true
  beta_endpoints_are_evidence_limited=$true
 }
}
$dir=Split-Path -Parent $OutPath
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$payload | ConvertTo-Json -Depth 50 | Set-Content -LiteralPath $OutPath -Encoding UTF8

Write-Host 'INTUNE PRODUCTION GATE V2 COLLECTION COMPLETE' -ForegroundColor Green
foreach($id in $results.Keys){$r=$results[$id]; Write-Host "$id | $($r.state) | count=$($r.count) | $($r.reason)"}
Write-Host "Snapshot: $OutPath"
