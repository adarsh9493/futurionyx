#requires -Version 5.1
# ---------------------------------------------------------------------------
#  Futurionyx launcher safe Windows integration tests.
#  These tests exercise the real repo services on ports 8000/5173. They refuse
#  to run if an unrelated service is already using either port, isolate the
#  backend database via FUTURIONYX_DATA_DIR and only terminate services that
#  were started by these tests.
#
#  Run:  powershell -NoProfile -ExecutionPolicy Bypass -File launcher\tests\Run-LauncherIntegrationTests.ps1
# ---------------------------------------------------------------------------
param([string]$Filter = '')

$ErrorActionPreference = 'Stop'
$script:ModuleRoot = Split-Path -Parent $PSScriptRoot
$script:RepoRoot = Split-Path -Parent $script:ModuleRoot
$script:ModulePath = Join-Path $script:ModuleRoot 'FuturionyxLauncher.psm1'
$script:StartScript = Join-Path $script:ModuleRoot 'start.ps1'
$script:StopScript = Join-Path $script:ModuleRoot 'stop.ps1'
$script:PsExe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
Import-Module $script:ModulePath -Force

$script:Passed = 0
$script:Failed = 0
$script:Failures = New-Object System.Collections.Generic.List[string]

function Test-Case {
    param([string]$Name, [scriptblock]$Body)
    if ($Filter -and ($Name -notmatch $Filter)) { return }
    try {
        & $Body
        $script:Passed++
        Write-Host ('  [PASS] ' + $Name)
    } catch {
        $script:Failed++
        $script:Failures.Add($Name + ' :: ' + $_.Exception.Message)
        Write-Host ('  [FAIL] ' + $Name + ' :: ' + $_.Exception.Message)
    } finally {
        # Isolate each test: stop only launcher-owned services and clear test-created state files.
        try { Stop-AllTestServices -Root $script:RepoRoot } catch { }
        Start-Sleep -Milliseconds 250
        try { Clear-TestLauncherFiles -Root $script:RepoRoot } catch { }
    }
}

function Assert-True { param($Condition, [string]$Message = 'condition was false') if (-not $Condition) { throw $Message } }
function Assert-Equal { param($Expected, $Actual, [string]$Message = 'values differ') if ($Expected -ne $Actual) { throw ($Message + ' (expected [' + [string]$Expected + '], got [' + [string]$Actual + '])') } }
function Assert-Match { param([string]$Text, [string]$Pattern, [string]$Message = 'pattern not found') if ([string]$Text -notmatch $Pattern) { throw ($Message + ' (pattern: ' + $Pattern + ')') } }

function Wait-Until {
    param([scriptblock]$Condition, [int]$TimeoutSeconds = 45, [int]$IntervalMilliseconds = 500)
    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    do {
        if (& $Condition) { return $true }
        Start-Sleep -Milliseconds $IntervalMilliseconds
    } while ([DateTime]::UtcNow -lt $deadline)
    return $false
}

function Test-PortsFree {
    return (-not (Test-FuturionyxPortListening -Port 8000) -and -not (Test-FuturionyxPortListening -Port 5173))
}

function Test-FullStackReady {
    return ((Test-FuturionyxBackendHealth) -and (Test-FuturionyxFrontendIdentity) -and (Test-FuturionyxFrontendProxyHealth))
}

function Get-OwnedProcessCount {
    $count = 0
    try {
        $rootLower = $script:RepoRoot.ToLowerInvariant()
        $procs = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'")
        foreach ($p in $procs) {
            if ($p.CommandLine -and $p.CommandLine.ToLowerInvariant().Contains($rootLower + '\backend\.venv\scripts\python.exe') -and $p.CommandLine -match '(?i)-m\s+uvicorn\s+app\.main:app\s+--reload\s+--port\s+8000') { $count++ }
        }
    } catch { }
    return $count
}

function Get-OwnedViteCount {
    $count = 0
    try {
        $rootLower = $script:RepoRoot.ToLowerInvariant()
        $procs = @(Get-CimInstance Win32_Process -Filter "Name='node.exe'")
        foreach ($p in $procs) {
            if ($p.CommandLine -and $p.CommandLine.ToLowerInvariant().Contains($rootLower + '\frontend\node_modules') -and $p.CommandLine -match '(?i)vite') { $count++ }
        }
    } catch { }
    return $count
}

