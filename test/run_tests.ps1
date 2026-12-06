$ErrorActionPreference = "Continue"

$root = Split-Path $PSScriptRoot -Parent
$testDir = $PSScriptRoot
$results = @()

function Invoke-Suite {
    param(
        [string]$Service,
        [string]$File,
        [switch]$ExtraPytest
    )

    $testFile = Join-Path $testDir $File
    Write-Host ""
    Write-Host "===== $Service : $File =====" -ForegroundColor Cyan

    Push-Location (Join-Path $root $Service)
    try {
        if ($ExtraPytest) {
            uv run --with pytest python -m pytest $testFile -q
        } else {
            uv run python -m pytest $testFile -q
        }
        $code = $LASTEXITCODE
    } finally {
        Pop-Location
    }

    $script:results += [pscustomobject]@{
        Service  = $Service
        File     = $File
        ExitCode = $code
    }
}

Invoke-Suite -Service "travel-service"   -File "test_travel_service.py"
Invoke-Suite -Service "customer-service" -File "test_customer_service.py"
Invoke-Suite -Service "ai-service"       -File "test_ai_service.py" -ExtraPytest
Invoke-Suite -Service "travel-service"   -File "test_integration_live.py"

Write-Host ""
Write-Host "===== 汇总 =====" -ForegroundColor Green
$results | Format-Table -AutoSize

if (($results | Where-Object { $_.ExitCode -ne 0 }).Count -gt 0) {
    exit 1
}
