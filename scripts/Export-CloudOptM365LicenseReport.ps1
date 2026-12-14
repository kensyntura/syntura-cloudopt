param([string]$Output='C:\CloudOpt\reports\m365-licensing')
$A='C:\CloudOpt\cloudopt-0.2.0-alpha\backend';Push-Location $A;try{& .\.venv\Scripts\python.exe -c "from pathlib import Path;from app.m365.license_optimizer_parity import export;print(export(Path(r'$Output')))"}finally{Pop-Location}