function ConvertTo-PsCallCommand {
    param([string]$ScriptPath, [string[]]$ScriptArgs = @())
    $parts = @("& '" + $ScriptPath.Replace("'", "''") + "'")
    foreach ($a in $ScriptArgs) {
        $s = [string]$a
        if ($s -match '^-[A-Za-z][A-Za-z0-9]*$') { $parts += $s }
        else { $parts += ("'" + $s.Replace("'", "''") + "'") }
    }
    return ($parts -join ' ')
}

function Invoke-PsFileSync {
    param([string]$ScriptPath, [string[]]$ScriptArgs = @(), [int]$TimeoutMilliseconds = 120000)
    $call = ConvertTo-PsCallCommand -ScriptPath $ScriptPath -ScriptArgs $ScriptArgs
    $id = [Guid]::NewGuid().ToString('N')
    $outFile = Join-Path $script:TempBase ('ps-sync-' + $id + '.out')
    $codeFile = Join-Path $script:TempBase ('ps-sync-' + $id + '.code')
    # The child writes output and exit code to files itself and is started without
    # redirected pipes: services launched by start.ps1 can inherit handles, and a
    # pipe would stay open (or produce CLIXML) until those services exit.
    $escOut = $outFile.Replace("'", "''")
    $escCode = $codeFile.Replace("'", "''")
    $wrapper = "`$ProgressPreference = 'SilentlyContinue'; " + $call + " *> '" + $escOut + "'; `$futEc = `$LASTEXITCODE; [System.IO.File]::WriteAllText('" + $escCode + "', [string]`$futEc)"
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($wrapper))
    $proc = Start-Process -FilePath $script:PsExe -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-EncodedCommand', $encoded -WindowStyle Hidden -PassThru
    $exited = $proc.WaitForExit($TimeoutMilliseconds)
    if (-not $exited) {
        try { Stop-ProcessTreeByPid -ProcessId $proc.Id | Out-Null } catch { }
        return [pscustomobject]@{ ExitCode = -1; Output = 'timed out waiting for PowerShell script' }
    }
    $code = -1
    if (Test-Path -LiteralPath $codeFile) {
        $rawCode = ([string](Get-Content -LiteralPath $codeFile -Raw -ErrorAction SilentlyContinue)).Trim()
        if ($rawCode -match '^-?\d+$') { $code = [int]$rawCode }
    }
    $outText = ''
    if (Test-Path -LiteralPath $outFile) { $outText = [string](Get-Content -LiteralPath $outFile -Raw -ErrorAction SilentlyContinue) }
    return [pscustomobject]@{ ExitCode = $code; Output = $outText }
}

function Start-PsFileBackground {
    param([string]$ScriptPath, [string[]]$ScriptArgs = @())
    $command = ConvertTo-PsCallCommand -ScriptPath $ScriptPath -ScriptArgs $ScriptArgs
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($command))
    return (Start-Process -FilePath $script:PsExe -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-EncodedCommand', $encoded -WindowStyle Hidden -PassThru)
}

