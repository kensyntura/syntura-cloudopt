$ErrorActionPreference = 'Stop'
$Root = 'C:\CloudOpt\cloudopt-0.2.0-alpha'
$Engine = Join-Path $Root 'backend\app\azure_production_evidence\engine.py'
$Semantic = Join-Path $Root 'backend\app\azure_production_evidence\semantic_enrichment.py'
$Registry = Join-Path $Root 'backend\data\azure_authoritative_semantics\definitions.json'
foreach ($p in @($Engine,$Semantic,$Registry)) { if (-not (Test-Path $p)) { throw "Missing: $p" } }
$python = Join-Path $Root 'backend\.venv\Scripts\python.exe'
& $python -m py_compile $Engine $Semantic
if ($LASTEXITCODE -ne 0) { throw 'Python compile failed' }
$e = Get-Content $Engine -Raw
if ($e -notmatch 'Authoritative Semantic Enrichment') { throw 'Release marker missing' }
if ($e -notmatch 'load_semantic_registry') { throw 'Semantic registry integration missing' }
$r = Get-Content $Registry -Raw | ConvertFrom-Json
if ($r.schema -ne 'cloudopt.azure.authoritative-semantic-enrichment.v1') { throw 'Semantic schema mismatch' }
Write-Host 'CLOUDOPT AZURE AUTHORITATIVE SEMANTIC ENRICHMENT STATIC PASS' -ForegroundColor Green
Write-Host 'STATIC VALIDATION PASS' -ForegroundColor Green
