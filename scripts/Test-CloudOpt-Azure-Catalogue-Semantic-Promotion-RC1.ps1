$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha'
$builder=Join-Path $Root 'scripts\New-CloudOpt-Azure-Catalogue-Semantic-Promotion-RC1.ps1';$adapter=Join-Path $Root 'backend\app\services\cloudopt_catalogue_semantic_promotion_rc1.py'
if(-not(Test-Path $builder)){throw 'Missing manifest builder'};if(-not(Test-Path $adapter)){throw 'Missing Python adapter'}
[scriptblock]::Create((Get-Content $builder -Raw))|Out-Null
$txt=Get-Content $adapter -Raw
foreach($x in @('control_id','PARTIAL','NOT_APPLICABLE','SEMANTIC_NOT_APPLICABLE','applied')){if($txt -notmatch $x){throw "Adapter missing: $x"}}
if($txt -match 'state.?.?=.?.?PASS|state.?.?=.?.?FAIL'){throw 'Adapter must not create PASS or FAIL'}
Write-Host 'CLOUDOPT AZURE CATALOGUE SEMANTIC PROMOTION RC1 STATIC PASS' -ForegroundColor Green
Write-Host 'EXACT-ID AND TRUTH-GUARDRAIL VALIDATION PASS' -ForegroundColor Green
Write-Host 'STATIC VALIDATION PASS' -ForegroundColor Green
