param([string]$AssessmentPath)
$ErrorActionPreference='Stop';$Backend='C:\CloudOpt\cloudopt-0.2.0-alpha\backend';Push-Location $Backend
try{
 $code=if($AssessmentPath){"from pathlib import Path;from app.m365_federation.engine import run;d,p=run(Path(r'$AssessmentPath'));print('FEDERATION PASS',d['assessment_id'],d['summary']);print('PUBLICATION',p);print('HASH',d['publication_hash'])"}else{"from app.m365_federation.engine import run;d,p=run();print('FEDERATION PASS',d['assessment_id'],d['summary']);print('PUBLICATION',p);print('HASH',d['publication_hash'])"}
 & .\.venv\Scripts\python.exe -c $code
 if($LASTEXITCODE-ne0){throw 'Federation failed'}
}finally{Pop-Location}
