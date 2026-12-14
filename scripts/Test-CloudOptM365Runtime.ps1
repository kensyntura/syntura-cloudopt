param([string]$RuntimeRoot = "C:\CloudOpt\cloudopt-runtime\m365-r11")
$ErrorActionPreference="Stop"
$moduleRoot=Join-Path $RuntimeRoot "Modules"
$env:PSModulePath=$moduleRoot
$expected=@{ Maester="3.0.0"; "PnP.PowerShell"="3.5.0" }
foreach($name in $expected.Keys){$m=Get-Module -ListAvailable -Name $name|Where-Object{$_.Version -eq [version]$expected[$name]}|Select-Object -First 1;if(!$m){throw "$name $($expected[$name]) missing from isolated runtime"};Import-Module $m.Path -Force}
$loaded=[AppDomain]::CurrentDomain.GetAssemblies()|Where-Object{$_.GetName().Name -match '^PnP'}|ForEach-Object{"$($_.GetName().Name)=$($_.GetName().Version)"}
Write-Host "R11 RUNTIME PASS PowerShell=$($PSVersionTable.PSVersion) Maester=$((Get-Module Maester).Version) PnP=$((Get-Module PnP.PowerShell).Version)" -ForegroundColor Green
$loaded|ForEach-Object{Write-Host $_}
