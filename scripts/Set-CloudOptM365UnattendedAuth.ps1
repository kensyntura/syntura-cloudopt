param(
    [Parameter(Mandatory)][string]$ClientId,
    [Parameter(Mandatory)][string]$TenantId,
    [Parameter(Mandatory)][string]$TenantDomain,
    [Parameter(Mandatory)][string]$CertificateThumbprint,
    [string]$CloudOptM365Root = "C:\CloudOpt\cloudopt-0.4.0-m365"
)
$ErrorActionPreference = "Stop"
$Thumbprint = $CertificateThumbprint.Replace(" ", "").ToUpperInvariant()
$Cert = Get-ChildItem Cert:\CurrentUser\My,Cert:\LocalMachine\My -ErrorAction SilentlyContinue |
    Where-Object Thumbprint -eq $Thumbprint | Sort-Object NotAfter -Descending | Select-Object -First 1
if (-not $Cert) { throw "Certificate $Thumbprint was not found in CurrentUser\\My or LocalMachine\\My." }
if (-not $Cert.HasPrivateKey) { throw "Certificate $Thumbprint does not have an accessible private key." }
if ($Cert.NotAfter -le (Get-Date)) { throw "Certificate $Thumbprint is expired." }
$ConfigDir = Join-Path $CloudOptM365Root "config"
New-Item -ItemType Directory -Force -Path $ConfigDir | Out-Null
$Auth = [ordered]@{
    SchemaVersion = "1.0"
    Mode = "Certificate"
    ClientId = $ClientId
    TenantId = $TenantId
    TenantDomain = $TenantDomain
    CertificateThumbprint = $Thumbprint
    CertificateSubject = $Cert.Subject
    CertificateNotAfter = $Cert.NotAfter.ToUniversalTime().ToString("o")
    Services = [ordered]@{ Graph=$true; Azure=$true; Exchange=$true; Compliance=$true; Teams=$true; SharePoint=$true; Dataverse=$false }
    CreatedAt = (Get-Date).ToUniversalTime().ToString("o")
}
$Path = Join-Path $ConfigDir "m365-unattended-auth.json"
$Auth | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $Path -Encoding UTF8
Write-Host "CloudOpt unattended M365 authentication configured." -ForegroundColor Green
Write-Host "Config: $Path"
Write-Host "Client ID: $ClientId"
Write-Host "Tenant ID: $TenantId"
Write-Host "Tenant domain: $TenantDomain"
Write-Host "Certificate: $Thumbprint"
Write-Host "Expires: $($Cert.NotAfter)"
