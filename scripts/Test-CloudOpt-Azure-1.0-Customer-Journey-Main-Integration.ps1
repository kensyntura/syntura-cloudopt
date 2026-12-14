$ErrorActionPreference='Stop'
$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'
$Front=Join-Path $Root 'frontend'
$Main=Join-Path $Front 'src\main.tsx'
$Journey=Join-Path $Front 'src\components\customer-journey\CustomerJourney.tsx'
$MainText=Get-Content $Main -Raw
$JourneyText=Get-Content $Journey -Raw
if(-not $MainText.Contains("import CustomerJourney from './components/customer-journey/CustomerJourney';")){throw 'CustomerJourney import missing from main.tsx'}
if(-not $MainText.Contains("view = <CustomerJourney openAzure={() => setPage('Azure')} />;")){throw 'CustomerJourney route integration missing from main.tsx'}
if($MainText.Trim().StartsWith('export { default }')){throw 'main.tsx entry point was replaced incorrectly'}
if(-not $MainText.Contains("createRoot(document.getElementById('root')!).render")){throw 'React entry point missing'}
@('/api/azure/customer-workflow/customers','/api/azure/customer-workflow/environments','/api/azure/customer-workflow/preflight','/api/azure/customer-workflow/assessments/run','/api/azure/customer-workflow/assessments/history','/api/azure/customer-workflow/reports/generate')|ForEach-Object{if(-not $JourneyText.Contains($_)){throw "Missing workflow binding: $_"}}
Push-Location $Front
try{npm run build;if($LASTEXITCODE){throw 'Frontend production build failed'}}finally{Pop-Location}
Write-Host 'CLOUDOPT AZURE 1.0 CUSTOMER JOURNEY MAIN INTEGRATION VALIDATION PASS' -ForegroundColor Green
