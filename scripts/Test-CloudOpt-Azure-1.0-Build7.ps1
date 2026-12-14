$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'
$Tsx=Join-Path $Root 'frontend\src\components\azure\AzureProvider.tsx';$Css=Join-Path $Root 'frontend\src\components\azure\azure-provider.css'
if(!(Test-Path $Tsx) -or !(Test-Path $Css)){throw 'Build 7 frontend payload missing'}
$t=Get-Content $Tsx -Raw
foreach($needle in @('CLOUDOPT AZURE 1.0','Resolved evidence coverage','Evidence-assisted coverage','Confirmed findings','Verification required','Framework assurance','Connect Azure')){if($t -notlike "*$needle*"){throw "Build 7 GUI gate missing: $needle"}}
if($t -like '*client_secret*'){throw 'Client secret must not be present in AzureProvider.tsx'}
$Gate=Get-Content (Join-Path $Root 'backend\data\cloudopt_integrity_gate\latest.json') -Raw|ConvertFrom-Json
if($Gate.technical.catalogue -ne 4144){throw 'Build 7 catalogue gate failed'};if(-not $Gate.reconciled){throw 'Build 7 integrity reconciliation failed'}
$Intel=Get-Content (Join-Path $Root 'backend\data\cloudopt_customer_intelligence\latest.json') -Raw|ConvertFrom-Json
if(-not $Intel.reconciled){throw 'Build 7 customer intelligence reconciliation failed'}
Push-Location (Join-Path $Root 'frontend');try{npm run build;if($LASTEXITCODE){throw 'Frontend production build failed'}}finally{Pop-Location}
Write-Host 'CLOUDOPT AZURE 1.0 BUILD 7 CUSTOMER GUI VALIDATION PASS' -ForegroundColor Green
