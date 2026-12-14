param(
    [string]$RuntimeRoot = "C:\CloudOpt\cloudopt-runtime\m365-r11"
)

$ErrorActionPreference = "Stop"

if ($PSVersionTable.PSVersion -lt [version]"7.4.0") {
    throw "PowerShell 7.4 or later is required."
}

$ModuleRoot = Join-Path $RuntimeRoot "Modules"

New-Item -ItemType Directory -Force -Path $ModuleRoot | Out-Null

Write-Host ""
Write-Host "Initializing CloudOpt isolated M365 runtime..." -ForegroundColor Cyan
Write-Host "Runtime: $RuntimeRoot"
Write-Host "PowerShell: $($PSVersionTable.PSVersion)"
Write-Host ""

$Modules = @(
    @{
        Name = "Maester"
        Version = "3.0.0"
        AllowPrerelease = $true
    },
    @{
        Name = "PnP.PowerShell"
        Version = "3.5.0"
        AllowPrerelease = $false
    }
)

foreach ($Module in $Modules) {

    $Name = $Module.Name
    $Version = $Module.Version

    $ExpectedPath = Join-Path $ModuleRoot "$Name\$Version"

    if (Test-Path -LiteralPath $ExpectedPath) {
        Write-Host "[FOUND] $Name $Version" -ForegroundColor Green
        continue
    }

    Write-Host "[INSTALL] $Name $Version" -ForegroundColor Yellow

    $Params = @{
        Name = $Name
        RequiredVersion = $Version
        Repository = "PSGallery"
        Path = $ModuleRoot
        Force = $true
        AcceptLicense = $true
    }

    if ($Module.AllowPrerelease) {
        $Params.AllowPrerelease = $true
    }

    Save-Module @Params
}

$Manifest = @{
    initialized_at = (Get-Date).ToUniversalTime().ToString("o")
    powershell = $PSVersionTable.PSVersion.ToString()
    module_root = $ModuleRoot

    modules = @(
        @{
            name = "Maester"
            version = "3.0.0"
        },
        @{
            name = "PnP.PowerShell"
            version = "3.5.0"
        }
    )

    policy = @{
        isolated_module_path = $true
        fail_on_version_drift = $true
        workload_connection_failures_are_not_control_failures = $true
    }
}

$Manifest |
    ConvertTo-Json -Depth 20 |
    Set-Content `
        -Path (Join-Path $RuntimeRoot "runtime-manifest.json") `
        -Encoding UTF8

Write-Host ""
Write-Host "CloudOpt isolated M365 runtime initialized." -ForegroundColor Green
Write-Host "Module root: $ModuleRoot" -ForegroundColor Cyan
Write-Host ""
