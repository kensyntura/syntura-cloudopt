$ErrorActionPreference = 'Stop'
$Frontend = 'C:\CloudOpt\cloudopt-0.2.0-alpha\frontend'
$Main = Join-Path $Frontend 'src\main.tsx'
$Azure = Join-Path $Frontend 'src\components\azure\AzureProvider.tsx'
$Style = Join-Path $Frontend 'src\style.css'
foreach ($File in @($Main,$Azure,$Style)) { if (-not (Test-Path $File)) { throw "Missing required file: $File" } }
$mainText = Get-Content $Main -Raw
$azureText = Get-Content $Azure -Raw
$styleText = Get-Content $Style -Raw
if ($mainText -match 'M365Orchestration|CustomerJourney|AWS|Microsoft 365') { throw 'Non-Azure product runtime remains in main.tsx' }
foreach ($Required in @('Overview','Connect Azure','Assessment','Findings','Optimization','Action Plan','Reports')) { if ($azureText -notmatch [regex]::Escape($Required)) { throw "Missing Azure navigation: $Required" } }
foreach ($Removed in @('Administration','All Providers','Customer portfolio','Microsoft 365')) { if ($azureText -match [regex]::Escape($Removed)) { throw "Unexpected multi-product label remains: $Removed" } }
if ($azureText -notmatch '/api/azure/live-state/summary') { throw 'Live Azure summary API contract missing' }
if ($azureText -notmatch 'Customer report pack' -or $azureText -notmatch 'In development') { throw 'Honest customer-report readiness treatment missing' }
if ($styleText -notmatch '#f4f7fb' -or $styleText -notmatch '\.azure-app') { throw 'Azure-only light-theme shell missing' }
Push-Location $Frontend
try { npm run build | Out-Host; if ($LASTEXITCODE -ne 0) { throw "Frontend build failed with exit code $LASTEXITCODE" } } finally { Pop-Location }
Write-Host ''
Write-Host 'CLOUDOPT AZURE-ONLY GUI REBUILD RC1 PASS' -ForegroundColor Green
Write-Host 'AZURE-ONLY NAVIGATION PASS'
Write-Host 'MULTI-PRODUCT REMOVAL PASS'
Write-Host 'LIVE AZURE API CONTRACT PASS'
Write-Host 'CUSTOMER REPORT HONESTY PASS'
Write-Host 'FRONTEND PRODUCTION BUILD PASS'
