param(
 [string]$Output="C:\CloudOpt\cloudopt-0.2.0-alpha\backend\data\m365_licensing_finops_live.json",
 [string]$PricingPath="C:\CloudOpt\cloudopt-0.2.0-alpha\backend\data\m365_pricing.json",
 [ValidateSet('D7','D30','D90','D180')][string]$Period='D90'
)
$ErrorActionPreference='Stop'
$Scopes=@('LicenseAssignment.Read.All','Reports.Read.All','User.Read.All')
Connect-MgGraph -Scopes $Scopes -NoWelcome
$ctx=Get-MgContext;if(!$ctx){throw 'Microsoft Graph context unavailable'}
$TempRoot=Join-Path $env:TEMP ('cloudopt-m365-reports-'+[guid]::NewGuid().ToString('N'));New-Item -ItemType Directory -Force -Path $TempRoot|Out-Null
function Get-All([string]$Uri){$a=@();do{$p=Invoke-MgGraphRequest -Method GET -Uri $Uri;$a+=@($p.value);$Uri=$p.'@odata.nextLink'}while($Uri);return $a}
function Get-UsageCsv([string]$Name,[string]$Function){
 $path=Join-Path $TempRoot ($Name+'.csv');$uri="https://graph.microsoft.com/v1.0/reports/$Function(period='$Period')"
 try{Invoke-MgGraphRequest -Method GET -Uri $uri -OutputFilePath $path|Out-Null;if(!(Test-Path $path)){throw 'Graph returned no report file'};$rows=@(Import-Csv -LiteralPath $path);return [ordered]@{name=$Name;state=if($rows.Count){'COLLECTED'}else{'COLLECTED_EMPTY'};rows=$rows;reason=$null}}
 catch{return [ordered]@{name=$Name;state='NOT_COLLECTED';rows=@();reason=$_.Exception.Message}}
}
function GetField($r,[string[]]$Names){foreach($n in $Names){$p=$r.PSObject.Properties[$n];if($p-and$p.Value){return [string]$p.Value}};return $null}
try{
$Skus=@((Invoke-MgGraphRequest -Method GET -Uri 'https://graph.microsoft.com/v1.0/subscribedSkus').value)
$Users=@(Get-All 'https://graph.microsoft.com/v1.0/users?$select=id,userPrincipalName,displayName,accountEnabled,assignedLicenses,assignedPlans&$top=999')
$Reports=@(
 Get-UsageCsv 'office365_active_users' 'getOffice365ActiveUserDetail'
 Get-UsageCsv 'm365_apps' 'getM365AppUserDetail'
 Get-UsageCsv 'teams' 'getTeamsUserActivityUserDetail'
 Get-UsageCsv 'exchange' 'getEmailActivityUserDetail'
 Get-UsageCsv 'onedrive' 'getOneDriveActivityUserDetail'
 Get-UsageCsv 'sharepoint' 'getSharePointActivityUserDetail'
)
try{$cp=Invoke-MgGraphRequest -Method GET -Uri "https://graph.microsoft.com/v1.0/copilot/reports/getMicrosoft365CopilotUsageUserDetail(period='$Period')";$Reports+=,[ordered]@{name='copilot';state=if(@($cp.value).Count){'COLLECTED'}else{'COLLECTED_EMPTY'};rows=@($cp.value);reason=$null}}catch{$Reports+=,[ordered]@{name='copilot';state='NOT_COLLECTED';rows=@();reason=$_.Exception.Message}}
$Pricing=@{};if(Test-Path $PricingPath){$Pricing=Get-Content $PricingPath -Raw|ConvertFrom-Json -AsHashtable};$Currency=if($Pricing.currency){$Pricing.currency}else{'USD'};$Prices=if($Pricing.skus){$Pricing.skus}else{@{}}
$SkuRows=@();foreach($s in $Skus){$part=[string]$s.skuPartNumber;$p=[int]($s.prepaidUnits.enabled??0);$c=[int]($s.consumedUnits??0);$a=[Math]::Max(0,$p-$c);$assigned=@($Users|?{@($_.assignedLicenses).skuId -contains $s.skuId}).Count;$class=if($part-match 'TRIAL'){'TRIAL'}elseif($part-match 'VIRAL'){'VIRAL'}elseif($part-match 'FREE'){'FREE'}elseif($part-match 'DEV'){'DEVELOPER'}elseif($part-match 'SANDBOX|PARTNER'){'PARTNER_SANDBOX'}else{'PAID_COMMERCIAL'};$price=$null;if($Prices.ContainsKey($part)){$price=$Prices[$part].monthly_unit_price};$SkuRows+=[ordered]@{sku_part_number=$part;classification=$class;purchased=$p;consumed=$c;available=$a;assigned_users=$assigned;service_plans=@($s.servicePlans).Count;utilization_pct=if($p){[Math]::Round(100*$c/$p,2)}else{0};monthly_unit_price=$price;currency=$Currency;annual_unassigned_capacity_value=if($null-ne$price){[Math]::Round($a*[double]$price*12,2)}else{$null}}}
$Index=@{};foreach($r in $Reports){foreach($row in @($r.rows)){$upn=GetField $row @('User Principal Name','userPrincipalName','UserPrincipalName');if($upn){$key=$upn.ToLowerInvariant();if(!$Index.ContainsKey($key)){$Index[$key]=@{}};$Index[$key][$r.name]=@{last_activity=(GetField $row @('Last Activity Date','lastActivityDate','Last Activation Date','lastActivationDate'));evidence=$true}}}}
$UserRows=@();foreach($u in $Users){$key=([string]$u.userPrincipalName).ToLowerInvariant();$features=[ordered]@{};foreach($r in $Reports){if($Index.ContainsKey($key)-and$Index[$key].ContainsKey($r.name)){$features[$r.name]=$Index[$key][$r.name]}else{$features[$r.name]=@{last_activity=$null;evidence=$false;report_state=$r.state}}};$assigned=@($u.assignedLicenses);$plans=@($u.assignedPlans);$UserRows+=[ordered]@{id=$u.id;display_name=$u.displayName;user_principal_name=$u.userPrincipalName;account_enabled=[bool]$u.accountEnabled;assigned_sku_count=$assigned.Count;enabled_plan_count=@($plans|?{$_.capabilityStatus-eq'Enabled'}).Count;assigned_sku_ids=@($assigned|%{[string]$_.skuId});features=$features}}
$Feature=@($Reports|%{[ordered]@{feature=$_.name;state=$_.state;rows=@($_.rows).Count;reason=$_.reason}})
$Result=[ordered]@{schema_version='2.2';collected_at=(Get-Date).ToUniversalTime().ToString('o');source='LIVE_MICROSOFT_GRAPH';tenant_id=$ctx.TenantId;account=$ctx.Account;period=$Period;sku_count=$SkuRows.Count;user_count=$Users.Count;currency=$Currency;pricing_configured=($Prices.Count-gt0);skus=$SkuRows;feature_utilization=$Feature;users=$UserRows;guardrails=@('Absent report evidence is UNKNOWN, never zero usage.','Free, viral, trial, developer and partner sandbox capacity is excluded from paid savings claims.','No monetary savings without explicit pricing.','No reclaim or downgrade recommendation without usage and entitlement evidence.')}
New-Item -ItemType Directory -Force -Path (Split-Path $Output -Parent)|Out-Null;$Result|ConvertTo-Json -Depth 40|Set-Content $Output -Encoding UTF8
Write-Host "FEATURE UTILIZATION CSV PASS | SKUs=$($Result.sku_count) Users=$($Result.user_count) Reports=$(@($Feature|?{$_.state-eq'COLLECTED'}).Count)/$($Feature.Count) Pricing=$($Result.pricing_configured)" -ForegroundColor Green
$Feature|Format-Table feature,state,rows,reason -Wrap -AutoSize
}finally{Remove-Item $TempRoot -Recurse -Force -ErrorAction SilentlyContinue}
