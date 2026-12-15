#requires -Version 5.1
# Entry point for stop-futurionyx.bat.
param(
    [string]$RepoRoot = (Split-Path -Parent $PSScriptRoot)
)

$ErrorActionPreference = 'Stop'
Write-Host '============================================================'
Write-Host '  Futurionyx - Stopping background services'
Write-Host '============================================================'
Write-Host ''

try {
    Import-Module (Join-Path $PSScriptRoot 'FuturionyxLauncher.psm1') -Force -ErrorAction Stop
} catch {
    Write-Host ('[FAIL] Could not load the launcher module: ' + $_.Exception.Message)
    exit 1
}

try {
    $result = Invoke-FuturionyxStop -RepoRoot $RepoRoot
    foreach ($line in @($result.Lines)) { Write-Host $line }
    exit ([int]$result.ExitCode)
} catch {
    Write-Host ('[FAIL] Unexpected stop error: ' + $_.Exception.Message)
    exit 1
}
