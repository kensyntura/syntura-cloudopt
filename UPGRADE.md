# CloudOpt 0.2.7 Validation Upgrade

This release starts the formal product-experience validation gate. It does not introduce real cloud collectors.

## Install
```powershell
$Zip = Get-ChildItem "$HOME\Downloads\*0.2.7*.zip" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
Expand-Archive -LiteralPath $Zip.FullName -DestinationPath "C:\CloudOpt\cloudopt-0.2.0-alpha" -Force
cd C:\CloudOpt\cloudopt-0.2.0-alpha\frontend
npm run build
cd ..
.\start-cloudopt.ps1
```

## Validate
With CloudOpt running:
```powershell
cd C:\CloudOpt\cloudopt-0.2.0-alpha
.\validate-0.2.7.ps1
```
Then complete the manual scope/isolation checks in `VALIDATION_GATE.md`.
