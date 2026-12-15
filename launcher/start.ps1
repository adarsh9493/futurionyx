#requires -Version 5.1
# Background entry point for start-futurionyx.bat (launched hidden).
param(
    [string]$RepoRoot = (Split-Path -Parent $PSScriptRoot),
    [switch]$NoBrowser,
    [switch]$NoReportUi
)

$ErrorActionPreference = 'Stop'
$modulePath = Join-Path $PSScriptRoot 'FuturionyxLauncher.psm1'
try {
    Import-Module $modulePath -Force -ErrorAction Stop
} catch {
    try {
        $fallbackDir = Join-Path ([System.IO.Path]::GetTempPath()) 'Futurionyx'
        New-Item -ItemType Directory -Path $fallbackDir -Force -ErrorAction SilentlyContinue | Out-Null
        $report = Join-Path $fallbackDir ('launcher-module-error-' + $PID + '.txt')
        [System.IO.File]::WriteAllText($report, ("Futurionyx launcher module failed to load:`r`n" + $_.Exception.Message + "`r`n" + $_.ScriptStackTrace), (New-Object System.Text.UTF8Encoding($false)))
        Start-Process -FilePath 'notepad.exe' -ArgumentList ('"' + $report + '"') | Out-Null
    } catch { }
    exit 1
}

try {
    $options = @{}
    if ($NoBrowser) { $options['OpenBrowser'] = $false }
    if ($NoReportUi) { $options['OpenReport'] = { param($path) }.GetNewClosure() }
    $result = Invoke-FuturionyxStart -RepoRoot $RepoRoot -Options $options
    exit ([int]$result.ExitCode)
} catch {
    $message = [string]$_.Exception.Message
    $details = @($message, [string]$_.ScriptStackTrace)
    try {
        $context = Resolve-FuturionyxLogContext -RepoRoot $RepoRoot
        $report = New-FuturionyxErrorReport -RepoRoot $RepoRoot -Context $context -Title 'Unexpected launcher error' -Message $message -Details $details
        if ($report.Written -and $report.ReportPath) {
            Show-FuturionyxErrorReport -ReportPath $report.ReportPath | Out-Null
        }
    } catch { }
    exit 1
}