function Start-DummyHttpServerOn5173 {
    param([string]$Dir)
    $scriptPath = Join-Path $Dir 'dummy_vite_server.py'
    @'
import socket, threading
BODY = b'<!doctype html><html><head><title>Some other Vite app</title></head><body><script type="module" src="/src/main.tsx"></script></body></html>'
def handle(conn):
    try:
        data = b''
        while b'\r\n\r\n' not in data and len(data) < 8192:
            chunk = conn.recv(4096)
            if not chunk:
                break
            data += chunk
        resp = b'HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: ' + str(len(BODY)).encode() + b'\r\nConnection: close\r\n\r\n' + BODY
        conn.sendall(resp)
    except Exception:
        pass
    finally:
        try:
            conn.close()
        except Exception:
            pass
def serve_socket(family, address):
    s = socket.socket(family, socket.SOCK_STREAM)
    exclusive = getattr(socket, 'SO_EXCLUSIVEADDRUSE', None)
    if exclusive is not None:
        s.setsockopt(socket.SOL_SOCKET, exclusive, 1)
    s.bind(address)
    s.listen(50)
    while True:
        try:
            c, _ = s.accept()
            threading.Thread(target=handle, args=(c,), daemon=True).start()
        except Exception:
            break
# Bind both loopback addresses explicitly (like another localhost Vite app would).
threading.Thread(target=serve_socket, args=(socket.AF_INET, ('127.0.0.1', 5173)), daemon=True).start()
try:
    serve_socket(socket.AF_INET6, ('::1', 5173))
except OSError:
    # IPv6 loopback unavailable: keep the IPv4 listener alive.
    while True:
        import time
        time.sleep(60)
'@ | Set-Content -LiteralPath $scriptPath -Encoding ASCII
    $python = Join-Path $script:RepoRoot 'backend\.venv\Scripts\python.exe'
    $proc = Start-Process -FilePath $python -ArgumentList ('"' + $scriptPath + '"') -WindowStyle Hidden -PassThru
    $ok = Wait-Until -Condition { Test-FuturionyxPortListening -Port 5173 } -TimeoutSeconds 10 -IntervalMilliseconds 200
    if (-not $ok) {
        try { taskkill /PID $proc.Id /T /F 2>&1 | Out-Null } catch { }
        throw 'dummy HTTP server on 5173 did not start'
    }
    return $proc
}

function Stop-ProcessTreeByPid {
    param([int]$ProcessId)
    $out = & cmd.exe /c ('taskkill /PID ' + $ProcessId + ' /T /F 2>&1') | Out-String
    return $LASTEXITCODE
}

function Clear-TestLauncherFiles {
    param([string]$Root)
    $paths = Get-FuturionyxPaths -RepoRoot $Root
    if (Test-Path -LiteralPath $paths.RepoLogDir) {
        foreach ($pattern in @('*.owner.json', '*.owner.json.tmp-*', '*.out.log', '*.err.log', '*.pid', 'launcher-error-*.txt')) {
            Get-ChildItem -LiteralPath $paths.RepoLogDir -Filter $pattern -ErrorAction SilentlyContinue | ForEach-Object {
                if ($script:PreExistingFiles -notcontains $_.FullName) {
                    Remove-Item -LiteralPath $_.FullName -Force -Recurse -ErrorAction SilentlyContinue
                }
            }
        }
    }
}

function Stop-AllTestServices {
    param([string]$Root)
    try {
        $null = Invoke-FuturionyxStop -RepoRoot $Root -Options @{ PortCheckDelayMilliseconds = 200 }
    } catch { }
    Start-Sleep -Milliseconds 500
    # Clean up any orphaned processes started by these tests if a port is still held by a verified repo process.
    foreach ($port in 8000, 5173) {
        foreach ($l in @(Get-FuturionyxPortListeners -Port $port)) {
            $info = Get-FuturionyxProcessInfo -ProcessId $l.Pid
            $cmd = ''
            if ($info) { $cmd = [string]$info.CommandLine }
            $rootLower = $Root.ToLowerInvariant()
            if ($cmd.ToLowerInvariant().Contains($rootLower)) {
                # Verified test process belongs to this repository checkout.
                try {
                    $ancestors = @($l.Pid)
                    # Kill the port owner tree; also kill the repo wrapper if still present.
                    Stop-ProcessTreeByPid -ProcessId $l.Pid | Out-Null
                } catch { }
            }
        }
    }
}

