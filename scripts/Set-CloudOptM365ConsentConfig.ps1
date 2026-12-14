param(
 [Parameter(Mandatory)][string]$ClientId,
 [Parameter(Mandatory)][string]$RedirectUri,
 [string]$ApplicationDisplayName="Syntura CloudOpt"
)
$ErrorActionPreference="Stop"
$Path="C:\CloudOpt\cloudopt-0.2.0-alpha\backend\config\m365-consent.json"
New-Item -ItemType Directory -Force -Path (Split-Path $Path) | Out-Null
@{
 client_id=$ClientId; redirect_uri=$RedirectUri; application_display_name=$ApplicationDisplayName;
 authority_host="https://login.microsoftonline.com"; scope="https://graph.microsoft.com/.default"; state_ttl_minutes=15
}|ConvertTo-Json -Depth 10|Set-Content -LiteralPath $Path -Encoding UTF8
Write-Host "CloudOpt M365 consent configuration saved." -ForegroundColor Green
Write-Host "Config: $Path"
Write-Host "Redirect URI: $RedirectUri"
