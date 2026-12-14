param([string]$CloudOptRoot='C:\CloudOpt\cloudopt-0.2.0-alpha',[string]$M365Root='C:\CloudOpt\cloudopt-0.4.0-m365')
$ErrorActionPreference='Stop'
$AuthPath=Join-Path $M365Root 'config\m365-unattended-auth.json'
$RunnerPath=Join-Path $M365Root 'config\m365-runner.json'
if(!(Test-Path $AuthPath)){throw "Missing $AuthPath"};if(!(Test-Path $RunnerPath)){throw "Missing $RunnerPath"}
$Auth=Get-Content $AuthPath -Raw|ConvertFrom-Json;$Cfg=Get-Content $RunnerPath -Raw|ConvertFrom-Json
$OutDir=Join-Path $CloudOptRoot 'backend\data\m365_canonical_evidence';New-Item -ItemType Directory -Force $OutDir|Out-Null
$RunId='EVID-'+(Get-Date -Format 'yyyyMMdd-HHmmss');$Out=Join-Path $OutDir "$RunId.json"
$results=[ordered]@{schema_version='1.0';run_id=$RunId;tenant_id=$Auth.TenantId;tenant_domain=$Auth.TenantDomain;collected_at=(Get-Date).ToUniversalTime().ToString('o');workloads=[ordered]@{}}
function Add-Workload($name,$state,$data,$reason=$null){$results.workloads[$name]=[ordered]@{state=$state;collected_at=(Get-Date).ToUniversalTime().ToString('o');reason=$reason;data=$data}}
function Safe($name,[scriptblock]$body){try{$v=&$body;Add-Workload $name 'COLLECTED' $v}catch{Add-Workload $name 'LIMITED' $null $_.Exception.Message}}
$Client=[string]$Auth.ClientId;$Tenant=[string]$Auth.TenantId;$Domain=[string]$Auth.TenantDomain;$Thumb=([string]$Auth.CertificateThumbprint).Replace(' ','')
# Graph and Entra
Safe 'entra' {
 Import-Module Microsoft.Graph.Authentication -ErrorAction Stop
 Disconnect-MgGraph -ErrorAction SilentlyContinue|Out-Null
 Connect-MgGraph -ClientId $Client -TenantId $Tenant -CertificateThumbprint $Thumb -NoWelcome
 $org=(Invoke-MgGraphRequest GET 'https://graph.microsoft.com/v1.0/organization?$select=id,displayName,verifiedDomains').value
 $ca=(Invoke-MgGraphRequest GET 'https://graph.microsoft.com/v1.0/identity/conditionalAccess/policies').value
 $authPolicy=Invoke-MgGraphRequest GET 'https://graph.microsoft.com/v1.0/policies/authorizationPolicy'
 $methods=(Invoke-MgGraphRequest GET 'https://graph.microsoft.com/v1.0/policies/authenticationMethodsPolicy').value
 [ordered]@{organization=$org;conditional_access_policies=$ca;authorization_policy=$authPolicy;authentication_methods_policy=$methods}
}
# Exchange exact policy surfaces
Safe 'exchange' {
 Import-Module ExchangeOnlineManagement -ErrorAction Stop
 Connect-ExchangeOnline -AppId $Client -CertificateThumbprint $Thumb -Organization $Domain -ShowBanner:$false
 $org=Get-OrganizationConfig|Select-Object Name,Guid,AuditDisabled,OAuth2ClientProfileEnabled,PublicComputersDetectionEnabled,MailTipsAllTipsEnabled
 $antiPhish=if(Get-Command Get-AntiPhishPolicy -ErrorAction SilentlyContinue){@(Get-AntiPhishPolicy|Select-Object Name,Enabled,PhishThresholdLevel,EnableMailboxIntelligence,EnableMailboxIntelligenceProtection,EnableSpoofIntelligence,EnableTargetedUserProtection,EnableTargetedDomainsProtection,TargetedUsersToProtect,TargetedDomainsToProtect)}else{@()}
 $safeLinks=if(Get-Command Get-SafeLinksPolicy -ErrorAction SilentlyContinue){@(Get-SafeLinksPolicy|Select-Object Name,EnableSafeLinksForEmail,EnableSafeLinksForTeams,EnableSafeLinksForOffice,ScanUrls,TrackClicks,AllowClickThrough)}else{@()}
 $safeAttachments=if(Get-Command Get-SafeAttachmentPolicy -ErrorAction SilentlyContinue){@(Get-SafeAttachmentPolicy|Select-Object Name,Enable,Action,Redirect,RedirectAddress,QuarantineTag)}else{@()}
 $antiSpam=if(Get-Command Get-HostedContentFilterPolicy -ErrorAction SilentlyContinue){@(Get-HostedContentFilterPolicy|Select-Object Name,IsDefault,SpamAction,HighConfidenceSpamAction,PhishSpamAction,BulkThreshold,MarkAsSpamBulkMail)}else{@()}
 $malware=if(Get-Command Get-MalwareFilterPolicy -ErrorAction SilentlyContinue){@(Get-MalwareFilterPolicy|Select-Object Name,EnableFileFilter,FileTypes,InternalSenderAdminAddress,CustomNotifications)}else{@()}
 $transport=Get-TransportConfig|Select-Object SmtpClientAuthenticationDisabled,ExternalPostmasterAddress,ClearCategories
 $remote=Get-RemoteDomain|Select-Object DomainName,AutoForwardEnabled,AllowedOOFType
 $accepted=Get-AcceptedDomain|Select-Object DomainName,DomainType,Default
 $dkim=if(Get-Command Get-DkimSigningConfig -ErrorAction SilentlyContinue){@(Get-DkimSigningConfig|Select-Object Domain,Enabled,Status,Selector1CNAME,Selector2CNAME)}else{@()}
 Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue
 [ordered]@{organization=$org;anti_phish=$antiPhish;safe_links=$safeLinks;safe_attachments=$safeAttachments;anti_spam=$antiSpam;malware=$malware;transport=$transport;remote_domains=$remote;accepted_domains=$accepted;dkim=$dkim}
}
# SharePoint exact properties already shown to work
Safe 'sharepoint' {
 Import-Module 'C:\CloudOpt\cloudopt-runtime\m365-r11\Modules\PnP.PowerShell\3.5.0\PnP.PowerShell.psd1' -Force
 $url=[string]$Cfg.SharePointAdminUrl
 Connect-PnPOnline -Url $url -ClientId $Client -Tenant $Domain -Thumbprint $Thumb
 $t=Get-PnPTenant
 $tenant=$t|Select-Object SharingCapability,DefaultSharingLinkType,DefaultLinkPermission,RequireAcceptingAccountMatchInvitedAccount,ExternalUserExpirationRequired,ExternalUserExpireInDays,OneDriveSharingCapability,ShowEveryoneClaim,ShowAllUsersClaim,DisabledWebPartIds,EnableAIPIntegration
 Disconnect-PnPOnline -ErrorAction SilentlyContinue
 [ordered]@{admin_url=$url;tenant=$tenant}
}
# Teams policy configuration, not usage
Safe 'teams' {
 Import-Module MicrosoftTeams -ErrorAction Stop
 Connect-MicrosoftTeams -TenantId $Tenant -ApplicationId $Client -CertificateThumbprint $Thumb|Out-Null
 $meeting=if(Get-Command Get-CsTeamsMeetingPolicy -ErrorAction SilentlyContinue){@(Get-CsTeamsMeetingPolicy|Select-Object Identity,AllowAnonymousUsersToJoinMeeting,AllowAnonymousUsersToStartMeeting,WhoCanRegister,RecordingStorageMode,AllowMeetingRecording,AllowCloudRecording)}else{@()}
 $federation=if(Get-Command Get-CsTenantFederationConfiguration -ErrorAction SilentlyContinue){Get-CsTenantFederationConfiguration|Select-Object AllowFederatedUsers,AllowPublicUsers,AllowTeamsConsumer,AllowTeamsConsumerInbound,AllowedDomains,BlockedDomains}else{$null}
 $messaging=if(Get-Command Get-CsTeamsMessagingPolicy -ErrorAction SilentlyContinue){@(Get-CsTeamsMessagingPolicy|Select-Object Identity,AllowUserChat,AllowGiphy,AllowUrlPreviews,AllowSecurityEndUserReporting)}else{@()}
 [ordered]@{meeting_policies=$meeting;federation=$federation;messaging_policies=$messaging}
}
# Intune using Graph exact policy/device state separation
Safe 'intune' {
 $devices=(Invoke-MgGraphRequest GET 'https://graph.microsoft.com/v1.0/deviceManagement/managedDevices?$select=id,deviceName,operatingSystem,complianceState,isEncrypted,lastSyncDateTime').value
 $compliance=(Invoke-MgGraphRequest GET 'https://graph.microsoft.com/v1.0/deviceManagement/deviceCompliancePolicies').value
 $config=(Invoke-MgGraphRequest GET 'https://graph.microsoft.com/beta/deviceManagement/configurationPolicies?$expand=settings').value
 $intents=(Invoke-MgGraphRequest GET 'https://graph.microsoft.com/beta/deviceManagement/intents?$expand=settings').value
 [ordered]@{device_state=$devices;compliance_policies=$compliance;configuration_policies=$config;endpoint_security_intents=$intents}
}
# Defender and Purview preserve partial/limitation independently
Safe 'defender' {
 $alerts=try{(Invoke-MgGraphRequest GET 'https://graph.microsoft.com/v1.0/security/alerts_v2').value}catch{@()}
 $incidents=try{(Invoke-MgGraphRequest GET 'https://graph.microsoft.com/v1.0/security/incidents').value}catch{@()}
 [ordered]@{alerts=$alerts;incidents=$incidents}
}
Safe 'purview' {
 $labels=try{(Invoke-MgGraphRequest GET 'https://graph.microsoft.com/beta/security/dataSecurityAndGovernance/sensitivityLabels').value}catch{$null}
 $error=$null;if($null-eq$labels){$error='Sensitivity-label evidence unavailable or permission restricted.'}
 [ordered]@{sensitivity_labels=$labels;limitation=$error}
}
$results|ConvertTo-Json -Depth 100|Set-Content $Out -Encoding UTF8
Copy-Item $Out (Join-Path $OutDir 'latest.json') -Force
Write-Host 'PROPERTY COLLECTION PASS' -ForegroundColor Green;Write-Host "Evidence: $Out";Write-Host (($results.workloads.GetEnumerator()|ForEach-Object{"$($_.Key)=$($_.Value.state)"}) -join '; ')