# --- Snapshot repo state so only test-created runtime files are removed ----------
$script:Paths = Get-FuturionyxPaths -RepoRoot $script:RepoRoot
$script:PreExistingFiles = @()
$script:DataDirExisted = Test-Path -LiteralPath (Join-Path $script:RepoRoot 'data')
if (Test-Path -LiteralPath (Join-Path $script:RepoRoot 'data')) {
    $script:PreExistingFiles = @(Get-ChildItem -LiteralPath (Join-Path $script:RepoRoot 'data') -Recurse -File -Force -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
}
$script:OldDataDirEnv = $env:FUTURIONYX_DATA_DIR
$script:TempBase = Join-Path (Join-Path ([System.IO.Path]::GetTempPath()) 'FuturionyxTests') ('it-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $script:TempBase -Force | Out-Null
$env:FUTURIONYX_DATA_DIR = Join-Path $script:TempBase 'data'

Write-Host ''
Write-Host '== Futurionyx launcher integration tests =='

# --- Pre-flight: never touch unrelated services -----------------------------------
$null = Invoke-FuturionyxStop -RepoRoot $script:RepoRoot -Options @{ PortCheckDelayMilliseconds = 200 }
Start-Sleep -Milliseconds 400
if (-not (Test-PortsFree)) {
    Write-Host '  [ABORT] Port 8000 or 5173 is in use by something that is not a launcher-managed Futurionyx service.'
    Write-Host '          Stop it first; integration tests never terminate unrelated processes.'
    if ($null -ne $script:OldDataDirEnv) { $env:FUTURIONYX_DATA_DIR = $script:OldDataDirEnv } else { Remove-Item Env:FUTURIONYX_DATA_DIR -ErrorAction SilentlyContinue }
    Remove-Item -LiteralPath $script:TempBase -Recurse -Force -ErrorAction SilentlyContinue
    exit 1
}
Clear-TestLauncherFiles -Root $script:RepoRoot

try {
    Test-Case 'integration: batch launch, ownership validation, reuse, stop and repeated stop' {
        $beforeReports = @(Get-ChildItem -LiteralPath $script:Paths.RepoLogDir -Filter 'launcher-error-*.txt' -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
        & cmd.exe /c 'start-futurionyx.bat' | Out-Null
        Assert-True (Wait-Until -Condition { Test-FullStackReady } -TimeoutSeconds 45 -IntervalMilliseconds 500) 'services did not become ready after batch launch'
        $bePath = Join-Path $script:Paths.RepoLogDir $script:Paths.BackendRecordName
        $fePath = Join-Path $script:Paths.RepoLogDir $script:Paths.FrontendRecordName
        Assert-True (Test-Path -LiteralPath $bePath) 'backend ownership record missing'
        Assert-True (Test-Path -LiteralPath $fePath) 'frontend ownership record missing'
        $beRead = Read-FuturionyxOwnershipRecord -RecordPath $bePath
        $feRead = Read-FuturionyxOwnershipRecord -RecordPath $fePath
        Assert-True $beRead.Ok 'backend record readable'
        Assert-True $feRead.Ok 'frontend record readable'
        $beState = Get-FuturionyxOwnershipState -Record $beRead.Record -RepoRoot $script:RepoRoot
        $feState = Get-FuturionyxOwnershipState -Record $feRead.Record -RepoRoot $script:RepoRoot
        Assert-Equal 'Valid' $beState.Status ('backend ownership validation failed: ' + $beState.Reason)
        Assert-Equal 'Valid' $feState.Status ('frontend ownership validation failed: ' + $feState.Reason)
        Assert-Equal 1 (Get-OwnedProcessCount) 'exactly one uvicorn reloader tree should run'
        Assert-Equal 1 (Get-OwnedViteCount) 'exactly one Vite process should run'
        Assert-True (Test-FuturionyxFrontendIdentity) 'Vite identity marker header missing'

        # Reuse path through the module (no browser side effect).
        $opened = @()
        $reports = @()
        $reuse = Invoke-FuturionyxStart -RepoRoot $script:RepoRoot -Options @{
            OpenBrowserAction = { param($url) $script:ReuseUrl = $url }
            OpenReport = { param($p) }
        }
        Assert-Equal 0 $reuse.ExitCode ('reuse failed: ' + $reuse.ErrorTitle + ' / ' + $reuse.ErrorMessage)
        Assert-True $reuse.BackendReused 'backend should be reused'
        Assert-True $reuse.FrontendReused 'frontend should be reused'
        Assert-True (-not $reuse.BackendStarted -and -not $reuse.FrontendStarted) 'reuse must not start duplicate services'
        Assert-Equal 1 (Get-OwnedProcessCount) 'reuse must not add a second uvicorn tree'
        Assert-Equal 1 (Get-OwnedViteCount) 'reuse must not add a second Vite process'
        Assert-True (-not (Test-FuturionyxPortListening -Port 5174)) 'port 5174 must not be used'

        # Stop through the batch script (non-interactive).
        $stopOut = & cmd.exe /c 'stop-futurionyx.bat --no-pause' 2>&1 | Out-String
        $stopCode = $LASTEXITCODE
        Assert-Equal 0 $stopCode ('stop batch failed: ' + $stopOut)
        Assert-Match $stopOut '\[OK\] Stopped backend' 'stop report should confirm backend stopped'
        Assert-Match $stopOut '\[OK\] Stopped frontend' 'stop report should confirm frontend stopped'
        Assert-True (Test-PortsFree) 'ports must be free after stop'
        Assert-True (-not (Test-Path -LiteralPath $bePath)) 'backend record should be removed'
        Assert-True (-not (Test-Path -LiteralPath $fePath)) 'frontend record should be removed'
        Assert-Equal 0 (Get-OwnedProcessCount) 'no uvicorn process should remain'
        Assert-Equal 0 (Get-OwnedViteCount) 'no Vite process should remain'

        # Repeated stop must be safe and idempotent.
        $stopOut2 = & cmd.exe /c 'stop-futurionyx.bat --no-pause' 2>&1 | Out-String
        Assert-Equal 0 $LASTEXITCODE 'repeated stop should exit 0'
        Assert-Match $stopOut2 'not running under this launcher' 'repeated stop reports nothing running'
        Assert-True (Test-PortsFree) 'ports must still be free after repeated stop'
    }

    Test-Case 'integration: concurrent launch attempts serialize and never duplicate services' {
        Clear-TestLauncherFiles -Root $script:RepoRoot
        $p1 = Start-PsFileBackground -ScriptPath $script:StartScript -ScriptArgs @('-NoBrowser', '-NoReportUi')
        $p2 = Start-PsFileBackground -ScriptPath $script:StartScript -ScriptArgs @('-NoBrowser', '-NoReportUi')
        $deadline = [DateTime]::UtcNow.AddSeconds(60)
        while ((-not $p1.HasExited -or -not $p2.HasExited) -and [DateTime]::UtcNow -lt $deadline) {
            Start-Sleep -Milliseconds 250
        }
        $p1.Refresh(); $p2.Refresh()
        Assert-True ($p1.HasExited -and $p2.HasExited) 'both concurrent launcher processes should finish'
        Assert-Equal 0 $p1.ExitCode ('first launcher failed with exit ' + $p1.ExitCode)
        Assert-Equal 0 $p2.ExitCode ('second launcher failed with exit ' + $p2.ExitCode)
        Assert-True (Wait-Until -Condition { Test-FullStackReady } -TimeoutSeconds 20 -IntervalMilliseconds 300) 'stack not ready after concurrent launch'
        $bePath = Join-Path $script:Paths.RepoLogDir $script:Paths.BackendRecordName
        $fePath = Join-Path $script:Paths.RepoLogDir $script:Paths.FrontendRecordName
        $beRead = Read-FuturionyxOwnershipRecord -RecordPath $bePath
        $feRead = Read-FuturionyxOwnershipRecord -RecordPath $fePath
        Assert-Equal 'Valid' (Get-FuturionyxOwnershipState -Record $beRead.Record -RepoRoot $script:RepoRoot).Status 'backend record valid after concurrent launch'
        Assert-Equal 'Valid' (Get-FuturionyxOwnershipState -Record $feRead.Record -RepoRoot $script:RepoRoot).Status 'frontend record valid after concurrent launch'
        Assert-Equal 1 (Get-OwnedProcessCount) 'concurrent launches must produce one uvicorn tree'
        Assert-Equal 1 (Get-OwnedViteCount) 'concurrent launches must produce one Vite process'
        Assert-True (-not (Test-FuturionyxPortListening -Port 5174)) 'Vite must not have silently moved to 5174'
        $stopRes = Invoke-PsFileSync -ScriptPath $script:StopScript
        Assert-Equal 0 $stopRes.ExitCode ('stop after concurrent launch failed: ' + $stopRes.Output)
        Assert-True (Test-PortsFree) 'ports must be free after stopping concurrent-launch services'
    }

    Test-Case 'integration: launch overlapping stop serializes and leaves everything stopped' {
        Clear-TestLauncherFiles -Root $script:RepoRoot
        $startProc = Start-PsFileBackground -ScriptPath $script:StartScript -ScriptArgs @('-NoBrowser', '-NoReportUi')
        $bePath = Join-Path $script:Paths.RepoLogDir $script:Paths.BackendRecordName
        $sawRecord = Wait-Until -Condition { Test-Path -LiteralPath $bePath } -TimeoutSeconds 20 -IntervalMilliseconds 100
        Assert-True $sawRecord 'launch did not reach backend record creation in time'
        # Stop request arrives while the launcher still holds the mutex and is starting services.
        $stopRes = Invoke-PsFileSync -ScriptPath $script:StopScript
        $deadline = [DateTime]::UtcNow.AddSeconds(45)
        while (-not $startProc.HasExited -and [DateTime]::UtcNow -lt $deadline) { Start-Sleep -Milliseconds 200 }
        $startProc.Refresh()
        Assert-True $startProc.HasExited 'launcher should finish'
        Assert-Equal 0 $startProc.ExitCode 'launcher should complete startup before stop acquires the lock'
        Assert-Equal 0 $stopRes.ExitCode ('overlapping stop failed: ' + $stopRes.Output)
        Assert-True (Test-PortsFree) 'ports must be free after overlapping stop'
        Assert-True (-not (Test-Path -LiteralPath $bePath)) 'backend record must be gone'
        Assert-True (-not (Test-Path -LiteralPath (Join-Path $script:Paths.RepoLogDir $script:Paths.FrontendRecordName))) 'frontend record must be gone'
        Assert-Equal 0 (Get-OwnedProcessCount) 'no uvicorn process remains'
        Assert-Equal 0 (Get-OwnedViteCount) 'no Vite process remains'
    }

    Test-Case 'integration: unrelated app on 5173 is not misidentified and Vite strictPort refuses 5174' {
        $dummy = Start-DummyHttpServerOn5173 -Dir $script:TempBase
        try {
            Assert-True (Test-FuturionyxPortListening -Port 5173) 'dummy listener should hold 5173'
            Assert-True (-not (Test-FuturionyxFrontendIdentity)) 'dummy app without Futurionyx marker must not be identified as Futurionyx'
            $reports = New-Object System.Collections.Generic.List[string]
            $result = Invoke-FuturionyxStart -RepoRoot $script:RepoRoot -Options @{
                OpenBrowserAction = { param($url) }
                OpenReport = { param($p) $reports.Add([string]$p) }
                TimeoutSeconds = 5
                PollMilliseconds = 100
            }
            Assert-Equal 1 $result.ExitCode 'unrelated app on 5173 must fail launch'
            Assert-Equal 'Port conflict' $result.ErrorTitle 'expected port conflict'
            Assert-Match $result.ErrorMessage 'Port 5173' 'conflict names port 5173'
            Assert-True (-not (Test-FuturionyxPortListening -Port 8000)) 'backend must not be started on port conflict'
            Assert-Equal 0 (Get-OwnedProcessCount) 'no uvicorn process started'
            Assert-Equal 0 (Get-OwnedViteCount) 'no Vite process started'
            Assert-True ($null -ne (Get-Process -Id $dummy.Id -ErrorAction SilentlyContinue)) 'unrelated occupant must still be alive'
            Assert-True (-not (Test-Path -LiteralPath (Join-Path $script:Paths.RepoLogDir $script:Paths.BackendRecordName))) 'no backend record created'
            Assert-True $result.ReportWritten 'conflict report written'
            Assert-True ($reports.Count -eq 1) 'conflict report opened via hook'

            # Vite itself must refuse to move to 5174 while 5173 is occupied.
            $feLog = Join-Path $script:TempBase 'vite-strictport.log'
            $vite = Start-Process -FilePath $env:ComSpec -ArgumentList '/d', '/c', ('cd /d "' + (Join-Path $script:RepoRoot 'frontend') + '" && npm run dev > "' + $feLog + '" 2>&1') -WindowStyle Hidden -PassThru
            $exited = $false
            $deadline = [DateTime]::UtcNow.AddSeconds(25)
            while ([DateTime]::UtcNow -lt $deadline) {
                $vite.Refresh()
                if ($vite.HasExited) { $exited = $true; break }
                Start-Sleep -Milliseconds 250
            }
            if (-not $exited) { try { Stop-ProcessTreeByPid -ProcessId $vite.Id | Out-Null } catch { } }
            Assert-True $exited 'Vite should exit instead of silently moving to 5174'
            Assert-True ($vite.ExitCode -ne 0) 'Vite strictPort failure must exit non-zero'
            Assert-True (-not (Test-FuturionyxPortListening -Port 5174)) 'Vite must not listen on 5174'
            $logText = ''
            if (Test-Path -LiteralPath $feLog) { $logText = Get-Content -LiteralPath $feLog -Raw -ErrorAction SilentlyContinue }
            Assert-Match $logText '5173|strictPort|already in use' 'Vite log should explain the occupied port'
            Assert-True ($null -ne (Get-Process -Id $dummy.Id -ErrorAction SilentlyContinue)) 'dummy listener survives Vite refusal'
        } finally {
            try { Stop-ProcessTreeByPid -ProcessId $dummy.Id | Out-Null } catch { }
        }
    }

    Test-Case 'integration: ownership record write failure rolls back started services (real)' {
        Clear-TestLauncherFiles -Root $script:RepoRoot
        New-Item -ItemType Directory -Path $script:Paths.RepoLogDir -Force | Out-Null
        $blockingRecord = Join-Path $script:Paths.RepoLogDir $script:Paths.FrontendRecordName
        New-Item -ItemType Directory -Path $blockingRecord -Force | Out-Null
        [System.IO.File]::WriteAllText((Join-Path $blockingRecord 'sentinel.txt'), 'test sentinel')
        $reports = New-Object System.Collections.Generic.List[string]
        try {
            $result = Invoke-FuturionyxStart -RepoRoot $script:RepoRoot -Options @{
                OpenBrowserAction = { param($url) }
                OpenReport = { param($p) $reports.Add([string]$p) }
                TimeoutSeconds = 40
                PollMilliseconds = 300
            }
            Assert-Equal 1 $result.ExitCode 'record write failure must fail launch'
            Assert-Equal 'Frontend ownership record failed' $result.ErrorTitle 'expected frontend record write failure'
            Assert-True $result.ReportWritten 'error report written'
            $reportText = Get-Content -LiteralPath $result.ReportPath -Raw
            Assert-Match $reportText 'Rolled back frontend' 'report documents frontend rollback'
            Assert-Match $reportText 'Rolled back backend' 'report documents backend rollback'
            Assert-True (Wait-Until -Condition { Test-PortsFree } -TimeoutSeconds 10 -IntervalMilliseconds 250) 'ports must be free after rollback'
            Assert-Equal 0 (Get-OwnedProcessCount) 'rollback must stop uvicorn tree'
            Assert-Equal 0 (Get-OwnedViteCount) 'rollback must stop Vite process'
            Assert-True (-not (Test-Path -LiteralPath (Join-Path $script:Paths.RepoLogDir $script:Paths.BackendRecordName))) 'backend record removed after rollback'
            Assert-True (Test-Path -LiteralPath (Join-Path $blockingRecord 'sentinel.txt')) 'blocking sentinel untouched'
        } finally {
            if (Test-Path -LiteralPath $blockingRecord) { Remove-Item -LiteralPath $blockingRecord -Recurse -Force -ErrorAction SilentlyContinue }
        }
    }

    Test-Case 'integration: orphaned frontend wrapper leaves child alive and is reported without unsafe kill' {
        Clear-TestLauncherFiles -Root $script:RepoRoot
        $startRes = Invoke-PsFileSync -ScriptPath $script:StartScript -ScriptArgs @('-NoBrowser', '-NoReportUi')
        Assert-Equal 0 $startRes.ExitCode ('start failed: ' + $startRes.Output)
        Assert-True (Wait-Until -Condition { Test-FullStackReady } -TimeoutSeconds 30 -IntervalMilliseconds 300) 'stack should be ready'
        $fePath = Join-Path $script:Paths.RepoLogDir $script:Paths.FrontendRecordName
        $feRead = Read-FuturionyxOwnershipRecord -RecordPath $fePath
        $wrapperPid = [int]$feRead.Record.pid
        # Kill only the wrapper cmd.exe (no /T): its npm/Vite children survive as orphans on 5173.
        Stop-Process -Id $wrapperPid -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 1200
        $feRecordStillThere = Test-Path -LiteralPath $fePath
        # Run stop script directly: backend should stop; frontend record should be cleared as absent; 5173 must be reported busy and NOT killed.
        $stopRes = Invoke-PsFileSync -ScriptPath $script:StopScript
        $text = [string]$stopRes.Output
        Assert-Equal 0 $stopRes.ExitCode ('stop should succeed with warning for orphan port: ' + $text)
        Assert-Match $text '\[OK\] Stopped backend' 'backend should stop normally'
        Assert-Match $text 'frontend: (not running \(stale ownership record cleared for absent PID|recorded process .* is gone)' 'frontend stale record must be reported and cleared'
        Assert-Match $text 'Port 5173 is still in use by PID' 'orphan port must be reported as still in use'
        Assert-True (-not (Test-Path -LiteralPath $fePath)) 'stale frontend ownership record cleared'
        Assert-True (-not (Test-FuturionyxPortListening -Port 8000)) 'backend port 8000 must be free'
        Assert-True (Test-FuturionyxPortListening -Port 5173) 'orphan Vite child must still be alive on 5173 (not blindly killed)'
        # Safe cleanup: kill the verified orphan Vite process tree only (its command line must reference this repo's frontend vite).
        $listeners = @(Get-FuturionyxPortListeners -Port 5173)
        Assert-True ($listeners.Count -ge 1) 'expected orphan Vite listener on 5173'
        foreach ($l in $listeners) {
            $info = Get-FuturionyxProcessInfo -ProcessId ([int]$l.Pid)
            $cmd = ''
            if ($info) { $cmd = [string]$info.CommandLine }
            Assert-True ($cmd.ToLowerInvariant().Contains($script:RepoRoot.ToLowerInvariant() + '\frontend\node_modules')) 'only kill a listener verified as this repo Vite orphan'
            Stop-ProcessTreeByPid -ProcessId ([int]$l.Pid) | Out-Null
        }
        Assert-True (Wait-Until -Condition { Test-PortsFree } -TimeoutSeconds 10 -IntervalMilliseconds 200) 'ports must be free after orphan cleanup'
    }
} finally {
    Stop-AllTestServices -Root $script:RepoRoot
    Start-Sleep -Milliseconds 300
    Clear-TestLauncherFiles -Root $script:RepoRoot
    if ($null -ne $script:OldDataDirEnv) { $env:FUTURIONYX_DATA_DIR = $script:OldDataDirEnv } else { Remove-Item Env:FUTURIONYX_DATA_DIR -ErrorAction SilentlyContinue }
    Remove-Item -LiteralPath $script:TempBase -Recurse -Force -ErrorAction SilentlyContinue
    # Remove empty directories created under repo data\ by tests when data\ did not exist before.
    if (-not $script:DataDirExisted -and (Test-Path -LiteralPath (Join-Path $script:RepoRoot 'data'))) {
        $files = @(Get-ChildItem -LiteralPath (Join-Path $script:RepoRoot 'data') -Recurse -File -Force -ErrorAction SilentlyContinue)
        if ($files.Count -eq 0) { Remove-Item -LiteralPath (Join-Path $script:RepoRoot 'data') -Recurse -Force -ErrorAction SilentlyContinue }
    }
}

Write-Host ''
Write-Host ('Launcher integration tests: ' + $script:Passed + ' passed, ' + $script:Failed + ' failed')
if ($script:Failed -gt 0) {
    Write-Host ''
    Write-Host 'Failures:'
    foreach ($f in $script:Failures) { Write-Host (' - ' + $f) }
    exit 1
}
exit 0
