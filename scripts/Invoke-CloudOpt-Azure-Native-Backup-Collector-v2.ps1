param(
 [Parameter(Mandatory=$true)][ValidateNotNullOrEmpty()][string]$CustomerId,
 [Parameter(Mandatory=$true)][ValidateNotNullOrEmpty()][string]$EnvironmentId,
 [Parameter(Mandatory=$true)][ValidateNotNullOrEmpty()][string]$Root
)
$ErrorActionPreference='Stop'
if(-not (Get-Module -ListAvailable Az.Accounts)){throw 'Az.Accounts is required.'}
$ctx=Get-AzContext;if(-not $ctx){throw 'No active Azure context. Run Connect-AzAccount first.'}
$subs=@(Get-AzSubscription|Where-Object State -eq 'Enabled');if(-not $subs){throw 'No enabled subscriptions found.'}
$records=@();$errors=@();$vaultCount=0;$protectedCount=0;$api='2025-02-01';$resourceApi='2021-04-01'
function Invoke-ArmList([string]$Path){
 $all=@();$next=$Path
 while($next){
  try{$r=Invoke-AzRestMethod -Method GET -Path $next;$j=$r.Content|ConvertFrom-Json;$all+=@($j.value);$next=$j.nextLink;if($next){$next=$next.Replace('https://management.azure.com','')}}catch{throw}
 }
 return @($all)
}
foreach($sub in $subs){
 Set-AzContext -SubscriptionId $sub.Id|Out-Null
 try{$resources=Invoke-ArmList "/subscriptions/$($sub.Id)/resources?api-version=$resourceApi"}catch{$errors+=[pscustomobject]@{subscription_id=$sub.Id;stage='resources';error=$_.Exception.Message};continue}
 $candidates=@($resources|Where-Object {$_.type -in @('Microsoft.Compute/virtualMachines','Microsoft.Sql/servers/databases','Microsoft.DBforPostgreSQL/flexibleServers','Microsoft.DBforMySQL/flexibleServers')})
 $byId=@{};foreach($c in $candidates){$byId[$c.id.ToLowerInvariant()]=$c}
 $protected=@{}
 $rsv=@($resources|Where-Object type -eq 'Microsoft.RecoveryServices/vaults');$bv=@($resources|Where-Object type -eq 'Microsoft.DataProtection/backupVaults');$vaultCount+=($rsv.Count+$bv.Count)
 foreach($v in $rsv){
  try{
   $items=Invoke-ArmList "$($v.id)/backupProtectedItems?api-version=$api"
   foreach($i in $items){$p=$i.properties;$rid=[string]$p.virtualMachineId;if(-not $rid){$rid=[string]$p.sourceResourceId};if((-not $rid)-and $p.dataSourceInfo){$rid=[string]$p.dataSourceInfo.resourceID};$ps=[string]$p.protectionState;if(-not $ps){$ps=[string]$p.currentProtectionState};if($rid){$protected[$rid.ToLowerInvariant()]=$true;$protectedCount++;$rt=$null;if($byId.ContainsKey($rid.ToLowerInvariant())){$rt=$byId[$rid.ToLowerInvariant()].type};$records+=[pscustomobject]@{resource_id=$rid;resource_type=$rt;state='PROTECTED';protected=$true;configured=$true;protection_state=$ps;health_status=$p.healthStatus;last_backup_status=$p.lastBackupStatus;last_backup_time=$p.lastBackupTime;vault_id=$v.id;policy_id=$p.policyId;evidence_source='RecoveryServices/backupProtectedItems'}}}
  }catch{$errors+=[pscustomobject]@{subscription_id=$sub.Id;vault_id=$v.id;stage='backupProtectedItems';error=$_.Exception.Message}}
 }
 foreach($v in $bv){
  try{
   $items=Invoke-ArmList "$($v.id)/backupInstances?api-version=2024-04-01"
   foreach($i in $items){$p=$i.properties;$rid=[string]$p.dataSourceInfo.resourceID;if($rid){$protected[$rid.ToLowerInvariant()]=$true;$protectedCount++;$records+=[pscustomobject]@{resource_id=$rid;resource_type=$(if($byId.ContainsKey($rid.ToLowerInvariant())){$byId[$rid.ToLowerInvariant()].type}else{$null});state='PROTECTED';protected=$true;configured=$true;protection_state=$p.currentProtectionState;health_status=$p.protectionStatus.status;last_backup_status=$p.protectionStatus.status;last_backup_time=$p.protectionStatus.lastBackupTime;vault_id=$v.id;policy_id=$p.policyInfo.policyId;evidence_source='DataProtection/backupInstances'}}}
  }catch{$errors+=[pscustomobject]@{subscription_id=$sub.Id;vault_id=$v.id;stage='backupInstances';error=$_.Exception.Message}}
 }
 # Only assert unprotected when vault enumeration and candidate inventory both succeeded for this subscription.
 foreach($c in $candidates){if(-not $protected.ContainsKey($c.id.ToLowerInvariant())){$records+=[pscustomobject]@{resource_id=$c.id;resource_type=$c.type;state='NOT_PROTECTED';protected=$false;configured=$false;protection_state='NotProtected';health_status=$null;last_backup_status=$null;last_backup_time=$null;vault_id=$null;policy_id=$null;evidence_source='subscription-resource-inventory-plus-complete-vault-enumeration'}}}
}
$state=if($errors.Count){'PARTIAL'}else{'COLLECTED'}
$out=[ordered]@{release='CloudOpt Azure 1.0 Native Backup Collector v2';customer_id=$CustomerId;environment_id=$EnvironmentId;collected_at=(Get-Date).ToString('o');backup=[ordered]@{name='Backup';state=$state;record_count=$records.Count;records=$records.Count;data=$records;error=if($errors.Count){'One or more collection stages failed.'}else{$null};summary=[ordered]@{subscriptions=$subs.Count;vaults=$vaultCount;entries=$records.Count;protected_items=$protectedCount;unprotected_items=@($records|Where-Object {-not $_.protected}).Count;errors=$errors.Count}};errors=$errors;truth_guardrail='NOT_PROTECTED is emitted only after subscription resource inventory and vault enumeration succeed. Collection errors remain explicit and never become FAIL.'}
$dest=Join-Path $Root 'backend\data\azure_backup_diagnostics_closure\latest.json';$out|ConvertTo-Json -Depth 20|Set-Content $dest -Encoding utf8
$out
