param([string]$Output='C:\CloudOpt\cloudopt-0.2.0-alpha\backend\data\m365_production_gate_evidence.json')
$ErrorActionPreference='Stop'
$Scopes=@('Policy.Read.All','Directory.Read.All','DeviceManagementConfiguration.Read.All','DeviceManagementServiceConfig.Read.All')
Connect-MgGraph -Scopes $Scopes -NoWelcome
$ctx=Get-MgContext;if(!$ctx){throw 'Microsoft Graph context unavailable'}
function Req([string]$Name,[string]$Uri){try{$r=Invoke-MgGraphRequest -Method GET -Uri $Uri;$rows=if($null-ne$r.value){@($r.value)}else{@($r)};return [ordered]@{name=$Name;state='COLLECTED';rows=$rows;reason=$null}}catch{$m=$_.Exception.Message;$s=if($m-match '403|Forbidden|denied|insufficient'){'PERMISSION_REQUIRED'}elseif($m-match '404|not found'){'API_NOT_AVAILABLE'}elseif($m-match 'license|subscription'){'NOT_LICENSED'}else{'COLLECTION_ERROR'};return [ordered]@{name=$Name;state=$s;rows=@();reason=$m}}}
$sets=@(
 Req 'authorization_policy' 'https://graph.microsoft.com/v1.0/policies/authorizationPolicy'
 Req 'conditional_access' 'https://graph.microsoft.com/v1.0/identity/conditionalAccess/policies?$top=999'
 Req 'intune_device_configurations' 'https://graph.microsoft.com/v1.0/deviceManagement/deviceConfigurations?$top=999'
 Req 'intune_compliance_policies' 'https://graph.microsoft.com/v1.0/deviceManagement/deviceCompliancePolicies?$top=999'
 Req 'intune_managed_devices' 'https://graph.microsoft.com/v1.0/deviceManagement/managedDevices?$top=999'
)
$ca=@(($sets|Where-Object name -eq 'conditional_access').rows)
$auth=@(($sets|Where-Object name -eq 'authorization_policy').rows)|Select-Object -First 1
$config=@(($sets|Where-Object name -eq 'intune_device_configurations').rows)
$devices=@(($sets|Where-Object name -eq 'intune_managed_devices').rows)
function HasText($obj,[string[]]$terms){$t=$obj|ConvertTo-Json -Depth 20 -Compress;foreach($term in $terms){if($t-match [regex]::Escape($term)){return $true}};return $false}
$appleDevice=@($devices|Where-Object{([string]$_.operatingSystem)-match 'iOS|iPadOS|macOS'}).Count -gt 0
$androidDevice=@($devices|Where-Object{([string]$_.operatingSystem)-match 'Android'}).Count -gt 0
$windowsDevice=@($devices|Where-Object{([string]$_.operatingSystem)-match 'Windows'}).Count -gt 0
$cap=[ordered]@{
 APPLE_APNS=[ordered]@{configured=$appleDevice;evidence='Managed Apple device presence used as applicability signal; certificate health still requires dedicated service evidence.'}
 APPLE_ADE=[ordered]@{configured=(HasText $config @('apple','ios','macos'));evidence='Intune configuration inventory contains Apple-related configuration.'}
 APPLE_VPP=[ordered]@{configured=(HasText $config @('vpp','appleVolumePurchase'));evidence='Intune configuration inventory contains VPP-related configuration.'}
 ANDROID_ENTERPRISE=[ordered]@{configured=$androidDevice;evidence='Managed Android device presence used as applicability signal.'}
 INTUNE_CERT_CONNECTOR=[ordered]@{configured=(HasText $config @('certificateConnector','scep','pkcs'));evidence='Configuration inventory contains certificate/SCEP/PKCS signals.'}
 WINDOWS_FEATURE_UPDATE=[ordered]@{configured=$windowsDevice;evidence='Managed Windows device presence; feature-update policy health requires direct policy evidence.'}
}
$controls=[ordered]@{}
$controls['CO-M365-ID-CISA-MS-AAD-5-4']=[ordered]@{state=if($sets[0].state-eq'COLLECTED'){'EVIDENCE_AVAILABLE'}else{$sets[0].state};source='authorization_policy';detail='Authorization policy collected for application-consent evaluation.'}
$controls['CO-M365-ID-EIDSCA-CP01']=[ordered]@{state=if($sets[0].state-eq'COLLECTED'){'DUPLICATE_EVIDENCE_AVAILABLE'}else{$sets[0].state};source='authorization_policy';detail='Same authorization-policy evidence can be mapped after semantic equivalence validation.'}
$controls['CO-M365-ID-MT-1021']=[ordered]@{state=if($sets[1].state-eq'COLLECTED'){'EVIDENCE_AVAILABLE'}else{$sets[1].state};source='conditional_access';detail='Conditional Access inventory collected; Security Defaults state still requires direct directory-policy evaluation before PASS/FAIL.'}
$controls['CO-M365-ID-MT-1049']=[ordered]@{state=if($sets[1].state-eq'COLLECTED'){'EVIDENCE_AVAILABLE'}else{$sets[1].state};source='conditional_access';detail='Conditional Access policies collected for user-risk/sign-in-risk policy evaluation.'}
$map=@{'CO-M365-END-MT-1092'='APPLE_APNS';'CO-M365-END-MT-1093'='APPLE_ADE';'CO-M365-END-MT-1094'='APPLE_VPP';'CO-M365-END-MT-1095'='ANDROID_ENTERPRISE';'CO-M365-END-MT-1097'='INTUNE_CERT_CONNECTOR';'CO-M365-END-MT-1102'='WINDOWS_FEATURE_UPDATE'}
foreach($id in $map.Keys){$k=$map[$id];$v=$cap[$k];$controls[$id]=[ordered]@{state=if($v.configured){'APPLICABLE_EVIDENCE_REQUIRED'}else{'NOT_APPLICABLE_EVIDENCE'};capability=$k;configured=[bool]$v.configured;detail=$v.evidence}}
$r=[ordered]@{schema_version='1.0';collected_at=(Get-Date).ToUniversalTime().ToString('o');tenant_id=$ctx.TenantId;account=$ctx.Account;collections=@($sets|ForEach-Object{[ordered]@{name=$_.name;state=$_.state;rows=@($_.rows).Count;reason=$_.reason}});capabilities=$cap;controls=$controls}
New-Item -ItemType Directory -Force -Path (Split-Path $Output -Parent)|Out-Null;$r|ConvertTo-Json -Depth 30|Set-Content $Output -Encoding UTF8
Write-Host 'PRODUCTION GATE EVIDENCE COLLECTION COMPLETE' -ForegroundColor Green
foreach($id in $controls.Keys){$x=$controls[$id];Write-Host "$id | $($x.state) | $($x.capability) | $($x.detail)"}
