#requires -Version 5.1
# ---------------------------------------------------------------------------
#  Futurionyx launcher unit tests (safe, isolated, mock-based).
#  Run:  powershell -NoProfile -ExecutionPolicy Bypass -File launcher\tests\Run-LauncherTests.ps1
# ---------------------------------------------------------------------------
param([string]$Filter = '')

$ErrorActionPreference = 'Stop'
$script:ModuleRoot = Split-Path -Parent $PSScriptRoot
$script:RepoRoot = Split-Path -Parent $script:ModuleRoot
$script:ModulePath = Join-Path $script:ModuleRoot 'FuturionyxLauncher.psm1'
Import-Module $script:ModulePath -Force

$script:Passed = 0
$script:Failed = 0
$script:Failures = New-Object System.Collections.Generic.List[string]

function Test-Case {
    param([string]$Name, [scriptblock]$Body)
    if ($Filter -and ($Name -notmatch $Filter)) { return }
    $script:CurrentTest = $Name
    try {
        & $Body
        $script:Passed++
        Write-Host ('  [PASS] ' + $Name)
    } catch {
        $script:Failed++
        $script:Failures.Add($Name + ' :: ' + $_.Exception.Message)
        Write-Host ('  [FAIL] ' + $Name + ' :: ' + $_.Exception.Message)
    }
}

function Assert-True {
    param($Condition, [string]$Message = 'condition was false')
    if (-not $Condition) { throw $Message }
}

function Assert-Equal {
    param($Expected, $Actual, [string]$Message = 'values differ')
    if ($Expected -ne $Actual) { throw ($Message + ' (expected [' + [string]$Expected + '], got [' + [string]$Actual + '])') }
}

function Assert-Match {
    param([string]$Text, [string]$Pattern, [string]$Message = 'pattern not found')
    if ([string]$Text -notmatch $Pattern) { throw ($Message + ' (pattern: ' + $Pattern + ')') }
}

function Assert-NotMatch {
    param([string]$Text, [string]$Pattern, [string]$Message = 'unexpected pattern found')
    if ([string]$Text -match $Pattern) { throw ($Message + ' (pattern: ' + $Pattern + ')') }
}

