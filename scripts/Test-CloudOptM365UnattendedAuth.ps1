param([string]$CloudOptRoot="C:\CloudOpt\cloudopt-0.2.0-alpha",[string]$CloudOptM365Root="C:\CloudOpt\cloudopt-0.4.0-m365")
$ErrorActionPreference="Stop"
$AuthPath=Join-Path $CloudOptM365Root "config\m365-unattended-auth.json"
if(-not(Test-Path $AuthPath)){throw "Missing $AuthPath"}
$Auth=Get-Content $AuthPath -Raw|ConvertFrom-Json
$Print=[ordered]@{mode=$Auth.Mode;client_id=$Auth.ClientId;tenant_id=$Auth.TenantId;tenant_domain=$Auth.TenantDomain;certificate=$Auth.CertificateThumbprint}
$Print|ConvertTo-Json
$Thumb=([string]$Auth.CertificateThumbprint).Replace(" ","").ToUpperInvariant()
$Cert=Get-ChildItem Cert:\CurrentUser\My,Cert:\LocalMachine\My -ErrorAction SilentlyContinue|Where-Object Thumbprint -eq $Thumb|Select-Object -First 1
if(-not $Cert){throw "Certificate not found"}
if(-not $Cert.HasPrivateKey){throw "Private key unavailable"}
if($Cert.NotAfter -le (Get-Date)){throw "Certificate expired"}
$Runner=Join-Path $CloudOptM365Root "scripts\Invoke-CloudOptM365Complete.ps1"
$Errors=$null;$Tokens=$null
[System.Management.Automation.Language.Parser]::ParseFile($Runner,[ref]$Tokens,[ref]$Errors)|Out-Null
if($Errors.Count){$Errors|Format-List;throw "Runner parse failed"}
Write-Host "UNATTENDED AUTH CONFIG PASS" -ForegroundColor Green
Write-Host "Runner parse: PASS"
Write-Host "Certificate private key: PASS"
Write-Host "Certificate expires: $($Cert.NotAfter)"
