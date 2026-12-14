$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$Collector=Join-Path $Root 'scripts\Invoke-CloudOpt-Azure-Native-Backup-Collector-v2.ps1'
if(-not(Test-Path $Collector)){throw "Missing: $Collector"};$s=Get-Content $Collector -Raw
foreach($m in @('RecoveryServices/backupProtectedItems','DataProtection/backupInstances','subscription-resource-inventory-plus-complete-vault-enumeration','truth_guardrail')){if($s -notmatch [regex]::Escape($m)){throw "Missing marker: $m"}}
[scriptblock]::Create($s)|Out-Null
Write-Host 'CLOUDOPT AZURE NATIVE BACKUP COLLECTOR V2 STATIC PASS' -ForegroundColor Green;Write-Host 'STATIC VALIDATION PASS' -ForegroundColor Green