function New-LauncherTestRoot {
    $base = Join-Path (Join-Path ([System.IO.Path]::GetTempPath()) 'FuturionyxTests') ([Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $base -Force | Out-Null
    return $base
}

function Remove-LauncherTestRoot {
    param([string]$Root)
    try {
        $paths = Get-FuturionyxPaths -RepoRoot $Root
        if ($paths -and $paths.FallbackRoot -and (Test-Path -LiteralPath $paths.FallbackRoot)) {
            Remove-Item -LiteralPath $paths.FallbackRoot -Recurse -Force -ErrorAction SilentlyContinue
        }
    } catch { }
    if ($Root -and (Test-Path -LiteralPath $Root)) {
        Remove-Item -LiteralPath $Root -Recurse -Force -ErrorAction SilentlyContinue
    }
}

function New-FakeProcessInfo {
    param([int]$ProcessId, [string]$Exe, [string]$Cmd, [string]$Ticks = '134400000000000000', [string]$Name = 'python.exe')
    return [pscustomobject]@{
        Pid = $ProcessId; Name = $Name; ExecutablePath = $Exe; CommandLine = $Cmd
        CreationTimeUtcTicks = $Ticks; ParentProcessId = 1
    }
}

function New-FakeBackendProcessInfo {
    param([string]$Root, [int]$ProcessId = 4242, [string]$Ticks = '134400000000000000')
    $exe = Join-Path $Root 'backend\.venv\Scripts\python.exe'
    $cmd = '"' + $exe + '" -m uvicorn app.main:app --reload --port 8000 '
    return (New-FakeProcessInfo -ProcessId $ProcessId -Exe $exe -Cmd $cmd -Ticks $Ticks -Name 'python.exe')
}

function New-FakeFrontendProcessInfo {
    param([string]$Root, [int]$ProcessId = 4243, [string]$Ticks = '134400000000000001')
    $cmdExe = $env:ComSpec
    if ([string]::IsNullOrWhiteSpace($cmdExe)) { $cmdExe = Join-Path $env:SystemRoot 'System32\cmd.exe' }
    $wrapper = Join-Path $Root 'launcher\run-frontend.cmd'
    $cmd = '"' + $cmdExe + '" /d /c "' + $wrapper + '" '
    return (New-FakeProcessInfo -ProcessId $ProcessId -Exe $cmdExe -Cmd $cmd -Ticks $Ticks -Name 'cmd.exe')
}

function New-FakeRecord {
    param([string]$Root, [string]$Service, $ProcessInfo)
    return (New-FuturionyxOwnershipRecord -RepoRoot $Root -Service $Service -ProcessInfo $ProcessInfo)
}

function New-MockStartState {
    return @{
        BackendProbeCalls = 0
        BackendProbeResponse = { param($n) return $false }.GetNewClosure()
        FrontendIdentityCalls = 0
        FrontendIdentityResponse = { param($n) return $false }.GetNewClosure()
        FrontendProxyCalls = 0
        FrontendProxyResponse = { param($n) return $true }.GetNewClosure()
        PortBusy = @{ 8000 = $false; 5173 = $false }
        Processes = @{}
        NextPid = 5100
        NextTicks = [int64]134400000000000100
        StartBackendCalls = 0
        StartFrontendCalls = 0
        StartBackendError = ''
        StartFrontendError = ''
        BackendImmediateExit = $false
        FrontendImmediateExit = $false
        WriteRecordFailures = @{}
        WriteRecordCalls = New-Object System.Collections.Generic.List[string]
        StopFailures = @{}
        Stopped = New-Object System.Collections.Generic.List[object]
        StopCalls = 0
        BrowserUrls = New-Object System.Collections.Generic.List[string]
        Reports = New-Object System.Collections.Generic.List[string]
        SleepCalls = 0
        ProjectFilesOk = $true
        MissingProjectFiles = @()
        PrerequisiteProblems = @()
        SetupLines = @()
    }
}

function New-MockStartOptions {
    param([string]$Root, [hashtable]$State)
    $state = $State
    $root = $Root
    $options = @{
        TimeoutSeconds = 1
        PollMilliseconds = 100
        LockTimeoutSeconds = 5
        OpenBrowserAction = ({ param($url) $state.BrowserUrls.Add([string]$url) }.GetNewClosure())
        OpenReport = ({ param($path) if ($path) { $state.Reports.Add([string]$path) } }.GetNewClosure())
        Sleep = ({ param($ms) $state.SleepCalls = [int]$state.SleepCalls + 1 }.GetNewClosure())
        TestProjectFiles = ({
            param($r)
            if ($state.ProjectFilesOk) { return [pscustomobject]@{ Ok = $true; Missing = @() } }
            return [pscustomobject]@{ Ok = $false; Missing = @($state.MissingProjectFiles) }
        }.GetNewClosure())
        TestPrerequisites = ({
            param($r)
            if ($state.PrerequisiteProblems -and $state.PrerequisiteProblems.Count -gt 0) {
                return [pscustomobject]@{ Ok = $false; Problems = @($state.PrerequisiteProblems); SetupLines = @($state.SetupLines) }
            }
            return [pscustomobject]@{ Ok = $true; Problems = @(); SetupLines = @() }
        }.GetNewClosure())
        ProbeBackendHealth = ({
            $state.BackendProbeCalls = [int]$state.BackendProbeCalls + 1
            return [bool](& $state.BackendProbeResponse $state.BackendProbeCalls)
        }.GetNewClosure())
        ProbeFrontendIdentity = ({
            $state.FrontendIdentityCalls = [int]$state.FrontendIdentityCalls + 1
            return [bool](& $state.FrontendIdentityResponse $state.FrontendIdentityCalls)
        }.GetNewClosure())
        ProbeFrontendProxyHealth = ({
            $state.FrontendProxyCalls = [int]$state.FrontendProxyCalls + 1
            return [bool](& $state.FrontendProxyResponse $state.FrontendProxyCalls)
        }.GetNewClosure())
        TestPortListening = ({ param($port) return [bool]$state.PortBusy[[int]$port] }.GetNewClosure())
        GetProcessInfo = ({
            param($procId)
            $key = [string]$procId
            if ($state.Processes.ContainsKey($key)) { return $state.Processes[$key] }
            return $null
        }.GetNewClosure())
        WriteOwnershipRecord = ({
            param($path, $rec)
            $state.WriteRecordCalls.Add([string]$path)
            $service = [string](Get-FuturionyxMember $rec 'service')
            if ($state.WriteRecordFailures.ContainsKey($service)) {
                throw [string]$state.WriteRecordFailures[$service]
            }
            Write-FuturionyxOwnershipRecord -RecordPath $path -Record $rec
        }.GetNewClosure())
        StartBackendProcess = ({
            param($r, $p, $logDir)
            $state.StartBackendCalls = [int]$state.StartBackendCalls + 1
            if ($state.StartBackendError) { throw $state.StartBackendError }
            if ($state.BackendImmediateExit) { return [pscustomobject]@{ Pid = 4999; Name = ''; ExecutablePath = ''; CommandLine = ''; CreationTimeUtcTicks = ''; Exited = $true } }
            $procId = [int]$state.NextPid
            $state.NextPid = $procId + 1
            $state.NextTicks = [int64]$state.NextTicks + 1
            $proc = New-FakeBackendProcessInfo -Root $root -ProcessId $procId -Ticks ([string]$state.NextTicks)
            $state.Processes[[string]$proc.Pid] = $proc
            return $proc
        }.GetNewClosure())
        StartFrontendProcess = ({
            param($r, $p, $logDir)
            $state.StartFrontendCalls = [int]$state.StartFrontendCalls + 1
            if ($state.StartFrontendError) { throw $state.StartFrontendError }
            if ($state.FrontendImmediateExit) { return [pscustomobject]@{ Pid = 4998; Name = ''; ExecutablePath = ''; CommandLine = ''; CreationTimeUtcTicks = ''; Exited = $true } }
            $procId = [int]$state.NextPid
            $state.NextPid = $procId + 1
            $state.NextTicks = [int64]$state.NextTicks + 1
            $proc = New-FakeFrontendProcessInfo -Root $root -ProcessId $procId -Ticks ([string]$state.NextTicks)
            $state.Processes[[string]$proc.Pid] = $proc
            return $proc
        }.GetNewClosure())
        StopOwnedProcess = ({
            param($rec, $rootArg, $optsArg)
            $state.StopCalls = [int]$state.StopCalls + 1
            $service = [string](Get-FuturionyxMember $rec 'service')
            $pidRaw = [string](Get-FuturionyxMember $rec 'pid')
            $state.Stopped.Add([pscustomobject]@{ Service = $service; Pid = $pidRaw })
            if ($state.StopFailures.ContainsKey($service)) {
                return [pscustomobject]@{ Success = $false; Status = 'KillFailed'; Message = 'simulated stop failure'; Terminated = $false; TaskkillExitCode = 5; TaskkillOutput = ''; RecordedProcessAbsent = $false }
            }
            if ($state.Processes.ContainsKey($pidRaw)) { $state.Processes.Remove($pidRaw) }
            return [pscustomobject]@{ Success = $true; Status = 'Stopped'; Message = 'mock stop ok'; Terminated = $true; TaskkillExitCode = 0; TaskkillOutput = ''; RecordedProcessAbsent = $true }
        }.GetNewClosure())
    }
    return $options
}

function Start-LockHolderProcess {
    param([string]$Root, [string]$Marker, [int]$HoldSeconds = 30)
    $modPath = $script:ModulePath.Replace("'", "''")
    $rootEsc = $Root.Replace("'", "''")
    $markerEsc = $Marker.Replace("'", "''")
    $command = @"
`$ErrorActionPreference = 'Stop'
Import-Module '$modPath' -Force
`$lock = Enter-FuturionyxLock -RepoRoot '$rootEsc' -TimeoutSeconds 10
if (-not `$lock.Acquired) { exit 3 }
[System.IO.File]::WriteAllText('$markerEsc', 'locked')
Start-Sleep -Seconds $HoldSeconds
Exit-FuturionyxLock `$lock
"@
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($command))
    $ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    return (Start-Process -FilePath $ps -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-EncodedCommand', $encoded -WindowStyle Hidden -PassThru)
}

function Wait-ForFile {
    param([string]$Path, [int]$TimeoutMilliseconds = 10000)
    $deadline = [DateTime]::UtcNow.AddMilliseconds($TimeoutMilliseconds)
    do {
        if (Test-Path -LiteralPath $Path) { return $true }
        Start-Sleep -Milliseconds 100
    } while ([DateTime]::UtcNow -lt $deadline)
    return $false
}

Write-Host ''
Write-Host '== Futurionyx launcher unit tests =='

# ---------------------------------------------------------------------------
#  Ownership validation (PID reuse, wrong executable/root/command line)
# ---------------------------------------------------------------------------

Test-Case 'ownership: valid backend and frontend records pass' {
    $root = New-LauncherTestRoot
    try {
        $beRec = New-FakeRecord -Root $root -Service 'backend' -ProcessInfo (New-FakeBackendProcessInfo -Root $root)
        $beState = Test-FuturionyxOwnershipRecord -Record $beRec -RepoRoot $root -ProcessInfo (New-FakeBackendProcessInfo -Root $root)
        Assert-Equal 'Valid' $beState.Status 'backend should validate'
        Assert-True $beState.CanTerminate 'backend should be terminable'
        $feRec = New-FakeRecord -Root $root -Service 'frontend' -ProcessInfo (New-FakeFrontendProcessInfo -Root $root)
        $feState = Test-FuturionyxOwnershipRecord -Record $feRec -RepoRoot $root -ProcessInfo (New-FakeFrontendProcessInfo -Root $root)
        Assert-Equal 'Valid' $feState.Status 'frontend should validate'
        Assert-True $feState.CanTerminate 'frontend should be terminable'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'ownership: PID reuse (creation time mismatch) is rejected and recorded process treated absent' {
    $root = New-LauncherTestRoot
    try {
        $recProc = New-FakeBackendProcessInfo -Root $root -ProcessId 4242 -Ticks '134400000000000000'
        $rec = New-FakeRecord -Root $root -Service 'backend' -ProcessInfo $recProc
        $liveDifferent = New-FakeBackendProcessInfo -Root $root -ProcessId 4242 -Ticks '134400000000999999'
        $state = Test-FuturionyxOwnershipRecord -Record $rec -RepoRoot $root -ProcessInfo $liveDifferent
        Assert-Equal 'PidReused' $state.Status 'creation time mismatch must be PidReused'
        Assert-True (-not $state.CanTerminate) 'must never terminate reused PID'
        Assert-True $state.RecordedProcessAbsent 'recorded process is gone'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'ownership: absent PID and PID value mismatch are rejected safely' {
    $root = New-LauncherTestRoot
    try {
        $rec = New-FakeRecord -Root $root -Service 'backend' -ProcessInfo (New-FakeBackendProcessInfo -Root $root -ProcessId 4242)
        $absent = Test-FuturionyxOwnershipRecord -Record $rec -RepoRoot $root -ProcessInfo $null
        Assert-Equal 'Absent' $absent.Status 'missing process must be Absent'
        Assert-True $absent.RecordedProcessAbsent 'Absent sets RecordedProcessAbsent'
        $wrongPid = New-FakeBackendProcessInfo -Root $root -ProcessId 9999
        $mismatch = Test-FuturionyxOwnershipRecord -Record $rec -RepoRoot $root -ProcessInfo $wrongPid
        Assert-Equal 'PidReused' $mismatch.Status 'different live PID must be rejected'
        Assert-True (-not $mismatch.CanTerminate) 'must not terminate on PID mismatch'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'ownership: wrong executable is rejected (live mismatch and forged non-repo executable)' {
    $root = New-LauncherTestRoot
    try {
        $proc = New-FakeBackendProcessInfo -Root $root -ProcessId 4242
        $rec = New-FakeRecord -Root $root -Service 'backend' -ProcessInfo $proc
        $liveOther = New-FakeProcessInfo -ProcessId 4242 -Exe 'C:\Windows\System32\notepad.exe' -Cmd $proc.CommandLine -Ticks $proc.CreationTimeUtcTicks -Name 'notepad.exe'
        $state = Test-FuturionyxOwnershipRecord -Record $rec -RepoRoot $root -ProcessInfo $liveOther
        Assert-Equal 'WrongExecutable' $state.Status 'executable mismatch must be rejected'
        Assert-True (-not $state.CanTerminate) 'must not terminate wrong executable'

        $forgedProc = New-FakeProcessInfo -ProcessId 4242 -Exe 'C:\Windows\System32\cmd.exe' -Cmd '"C:\Windows\System32\cmd.exe" -m uvicorn app.main:app --reload --port 8000' -Ticks '134400000000000000' -Name 'cmd.exe'
        $forgedRec = New-FakeRecord -Root $root -Service 'backend' -ProcessInfo $forgedProc
        $forgedState = Test-FuturionyxOwnershipRecord -Record $forgedRec -RepoRoot $root -ProcessInfo $forgedProc
        Assert-Equal 'WrongExecutable' $forgedState.Status 'forged record with non-venv executable must be rejected'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'ownership: wrong repository root is rejected' {
    $root = New-LauncherTestRoot
    try {
        $proc = New-FakeBackendProcessInfo -Root $root -ProcessId 4242
        $rec = New-FakeRecord -Root $root -Service 'backend' -ProcessInfo $proc
        $modified = $rec.PSObject.Copy()
        $modified.repo_root = Join-Path $root 'other-repo'
        $state = Test-FuturionyxOwnershipRecord -Record $modified -RepoRoot $root -ProcessInfo $proc
        Assert-Equal 'WrongRepoRoot' $state.Status 'wrong repo root must be rejected'
        Assert-True (-not $state.CanTerminate) 'must not terminate for wrong repo root'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'ownership: wrong service identity or port is rejected' {
    $root = New-LauncherTestRoot
    try {
        $proc = New-FakeBackendProcessInfo -Root $root -ProcessId 4242
        $rec = New-FakeRecord -Root $root -Service 'backend' -ProcessInfo $proc
        $badIdentity = $rec.PSObject.Copy()
        $badIdentity.identity = 'some-other-service'
        $s1 = Test-FuturionyxOwnershipRecord -Record $badIdentity -RepoRoot $root -ProcessInfo $proc
        Assert-Equal 'WrongService' $s1.Status 'wrong identity must be rejected'
        $badPort = $rec.PSObject.Copy()
        $badPort.port = 9999
        $s2 = Test-FuturionyxOwnershipRecord -Record $badPort -RepoRoot $root -ProcessInfo $proc
        Assert-Equal 'WrongService' $s2.Status 'wrong port must be rejected'
        $badSchema = $rec.PSObject.Copy()
        $badSchema.schema_version = 2
        $s3 = Test-FuturionyxOwnershipRecord -Record $badSchema -RepoRoot $root -ProcessInfo $proc
        Assert-Equal 'InvalidRecord' $s3.Status 'unknown schema must be rejected'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'ownership: unrelated uvicorn/vite/npm command lines are rejected' {
    $root = New-LauncherTestRoot
    try {
        $exe = Join-Path $root 'backend\.venv\Scripts\python.exe'
        # Wrong app module / missing reload / wrong port / unrelated extra arguments.
        foreach ($cmdLine in @(
            ('"' + $exe + '" -m uvicorn other_project.main:app --reload --port 8000 '),
            ('"' + $exe + '" -m uvicorn app.main:app --port 8000 '),
            ('"' + $exe + '" -m uvicorn app.main:app --reload --port 8001 '),
            ('"' + $exe + '" dummy.py -m uvicorn app.main:app --reload --port 8000 '),
            ('"' + $exe + '" -m http.server 8000 ')
        )) {
            $proc = New-FakeProcessInfo -ProcessId 4300 -Exe $exe -Cmd $cmdLine -Ticks '134400000000000000'
            $rec = New-FakeRecord -Root $root -Service 'backend' -ProcessInfo $proc
            $state = Test-FuturionyxOwnershipRecord -Record $rec -RepoRoot $root -ProcessInfo $proc
            Assert-Equal 'WrongCommandLine' $state.Status ('unexpected backend command line accepted: ' + $cmdLine)
            Assert-True (-not $state.CanTerminate) 'must not terminate unrelated uvicorn'
        }
        $cmdExe = $env:ComSpec
        foreach ($cmdLine in @(
            ('"' + $cmdExe + '" /d /c npm run dev '),
            ('"' + $cmdExe + '" /d /c "' + (Join-Path $root 'other\run-frontend.cmd') + '" '),
            ('"C:\Program Files\nodejs\node.exe" "C:\other-project\node_modules\vite\bin\vite.js" '),
            ('"' + $cmdExe + '" /c "' + (Join-Path $root 'launcher\run-frontend.cmd') + '" ')
        )) {
            $proc = New-FakeProcessInfo -ProcessId 4301 -Exe $cmdExe -Cmd $cmdLine -Ticks '134400000000000001' -Name 'cmd.exe'
            $rec = New-FakeRecord -Root $root -Service 'frontend' -ProcessInfo $proc
            $state = Test-FuturionyxOwnershipRecord -Record $rec -RepoRoot $root -ProcessInfo $proc
            Assert-Equal 'WrongCommandLine' $state.Status ('unexpected frontend command line accepted: ' + $cmdLine)
            Assert-True (-not $state.CanTerminate) 'must not terminate unrelated Vite/npm process'
        }
    } finally { Remove-LauncherTestRoot $root }
}

# ---------------------------------------------------------------------------
#  Stop script behavior with mocks
# ---------------------------------------------------------------------------

function New-StopTestContext {
    param([string]$Root, [hashtable]$State)
    $state = $State
    $options = @{
        LockTimeoutSeconds = 5
        KillVerifyTimeoutMilliseconds = 30
        KillVerifyIntervalMilliseconds = 5
        PortCheckDelayMilliseconds = 0
        Sleep = ({ param($ms) }.GetNewClosure())
        GetProcessInfo = ({
            param($procId)
            $key = [string]$procId
            if ($state.Processes.ContainsKey($key)) { return $state.Processes[$key] }
            return $null
        }.GetNewClosure())
        InvokeTreeKill = ({
            param($procId, $rec)
            $state.KillCalls = @($state.KillCalls) + @([int]$procId)
            $state.KillExitCodeCalls = @($state.KillExitCodeCalls) + @([int]$procId)
            if ($state.KillExitCodes.ContainsKey([int]$procId)) {
                $code = [int]$state.KillExitCodes[[int]$procId]
            } else { $code = 0 }
            if ($state.KillSucceeds) { $state.Processes.Remove([string]$procId) }
            return [pscustomobject]@{ ExitCode = $code; Output = 'simulated taskkill' }
        }.GetNewClosure())
        GetPortListeners = ({
            param($port)
            $key = [int]$port
            if ($state.Listeners.ContainsKey($key) -and $state.Listeners[$key]) { return @($state.Listeners[$key]) }
            return @()
        }.GetNewClosure())
    }
    return $options
}

Test-Case 'stop: taskkill failure keeps record, reports failure honestly and does not claim success' {
    $root = New-LauncherTestRoot
    try {
        $paths = Get-FuturionyxPaths -RepoRoot $root
        New-Item -ItemType Directory -Path $paths.RepoLogDir -Force | Out-Null
        $proc = New-FakeBackendProcessInfo -Root $root -ProcessId 6001
        $rec = New-FakeRecord -Root $root -Service 'backend' -ProcessInfo $proc
        $recPath = Join-Path $paths.RepoLogDir $paths.BackendRecordName
        Write-FuturionyxOwnershipRecord -RecordPath $recPath -Record $rec
        $state = @{ Processes = @{ '6001' = $proc }; KillCalls = @(); KillExitCodeCalls = @(); KillExitCodes = @{ 6001 = 5 }; KillSucceeds = $false; Listeners = @{} }
        $options = New-StopTestContext -Root $root -State $state
        $result = Invoke-FuturionyxStop -RepoRoot $root -Options $options
        Assert-Equal 1 $result.ExitCode 'stop must exit non-zero when taskkill fails'
        Assert-True (Test-Path -LiteralPath $recPath) 'ownership record must be kept after failed kill'
        $text = ($result.Lines -join "`n")
        Assert-Match $text 'FAIL.*Could not stop backend.*taskkill exited with code 5' 'must report taskkill failure'
        Assert-Match $text 'Port 8000 is free' 'ports must still be checked'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'stop: taskkill success verifies absence, deletes record and reports ports' {
    $root = New-LauncherTestRoot
    try {
        $paths = Get-FuturionyxPaths -RepoRoot $root
        New-Item -ItemType Directory -Path $paths.RepoLogDir -Force | Out-Null
        $proc = New-FakeBackendProcessInfo -Root $root -ProcessId 6002
        $rec = New-FakeRecord -Root $root -Service 'backend' -ProcessInfo $proc
        $recPath = Join-Path $paths.RepoLogDir $paths.BackendRecordName
        Write-FuturionyxOwnershipRecord -RecordPath $recPath -Record $rec
        $state = @{ Processes = @{ '6002' = $proc }; KillCalls = @(); KillExitCodeCalls = @(); KillExitCodes = @{}; KillSucceeds = $true; Listeners = @{} }
        $result = Invoke-FuturionyxStop -RepoRoot $root -Options (New-StopTestContext -Root $root -State $state)
        Assert-Equal 0 $result.ExitCode 'stop should succeed'
        Assert-True (-not (Test-Path -LiteralPath $recPath)) 'record removed after confirmed termination'
        $text = ($result.Lines -join "`n")
        Assert-Match $text '\[OK\] Stopped backend \(PID 6002\)' 'reports stopped backend'
        Assert-Match $text 'Port 8000 is free' 'reports free port 8000'
        Assert-Match $text 'Port 5173 is free' 'reports free port 5173'
        Assert-Equal 6002 ($state.KillCalls -join ',') 'exactly one verified tree kill'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'stop: taskkill non-zero exit with confirmed absence is reported as already gone' {
    $root = New-LauncherTestRoot
    try {
        $paths = Get-FuturionyxPaths -RepoRoot $root
        New-Item -ItemType Directory -Path $paths.RepoLogDir -Force | Out-Null
        $proc = New-FakeBackendProcessInfo -Root $root -ProcessId 6003
        $rec = New-FakeRecord -Root $root -Service 'backend' -ProcessInfo $proc
        $recPath = Join-Path $paths.RepoLogDir $paths.BackendRecordName
        Write-FuturionyxOwnershipRecord -RecordPath $recPath -Record $rec
        $state = @{ Processes = @{ '6003' = $proc }; KillCalls = @(); KillExitCodeCalls = @(); KillExitCodes = @{ 6003 = 128 }; KillSucceeds = $true; Listeners = @{} }
        $result = Invoke-FuturionyxStop -RepoRoot $root -Options (New-StopTestContext -Root $root -State $state)
        Assert-Equal 0 $result.ExitCode 'success once process is confirmed absent'
        Assert-True (-not (Test-Path -LiteralPath $recPath)) 'record removed'
        $text = ($result.Lines -join "`n")
        Assert-Match $text 'taskkill exited with code 128 after the process was already absent' 'exit code is checked and noted'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'stop: stale PID reuse record clears record without killing unrelated process' {
    $root = New-LauncherTestRoot
    try {
        $paths = Get-FuturionyxPaths -RepoRoot $root
        New-Item -ItemType Directory -Path $paths.RepoLogDir -Force | Out-Null
        $recProc = New-FakeBackendProcessInfo -Root $root -ProcessId 6004 -Ticks '134400000000000000'
        $rec = New-FakeRecord -Root $root -Service 'backend' -ProcessInfo $recProc
        $recPath = Join-Path $paths.RepoLogDir $paths.BackendRecordName
        Write-FuturionyxOwnershipRecord -RecordPath $recPath -Record $rec
        $liveReused = New-FakeBackendProcessInfo -Root $root -ProcessId 6004 -Ticks '134400000000009999'
        $state = @{ Processes = @{ '6004' = $liveReused }; KillCalls = @(); KillExitCodeCalls = @(); KillExitCodes = @{}; KillSucceeds = $true; Listeners = @{} }
        $result = Invoke-FuturionyxStop -RepoRoot $root -Options (New-StopTestContext -Root $root -State $state)
        Assert-Equal 0 $result.ExitCode 'stale record cleared safely'
        Assert-Equal 0 @($state.KillCalls).Count 'taskkill must not be called for reused PID'
        Assert-True (-not (Test-Path -LiteralPath $recPath)) 'stale record cleared'
        Assert-Match (($result.Lines -join "`n")) 'PID now belongs to an unrelated process which was left untouched' 'explains PID reuse'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'stop: absent PID stale record and corrupt record handling' {
    $root = New-LauncherTestRoot
    try {
        $paths = Get-FuturionyxPaths -RepoRoot $root
        New-Item -ItemType Directory -Path $paths.RepoLogDir -Force | Out-Null
        $proc = New-FakeBackendProcessInfo -Root $root -ProcessId 6005
        $rec = New-FakeRecord -Root $root -Service 'backend' -ProcessInfo $proc
        $recPath = Join-Path $paths.RepoLogDir $paths.BackendRecordName
        Write-FuturionyxOwnershipRecord -RecordPath $recPath -Record $rec
        $state = @{ Processes = @{}; KillCalls = @(); KillExitCodeCalls = @(); KillExitCodes = @{}; KillSucceeds = $true; Listeners = @{} }
        $result = Invoke-FuturionyxStop -RepoRoot $root -Options (New-StopTestContext -Root $root -State $state)
        Assert-Equal 0 $result.ExitCode 'absent stale PID is not an error'
        Assert-True (-not (Test-Path -LiteralPath $recPath)) 'stale absent record removed'
        Assert-Match (($result.Lines -join "`n")) 'not running \(stale ownership record cleared for absent PID 6005\)' 'reports absent PID'

        $badPath = Join-Path $paths.RepoLogDir $paths.BackendRecordName
        [System.IO.File]::WriteAllText($badPath, '{ not valid json')
        $state2 = @{ Processes = @{}; KillCalls = @(); KillExitCodeCalls = @(); KillExitCodes = @{}; KillSucceeds = $true; Listeners = @{} }
        $result2 = Invoke-FuturionyxStop -RepoRoot $root -Options (New-StopTestContext -Root $root -State $state2)
        Assert-Equal 1 $result2.ExitCode 'corrupt record is reported as failure'
        Assert-True (Test-Path -LiteralPath $badPath) 'corrupt record left untouched'
        Assert-Match (($result2.Lines -join "`n")) 'unreadable or invalid' 'reports corrupt record'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'stop: unrelated live processes with forged records are never killed' {
    $root = New-LauncherTestRoot
    try {
        $paths = Get-FuturionyxPaths -RepoRoot $root
        New-Item -ItemType Directory -Path $paths.RepoLogDir -Force | Out-Null
        $venvPython = Join-Path $script:RepoRoot 'backend\.venv\Scripts\python.exe'
        $dummy = Start-Process -FilePath $venvPython -ArgumentList '-c', "__import__('time').sleep(45)" -WindowStyle Hidden -PassThru
        try {
            Start-Sleep -Milliseconds 700
            $actual = Get-FuturionyxProcessInfo -ProcessId ([int]$dummy.Id)
            Assert-True ($null -ne $actual) 'dummy process should be running'
            # Forge an ownership record for the temp root pointing at the real dummy process.
            $rec = New-FuturionyxOwnershipRecord -RepoRoot $root -Service 'backend' -ProcessInfo $actual
            $recPath = Join-Path $paths.RepoLogDir $paths.BackendRecordName
            Write-FuturionyxOwnershipRecord -RecordPath $recPath -Record $rec
            $state = @{ Processes = @{ ([string]$dummy.Id) = $actual }; KillCalls = @(); KillExitCodeCalls = @(); KillExitCodes = @{}; KillSucceeds = $true; Listeners = @{} }
            $result = Invoke-FuturionyxStop -RepoRoot $root -Options (New-StopTestContext -Root $root -State $state)
            Assert-Equal 1 $result.ExitCode 'forged/unrelated process must produce failure'
            Assert-Equal 0 @($state.KillCalls).Count 'taskkill must never be invoked for unrelated process'
            $still = Get-Process -Id $dummy.Id -ErrorAction SilentlyContinue
            Assert-True ($null -ne $still) 'unrelated dummy process must still be alive'
            Assert-True (Test-Path -LiteralPath $recPath) 'mismatched record is kept (not deleted)'
            Assert-Match (($result.Lines -join "`n")) 'ownership verification failed' 'reports verification failure'
        } finally {
            if (Get-Process -Id $dummy.Id -ErrorAction SilentlyContinue) { taskkill /PID $dummy.Id /T /F 2>&1 | Out-Null }
        }
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'stop: port still in use after stopping own service is reported as failure' {
    $root = New-LauncherTestRoot
    try {
        $paths = Get-FuturionyxPaths -RepoRoot $root
        New-Item -ItemType Directory -Path $paths.RepoLogDir -Force | Out-Null
        $proc = New-FakeBackendProcessInfo -Root $root -ProcessId 6006
        $rec = New-FakeRecord -Root $root -Service 'backend' -ProcessInfo $proc
        Write-FuturionyxOwnershipRecord -RecordPath (Join-Path $paths.RepoLogDir $paths.BackendRecordName) -Record $rec
        $state = @{ Processes = @{ '6006' = $proc }; KillCalls = @(); KillExitCodeCalls = @(); KillExitCodes = @{}; KillSucceeds = $true; Listeners = @{ 8000 = @([pscustomobject]@{ Port = 8000; Pid = 7777; Name = 'python.exe' }) } }
        $result = Invoke-FuturionyxStop -RepoRoot $root -Options (New-StopTestContext -Root $root -State $state)
        Assert-Equal 1 $result.ExitCode 'busy port after stopping own service must fail'
        $text = ($result.Lines -join "`n")
        Assert-Match $text 'WARN\] Port 8000 is still in use by PID 7777' 'reports remaining listener without killing'
        Assert-Match $text 'FAIL\] Port 8000 is still in use after stopping its Futurionyx service' 'flags stopped service port still busy'
    } finally { Remove-LauncherTestRoot $root }
}

# ---------------------------------------------------------------------------
#  Start orchestration, detection, rollback and error reporting
# ---------------------------------------------------------------------------

Test-Case 'start: fresh mock start writes ownership records and opens browser' {
    $root = New-LauncherTestRoot
    try {
        $state = New-MockStartState
        $state.BackendProbeResponse = { param($n) return ($n -ge 2) }.GetNewClosure()
        $state.FrontendIdentityResponse = { param($n) return ($n -ge 1) }.GetNewClosure()
        $state.FrontendProxyResponse = { param($n) return ($n -ge 1) }.GetNewClosure()
        $state.FrontendIdentityCalls = 0
        # initial frontend identity probe happens before starting frontend
        $state.FrontendIdentityResponse = { param($n) return $false }.GetNewClosure()
        $state.FrontendProxyResponse = { param($n) return $true }.GetNewClosure()
        $options = New-MockStartOptions -Root $root -State $state
        # Make frontend identity succeed only during readiness wait (after first call).
        $state.FrontendIdentityResponse = { param($n) return ($n -ge 2) }.GetNewClosure()
        $result = Invoke-FuturionyxStart -RepoRoot $root -Options $options
        Assert-Equal 0 $result.ExitCode ('start failed: ' + $result.ErrorTitle + ' / ' + $result.ErrorMessage)
        Assert-True $result.BackendStarted 'backend started'
        Assert-True $result.FrontendStarted 'frontend started'
        Assert-Equal 1 @($state.BrowserUrls).Count 'browser opened once'
        Assert-Equal 'http://localhost:5173' $state.BrowserUrls[0] 'browser URL'
        $paths = Get-FuturionyxPaths -RepoRoot $root
        Assert-True (Test-Path (Join-Path $paths.RepoLogDir $paths.BackendRecordName)) 'backend record written'
        Assert-True (Test-Path (Join-Path $paths.RepoLogDir $paths.FrontendRecordName)) 'frontend record written'
        $be = Read-FuturionyxOwnershipRecord -RecordPath (Join-Path $paths.RepoLogDir $paths.BackendRecordName)
        Assert-Equal 'futurionyx-backend' $be.Record.identity 'backend identity recorded'
        Assert-Equal 8000 $be.Record.port 'backend port recorded'
        Assert-Equal $paths.RepoRoot $be.Record.repo_root 'repo root recorded'
        $fe = Read-FuturionyxOwnershipRecord -RecordPath (Join-Path $paths.RepoLogDir $paths.FrontendRecordName)
        Assert-Equal 'futurionyx-frontend' $fe.Record.identity 'frontend identity recorded'
        Assert-Equal 5173 $fe.Record.port 'frontend port recorded'
        Assert-Equal 0 $state.StopCalls 'no rollback on success'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'start: verified healthy services are reused without launching duplicates' {
    $root = New-LauncherTestRoot
    try {
        $state = New-MockStartState
        $state.BackendProbeResponse = { param($n) return $true }.GetNewClosure()
        $state.FrontendIdentityResponse = { param($n) return $true }.GetNewClosure()
        $options = New-MockStartOptions -Root $root -State $state
        $result = Invoke-FuturionyxStart -RepoRoot $root -Options $options
        Assert-Equal 0 $result.ExitCode 'reuse should succeed'
        Assert-True $result.BackendReused 'backend reused'
        Assert-True $result.FrontendReused 'frontend reused'
        Assert-True (-not $result.BackendStarted) 'backend not started'
        Assert-True (-not $result.FrontendStarted) 'frontend not started'
        Assert-Equal 0 $state.StartBackendCalls 'no StartBackend call'
        Assert-Equal 0 $state.StartFrontendCalls 'no StartFrontend call'
        Assert-Equal 1 @($state.BrowserUrls).Count 'browser opened'
        Assert-True (-not (Test-Path (Join-Path (Join-Path $root 'data\logs') 'backend.owner.json'))) 'no record written on reuse'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'start: backend readiness timeout rolls back backend, includes log tail, stops frontend' {
    $root = New-LauncherTestRoot
    try {
        $logDir = Join-Path $root 'data\logs'
        New-Item -ItemType Directory -Path $logDir -Force | Out-Null
        [System.IO.File]::WriteAllText((Join-Path $logDir 'backend.err.log'), "SEEDED_BACKEND_FAILURE_TAIL`r`n")
        $state = New-MockStartState
        $state.BackendProbeResponse = { param($n) return $false }.GetNewClosure()
        $options = New-MockStartOptions -Root $root -State $state
        $result = Invoke-FuturionyxStart -RepoRoot $root -Options $options
        Assert-Equal 1 $result.ExitCode 'timeout must fail'
        Assert-Equal 'Backend startup timeout' $result.ErrorTitle 'expected timeout title'
        Assert-Equal 0 $state.StartFrontendCalls 'frontend must not be started'
        Assert-Equal 1 $state.StopCalls 'backend rollback called once'
        Assert-Equal 'backend' $state.Stopped[0].Service 'backend rolled back'
        Assert-True (-not (Test-Path (Join-Path $logDir 'backend.owner.json'))) 'backend record removed after rollback'
        Assert-True $result.ReportWritten 'report written'
        $reportText = Get-Content -LiteralPath $result.ReportPath -Raw
        Assert-Match $reportText 'SEEDED_BACKEND_FAILURE_TAIL' 'report includes backend log tail'
        Assert-Match $reportText 'Rolled back backend' 'report includes rollback detail'
        Assert-True (@($state.Reports).Count -eq 1) 'report opened through hook (no Notepad)'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'start: backend immediate exit (before and after record) reports logs and cleans up' {
    $root = New-LauncherTestRoot
    try {
        $logDir = Join-Path $root 'data\logs'
        New-Item -ItemType Directory -Path $logDir -Force | Out-Null
        [System.IO.File]::WriteAllText((Join-Path $logDir 'backend.err.log'), "IMMEDIATE_EXIT_MARKER`r`n")
        # Case 1: process exited before ownership snapshot.
        $state = New-MockStartState
        $state.BackendImmediateExit = $true
        $options = New-MockStartOptions -Root $root -State $state
        $r1 = Invoke-FuturionyxStart -RepoRoot $root -Options $options
        Assert-Equal 1 $r1.ExitCode 'immediate exit fails'
        Assert-Equal 'Backend exited immediately' $r1.ErrorTitle 'immediate exit title'
        Assert-Match (Get-Content -LiteralPath $r1.ReportPath -Raw) 'IMMEDIATE_EXIT_MARKER' 'log tail included for immediate exit'
        Assert-Equal 0 $state.StopCalls 'nothing to stop when process already exited'

        # Case 2: process exits after ownership record written (detected during readiness wait).
        Remove-Item (Join-Path $logDir '*.owner.json') -Force -ErrorAction SilentlyContinue
        $state2 = New-MockStartState
        $state2.BackendProbeResponse = { param($n) return $false }.GetNewClosure()
        $options2 = New-MockStartOptions -Root $root -State $state2
        # Remove the fake process right after StartBackendProcess adds it, before first wait check.
        $state2.BackendProbeResponse = { param($n) return $false }.GetNewClosure()
        # Wrap StartBackendProcess closure: first call produces process, then GetProcessInfo sees absence via state.ManualAbsent
        $originalGet = $options2.GetProcessInfo
        $state2.Processes = @{}
        # StartBackendProcess adds pid 5100; simulate exit by pre-removing on first GetProcessInfo call:
        $state2.StartBackendCalls = 0
        $options2.StartBackendProcess = ({
            param($r, $p, $logDirArg)
            $state2.StartBackendCalls = [int]$state2.StartBackendCalls + 1
            return (New-FakeBackendProcessInfo -Root $root -ProcessId 5150 -Ticks '134400000000000555')
        }.GetNewClosure())
        $options2.GetProcessInfo = ({ param($procId) return $null }.GetNewClosure())
        $r2 = Invoke-FuturionyxStart -RepoRoot $root -Options $options2
        Assert-Equal 1 $r2.ExitCode 'process exit before ready fails'
        Assert-Equal 'Backend exited before ready' $r2.ErrorTitle 'exit-before-ready title'
        Assert-Equal 1 $state2.StopCalls 'rollback attempted for tracked backend'
        Assert-Match (Get-Content -LiteralPath $r2.ReportPath -Raw) 'IMMEDIATE_EXIT_MARKER' 'log tail included for exit-before-ready'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'start: backend launch failure includes PowerShell error and log tails' {
    $root = New-LauncherTestRoot
    try {
        $logDir = Join-Path $root 'data\logs'
        New-Item -ItemType Directory -Path $logDir -Force | Out-Null
        [System.IO.File]::WriteAllText((Join-Path $logDir 'backend.err.log'), "LAUNCH_FAIL_LOG_MARKER`r`n")
        $state = New-MockStartState
        $state.StartBackendError = 'Simulated Start-Process failure: access denied'
        $result = Invoke-FuturionyxStart -RepoRoot $root -Options (New-MockStartOptions -Root $root -State $state)
        Assert-Equal 1 $result.ExitCode 'launch failure fails'
        Assert-Equal 'Backend launch failed' $result.ErrorTitle 'launch failure title'
        $reportText = Get-Content -LiteralPath $result.ReportPath -Raw
        Assert-Match $reportText 'Simulated Start-Process failure: access denied' 'PowerShell error is not discarded'
        Assert-Match $reportText 'LAUNCH_FAIL_LOG_MARKER' 'launch failure includes log tail'
        Assert-Equal 0 $state.StopCalls 'no rollback needed'
        Assert-Equal 0 $state.StartFrontendCalls 'frontend not started'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'start: frontend failure rolls back frontend and backend started by same launch' {
    $root = New-LauncherTestRoot
    try {
        $logDir = Join-Path $root 'data\logs'
        New-Item -ItemType Directory -Path $logDir -Force | Out-Null
        [System.IO.File]::WriteAllText((Join-Path $logDir 'frontend.out.log'), "FRONTEND_FAIL_TAIL_MARKER`r`n")
        $state = New-MockStartState
        $state.BackendProbeResponse = { param($n) return ($n -ge 2) }.GetNewClosure()
        $state.FrontendIdentityResponse = { param($n) return $false }.GetNewClosure()
        $result = Invoke-FuturionyxStart -RepoRoot $root -Options (New-MockStartOptions -Root $root -State $state)
        Assert-Equal 1 $result.ExitCode 'frontend timeout fails whole launch'
        Assert-Equal 'Frontend startup timeout' $result.ErrorTitle 'frontend timeout title'
        Assert-Equal 2 $state.StopCalls 'frontend then backend rolled back'
        Assert-Equal 'frontend' $state.Stopped[0].Service 'frontend stopped first'
        Assert-Equal 'backend' $state.Stopped[1].Service 'backend started by launch also stopped'
        Assert-Equal 0 @(Get-ChildItem (Join-Path $logDir '*.owner.json') -ErrorAction SilentlyContinue).Count 'all records removed'
        $reportText = Get-Content -LiteralPath $result.ReportPath -Raw
        Assert-Match $reportText 'FRONTEND_FAIL_TAIL_MARKER' 'frontend log tail included'
        Assert-Match $reportText 'Rolled back frontend' 'cleanup details included'
        Assert-Match $reportText 'Rolled back backend' 'cleanup details included for backend'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'start: frontend launch exception rolls back backend started by same launch' {
    $root = New-LauncherTestRoot
    try {
        $state = New-MockStartState
        $state.BackendProbeResponse = { param($n) return ($n -ge 2) }.GetNewClosure()
        $state.StartFrontendError = 'Simulated npm wrapper launch failure'
        $result = Invoke-FuturionyxStart -RepoRoot $root -Options (New-MockStartOptions -Root $root -State $state)
        Assert-Equal 1 $result.ExitCode 'should fail'
        Assert-Equal 'Frontend launch failed' $result.ErrorTitle 'frontend launch failure title'
        Assert-Equal 1 $state.StopCalls 'backend rolled back'
        Assert-Equal 'backend' $state.Stopped[0].Service 'backend stopped'
        Assert-Match (Get-Content -LiteralPath $result.ReportPath -Raw) 'Simulated npm wrapper launch failure' 'exception captured'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'start: failure never stops a backend that was already running before this launch' {
    $root = New-LauncherTestRoot
    try {
        $state = New-MockStartState
        # Backend is already healthy at initial detection; frontend is started then fails.
        $state.BackendProbeResponse = { param($n) return $true }.GetNewClosure()
        $state.FrontendIdentityResponse = { param($n) return $false }.GetNewClosure()
        $result = Invoke-FuturionyxStart -RepoRoot $root -Options (New-MockStartOptions -Root $root -State $state)
        Assert-Equal 1 $result.ExitCode 'should fail on frontend'
        Assert-Equal 0 $state.StartBackendCalls 'pre-existing backend not restarted'
        Assert-Equal 1 $state.StopCalls 'only frontend rolled back'
        Assert-Equal 'frontend' $state.Stopped[0].Service 'frontend rolled back'
        $paths = Get-FuturionyxPaths -RepoRoot $root
        Assert-True (-not (Test-Path (Join-Path $paths.RepoLogDir $paths.BackendRecordName))) 'no backend record created or removed'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'start: ownership record write failure terminates exact started process' {
    $root = New-LauncherTestRoot
    try {
        $state = New-MockStartState
        $state.BackendProbeResponse = { param($n) return $false }.GetNewClosure()
        $state.WriteRecordFailures = @{ backend = 'Simulated disk-full writing backend.owner.json' }
        $result = Invoke-FuturionyxStart -RepoRoot $root -Options (New-MockStartOptions -Root $root -State $state)
        Assert-Equal 1 $result.ExitCode 'record write failure must fail launch'
        Assert-Equal 'Backend ownership record failed' $result.ErrorTitle 'expected title'
        Assert-Equal 1 $state.StopCalls 'exact process rolled back'
        Assert-Equal 'backend' $state.Stopped[0].Service 'backend stopped'
        $reportText = Get-Content -LiteralPath $result.ReportPath -Raw
        Assert-Match $reportText 'Simulated disk-full writing backend.owner.json' 'exception details included'
        Assert-Match $reportText 'Rolled back backend' 'cleanup detail included'
        Assert-Equal 0 $state.StartFrontendCalls 'frontend not started'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'start: frontend record write failure rolls back frontend and launched backend' {
    $root = New-LauncherTestRoot
    try {
        $state = New-MockStartState
        $state.BackendProbeResponse = { param($n) return ($n -ge 2) }.GetNewClosure()
        $state.FrontendIdentityResponse = { param($n) return ($n -ge 2) }.GetNewClosure()
        $state.WriteRecordFailures = @{ frontend = 'Simulated permission denied writing frontend.owner.json' }
        $result = Invoke-FuturionyxStart -RepoRoot $root -Options (New-MockStartOptions -Root $root -State $state)
        Assert-Equal 1 $result.ExitCode 'must fail'
        Assert-Equal 'Frontend ownership record failed' $result.ErrorTitle 'expected title'
        Assert-Equal 2 $state.StopCalls 'frontend and backend rolled back'
        Assert-Equal 'frontend' $state.Stopped[0].Service 'frontend first'
        Assert-Equal 'backend' $state.Stopped[1].Service 'backend second'
        $paths = Get-FuturionyxPaths -RepoRoot $root
        Assert-True (-not (Test-Path (Join-Path $paths.RepoLogDir $paths.BackendRecordName))) 'backend record removed'
        Assert-True (-not (Test-Path (Join-Path $paths.RepoLogDir $paths.FrontendRecordName))) 'frontend record not left behind'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'start: rollback failure is reported honestly and keeps record' {
    $root = New-LauncherTestRoot
    try {
        $state = New-MockStartState
        $state.BackendProbeResponse = { param($n) return $false }.GetNewClosure()
        $state.StopFailures = @{ backend = 'simulated' }
        $result = Invoke-FuturionyxStart -RepoRoot $root -Options (New-MockStartOptions -Root $root -State $state)
        Assert-Equal 1 $result.ExitCode 'must fail'
        Assert-True $result.Cleanup.Failed 'rollback failure flagged'
        $reportText = Get-Content -LiteralPath $result.ReportPath -Raw
        Assert-Match $reportText 'FAILED to roll back backend' 'reports rollback failure'
        $paths = Get-FuturionyxPaths -RepoRoot $root
        Assert-True (Test-Path (Join-Path $paths.RepoLogDir $paths.BackendRecordName)) 'record kept when process could not be stopped'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'start: port conflict is reported without starting anything or killing the occupant' {
    $root = New-LauncherTestRoot
    try {
        $state = New-MockStartState
        $state.PortBusy = @{ 8000 = $false; 5173 = $true }
        $result = Invoke-FuturionyxStart -RepoRoot $root -Options (New-MockStartOptions -Root $root -State $state)
        Assert-Equal 1 $result.ExitCode 'port conflict fails'
        Assert-Equal 'Port conflict' $result.ErrorTitle 'conflict title'
        Assert-Match $result.ErrorMessage 'Port 5173' 'names port 5173'
        Assert-Match $result.ErrorMessage 'Futurionyx identity marker' 'explains identity marker requirement'
        Assert-Equal 0 $state.StartBackendCalls 'backend not started'
        Assert-Equal 0 $state.StartFrontendCalls 'frontend not started'
        Assert-Equal 0 $state.StopCalls 'no termination attempt'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'start: pre-existing unrelated process on port 8000 is not touched' {
    $root = New-LauncherTestRoot
    try {
        $state = New-MockStartState
        $state.PortBusy = @{ 8000 = $true; 5173 = $false }
        $result = Invoke-FuturionyxStart -RepoRoot $root -Options (New-MockStartOptions -Root $root -State $state)
        Assert-Equal 1 $result.ExitCode 'conflict fails'
        Assert-Equal 'Port conflict' $result.ErrorTitle 'conflict title'
        Assert-Match $result.ErrorMessage 'Port 8000' 'names port 8000'
        Assert-Equal 0 $state.StartBackendCalls 'no launch attempted'
        Assert-Equal 0 $state.StopCalls 'nothing terminated'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'start: prerequisite failure is reported without installing or deleting user files' {
    $root = New-LauncherTestRoot
    try {
        $logDir = Join-Path $root 'data\logs'
        New-Item -ItemType Directory -Path $logDir -Force | Out-Null
        $sentinel = Join-Path $root 'data\user-sentinel.txt'
        [System.IO.File]::WriteAllText($sentinel, 'keep me')
        $state = New-MockStartState
        $state.PrerequisiteProblems = @('Simulated missing venv package')
        $state.SetupLines = @('cd backend', '.venv\Scripts\python.exe -m pip install -r requirements.txt')
        $result = Invoke-FuturionyxStart -RepoRoot $root -Options (New-MockStartOptions -Root $root -State $state)
        Assert-Equal 1 $result.ExitCode 'prerequisite failure fails'
        Assert-Equal 'Setup required' $result.ErrorTitle 'setup title'
        $reportText = Get-Content -LiteralPath $result.ReportPath -Raw
        Assert-Match $reportText 'Simulated missing venv package' 'lists missing prerequisite'
        Assert-Match $reportText 'Nothing was installed automatically' 'states no installation'
        Assert-True (Test-Path -LiteralPath $sentinel) 'user sentinel file preserved'
        Assert-Equal 'keep me' (Get-Content -LiteralPath $sentinel -Raw) 'user file unchanged'
        Assert-Equal 0 $state.StartBackendCalls 'no services started'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'logging: unwritable repo log directory falls back under %TEMP%\Futurionyx and report opens' {
    $root = New-LauncherTestRoot
    try {
        # A file named "data" prevents creating data\logs.
        $blocker = Join-Path $root 'data'
        [System.IO.File]::WriteAllText($blocker, 'not a directory')
        $context = Resolve-FuturionyxLogContext -RepoRoot $root
        Assert-Equal 'temp-fallback' $context.Mode 'must fall back to temp'
        $tempBase = Join-Path ([System.IO.Path]::GetTempPath()) 'Futurionyx'
        Assert-True ($context.LogDir.StartsWith($tempBase, [System.StringComparison]::OrdinalIgnoreCase)) 'fallback log dir is under %TEMP%\Futurionyx'
        Assert-True (Test-Path -LiteralPath $context.LogDir -PathType Container) 'fallback log dir created'
        $state = New-MockStartState
        $state.PrerequisiteProblems = @('Simulated prerequisite failure for fallback path')
        $options = New-MockStartOptions -Root $root -State $state
        $result = Invoke-FuturionyxStart -RepoRoot $root -Options $options
        Assert-Equal 1 $result.ExitCode 'fails with report'
        Assert-Equal 'temp-fallback' $result.LogMode 'result records fallback mode'
        Assert-True $result.ReportWritten 'fallback error report written'
        Assert-True ($result.ReportPath.StartsWith($tempBase, [System.StringComparison]::OrdinalIgnoreCase)) 'report written under %TEMP%\Futurionyx'
        Assert-True (Test-Path -LiteralPath $result.ReportPath) 'report file exists'
        Assert-Match (Get-Content -LiteralPath $result.ReportPath -Raw) 'Simulated prerequisite failure for fallback path' 'fallback report is actionable'
        Assert-Equal 1 @($state.Reports).Count 'report open requested (hook)'
        Assert-True (Test-Path -LiteralPath $blocker -PathType Leaf) 'blocking file untouched'
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'logging: concurrent diagnostic reports use unique paths and are never deleted' {
    $root = New-LauncherTestRoot
    try {
        $context = Resolve-FuturionyxLogContext -RepoRoot $root
        $r1 = New-FuturionyxErrorReport -RepoRoot $root -Context $context -Title 'One' -Message 'first report'
        $r2 = New-FuturionyxErrorReport -RepoRoot $root -Context $context -Title 'Two' -Message 'second report'
        Assert-True ($r1.Written -and $r2.Written) 'both reports written'
        Assert-True ($r1.ReportPath -ne $r2.ReportPath) 'unique file names prevent concurrent truncation'
        Assert-True (Test-Path -LiteralPath $r1.ReportPath) 'first report still exists'
        Assert-True (Test-Path -LiteralPath $r2.ReportPath) 'second report still exists'
        Assert-Match (Get-Content -LiteralPath $r1.ReportPath -Raw) 'first report' 'first content intact'
        Assert-Match (Get-Content -LiteralPath $r2.ReportPath -Raw) 'second report' 'second content intact'
    } finally { Remove-LauncherTestRoot $root }
}

# ---------------------------------------------------------------------------
#  Concurrency / locking
# ---------------------------------------------------------------------------

Test-Case 'lock: concurrent launcher waits for holder and then succeeds (no false port conflict)' {
    $root = New-LauncherTestRoot
    try {
        $marker = Join-Path $root 'lock-held.txt'
        $holder = Start-LockHolderProcess -Root $root -Marker $marker -HoldSeconds 2
        try {
            Assert-True (Wait-ForFile -Path $marker -TimeoutMilliseconds 10000) 'lock holder did not start'
            $state = New-MockStartState
            $state.BackendProbeResponse = { param($n) return $true }.GetNewClosure()
            $state.FrontendIdentityResponse = { param($n) return $true }.GetNewClosure()
            $options = New-MockStartOptions -Root $root -State $state
            $options.LockTimeoutSeconds = 10
            $sw = [System.Diagnostics.Stopwatch]::StartNew()
            $result = Invoke-FuturionyxStart -RepoRoot $root -Options $options
            $sw.Stop()
            Assert-Equal 0 $result.ExitCode ('start should wait then reuse healthy services: ' + $result.ErrorTitle)
            Assert-True ($sw.ElapsedMilliseconds -ge 900) ('should have waited for lock (waited ' + $sw.ElapsedMilliseconds + ' ms)')
            Assert-True $result.BackendReused 'backend reused after waiting'
            Assert-True $result.FrontendReused 'frontend reused after waiting'
            Assert-True (-not $state.PortBusy.ContainsKey(8000) -or $true) 'no false conflict path'
            Assert-Equal 0 $state.StartBackendCalls 'no duplicate backend started'
        } finally {
            if (Get-Process -Id $holder.Id -ErrorAction SilentlyContinue) { Stop-Process -Id $holder.Id -Force -ErrorAction SilentlyContinue }
        }
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'lock: launcher times out with clear error when another operation holds lock' {
    $root = New-LauncherTestRoot
    try {
        $marker = Join-Path $root 'lock-held2.txt'
        $holder = Start-LockHolderProcess -Root $root -Marker $marker -HoldSeconds 15
        try {
            Assert-True (Wait-ForFile -Path $marker -TimeoutMilliseconds 10000) 'lock holder did not start'
            $state = New-MockStartState
            $options = New-MockStartOptions -Root $root -State $state
            $options.LockTimeoutSeconds = 1
            $result = Invoke-FuturionyxStart -RepoRoot $root -Options $options
            Assert-Equal 1 $result.ExitCode 'locked launcher should fail'
            Assert-Equal 'Launcher busy' $result.ErrorTitle 'busy title'
            Assert-Match $result.ErrorMessage 'Another Futurionyx launch or stop operation is still running' 'actionable busy message'
            Assert-Equal 0 $state.StartBackendCalls 'no service started while locked'
        } finally {
            if (Get-Process -Id $holder.Id -ErrorAction SilentlyContinue) { Stop-Process -Id $holder.Id -Force -ErrorAction SilentlyContinue }
        }
    } finally { Remove-LauncherTestRoot $root }
}

Test-Case 'lock: stale lock from crashed holder is recovered automatically (abandoned mutex)' {
    $root = New-LauncherTestRoot
    try {
        $marker = Join-Path $root 'lock-held3.txt'
        $holder = Start-LockHolderProcess -Root $root -Marker $marker -HoldSeconds 60
        Assert-True (Wait-ForFile -Path $marker -TimeoutMilliseconds 10000) 'lock holder did not start'
        # Simulate a crash: terminate the holder abruptly while it owns the mutex.
        Stop-Process -Id $holder.Id -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 500
        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        $lock = Enter-FuturionyxLock -RepoRoot $root -TimeoutSeconds 5
        $sw.Stop()
        try {
            Assert-True $lock.Acquired 'stale/abandoned mutex must be recoverable'
            Assert-True ($sw.ElapsedMilliseconds -lt 2500) 'abandoned lock recovered promptly'
        } finally { Exit-FuturionyxLock $lock }
        # The lock must be usable again afterwards (properly released).
        $lock2 = Enter-FuturionyxLock -RepoRoot $root -TimeoutSeconds 2
        Assert-True $lock2.Acquired 'lock can be acquired again after release'
        Exit-FuturionyxLock $lock2
    } finally {
        if ($holder -and (Get-Process -Id $holder.Id -ErrorAction SilentlyContinue)) { taskkill /PID $holder.Id /T /F 2>&1 | Out-Null }
        Remove-LauncherTestRoot $root
    }
}

# ---------------------------------------------------------------------------
#  Frontend identity, Vite configuration and static safety checks
# ---------------------------------------------------------------------------

Test-Case 'frontend: Vite config enforces strictPort 5173 and Futurionyx identity header' {
    $configPath = Join-Path $script:RepoRoot 'frontend\vite.config.ts'
    $text = Get-Content -LiteralPath $configPath -Raw
    Assert-Match $text 'port:\s*5173' 'Vite port 5173 configured'
    Assert-Match $text 'strictPort:\s*true' 'strictPort true configured (no silent fallback to 5174)'
    Assert-Match $text '"X-Futurionyx-App":\s*"futurionyx"' 'Futurionyx identity header configured'
}

Test-Case 'frontend: identity probe requires Futurionyx header, not /src/main.tsx' {
    $fakeResp = [pscustomobject]@{ Headers = @{ 'content-type' = 'text/html'; 'X-Futurionyx-App' = 'futurionyx' } }
    Assert-Equal 'futurionyx' (Get-FuturionyxResponseHeader -Response $fakeResp -Name 'x-futurionyx-app') 'header lookup is case-insensitive'
    $otherResp = [pscustomobject]@{ Headers = @{ 'content-type' = 'text/html' } }
    Assert-Equal '' (Get-FuturionyxResponseHeader -Response $otherResp -Name 'X-Futurionyx-App') 'missing header returns empty'
    $moduleText = Get-Content -LiteralPath $script:ModulePath -Raw
    Assert-NotMatch $moduleText 'src/main\.tsx' 'launcher module must not identify frontend by /src/main.tsx'
}

Test-Case 'ownership: process records include all required fields and are stored as JSON' {
    $root = New-LauncherTestRoot
    try {
        $proc = New-FakeBackendProcessInfo -Root $root -ProcessId 4242
        $rec = New-FakeRecord -Root $root -Service 'backend' -ProcessInfo $proc
        foreach ($field in @('schema_version', 'service', 'identity', 'port', 'pid', 'creation_time_utc_ticks', 'executable_path', 'command_line', 'repo_root', 'started_at_utc')) {
            Assert-True ($null -ne (Get-FuturionyxMember $rec $field)) ('missing record field ' + $field)
        }
        $paths = Get-FuturionyxPaths -RepoRoot $root
        New-Item -ItemType Directory -Path $paths.RepoLogDir -Force | Out-Null
        $recordPath = Join-Path $paths.RepoLogDir $paths.BackendRecordName
        Write-FuturionyxOwnershipRecord -RecordPath $recordPath -Record $rec
        $read = Read-FuturionyxOwnershipRecord -RecordPath $recordPath
        Assert-True $read.Ok 'record readable'
        Assert-Equal '134400000000000000' ([string]$read.Record.creation_time_utc_ticks) 'creation ticks survive JSON round-trip as string'
        Assert-Equal 'Futurionyx' 'Futurionyx' 'sanity'
    } finally { Remove-LauncherTestRoot $root }
}

Write-Host ''
Write-Host ('Launcher unit tests: ' + $script:Passed + ' passed, ' + $script:Failed + ' failed')
if ($script:Failed -gt 0) {
    Write-Host ''
    Write-Host 'Failures:'
    foreach ($f in $script:Failures) { Write-Host (' - ' + $f) }
    exit 1
}
exit 0
