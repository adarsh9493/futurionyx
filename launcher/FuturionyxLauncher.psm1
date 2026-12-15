#requires -Version 5.1
# ---------------------------------------------------------------------------
#  Futurionyx launcher core module
#
#  Shared implementation for start-futurionyx.bat / stop-futurionyx.bat:
#    - named-mutex serialization for launch and stop operations
#    - writable log directory resolution with a %TEMP%\Futurionyx fallback
#    - unique, non-destructive diagnostic reports with log tails
#    - strict process-ownership records and validation against PID reuse
#    - verified process-tree termination with taskkill exit-code checks
#    - readiness probes with a Futurionyx-specific frontend identity header
#    - rollback of services started by the current launch on any failure
# ---------------------------------------------------------------------------

$script:FuturionyxModuleDir = $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($script:FuturionyxModuleDir)) {
    $script:FuturionyxModuleDir = Split-Path -Parent $MyInvocation.MyCommand.Path
}

$script:FuturionyxServiceSpecs = @{
    backend = @{
        Service = 'backend'; Identity = 'futurionyx-backend'; Port = 8000
        RecordName = 'backend.owner.json'; LegacyPidName = 'backend.pid'
        OutLog = 'backend.out.log'; ErrLog = 'backend.err.log'
    }
    frontend = @{
        Service = 'frontend'; Identity = 'futurionyx-frontend'; Port = 5173
        RecordName = 'frontend.owner.json'; LegacyPidName = 'frontend.pid'
        OutLog = 'frontend.out.log'; ErrLog = 'frontend.err.log'
    }
}

$script:FuturionyxFrontendMarkerHeader = 'X-Futurionyx-App'
$script:FuturionyxFrontendMarkerValue = 'futurionyx'

# ---------------------------------------------------------------------------
#  Path, hash and member helpers
# ---------------------------------------------------------------------------

function Get-FuturionyxNormalizedPath {
    param([string]$Path)
    if ([string]::IsNullOrWhiteSpace($Path)) { return '' }
    try {
        return ([System.IO.Path]::GetFullPath($Path)).TrimEnd('\', '/')
    } catch {
        return $Path.Trim().TrimEnd('\', '/')
    }
}

function Test-FuturionyxPathsEqual {
    param([string]$PathA, [string]$PathB)
    $a = Get-FuturionyxNormalizedPath $PathA
    $b = Get-FuturionyxNormalizedPath $PathB
    if ($a.Length -eq 0 -or $b.Length -eq 0) { return $false }
    return [string]::Equals($a, $b, [System.StringComparison]::OrdinalIgnoreCase)
}

function Get-FuturionyxHash {
    param([string]$Text)
    $sha = [System.Security.Cryptography.SHA1]::Create()
    try {
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($Text.ToLowerInvariant())
        $hash = $sha.ComputeHash($bytes)
        return (-join ($hash[0..5] | ForEach-Object { $_.ToString('x2') }))
    } finally {
        $sha.Dispose()
    }
}

function Get-FuturionyxMember {
    param($Object, [string]$Name)
    if ($null -eq $Object) { return $null }
    if ($Object -is [System.Collections.IDictionary]) {
        if ($Object.Contains($Name)) { return $Object[$Name] }
        return $null
    }
    $prop = $Object.PSObject.Properties[$Name]
    if ($null -ne $prop) { return $prop.Value }
    return $null
}

function Get-FuturionyxPaths {
    param([string]$RepoRoot)
    if ([string]::IsNullOrWhiteSpace($RepoRoot)) {
        $RepoRoot = Split-Path -Parent $script:FuturionyxModuleDir
    }
    $root = Get-FuturionyxNormalizedPath $RepoRoot
    $hash = Get-FuturionyxHash $root
    $tempBase = Join-Path ([System.IO.Path]::GetTempPath()) 'Futurionyx'
    $fallbackRoot = Join-Path $tempBase $hash
    return [pscustomobject]@{
        RepoRoot = $root
        RepoLogDir = Join-Path (Join-Path $root 'data') 'logs'
        FallbackLogDir = Join-Path $fallbackRoot 'logs'
        FallbackRoot = $fallbackRoot
        Hash = $hash
        MutexName = ('Local\FuturionyxLauncher_' + $hash)
        BackendRecordName = $script:FuturionyxServiceSpecs.backend.RecordName
        FrontendRecordName = $script:FuturionyxServiceSpecs.frontend.RecordName
        BackendOutLog = $script:FuturionyxServiceSpecs.backend.OutLog
        BackendErrLog = $script:FuturionyxServiceSpecs.backend.ErrLog
        FrontendOutLog = $script:FuturionyxServiceSpecs.frontend.OutLog
        FrontendErrLog = $script:FuturionyxServiceSpecs.frontend.ErrLog
        BackendPort = [int]$script:FuturionyxServiceSpecs.backend.Port
        FrontendPort = [int]$script:FuturionyxServiceSpecs.frontend.Port
        BackendUrl = 'http://127.0.0.1:8000'
        FrontendUrl = 'http://localhost:5173'
    }
}

# ---------------------------------------------------------------------------
#  Log directory selection and writability
# ---------------------------------------------------------------------------

function Test-FuturionyxDirectoryWritable {
    param([string]$Path)
    if ([string]::IsNullOrWhiteSpace($Path)) { return $false }
    try {
        if (-not (Test-Path -LiteralPath $Path -PathType Container)) {
            New-Item -ItemType Directory -Path $Path -Force -ErrorAction Stop | Out-Null
        }
        $probe = Join-Path $Path ('.fut-write-test-' + $PID + '-' + [Guid]::NewGuid().ToString('N') + '.tmp')
        $encoding = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($probe, 'ok', $encoding)
        Remove-Item -LiteralPath $probe -Force -ErrorAction Stop
        return $true
    } catch {
        return $false
    }
}

function Resolve-FuturionyxLogContext {
    param([string]$RepoRoot)
    $paths = Get-FuturionyxPaths -RepoRoot $RepoRoot
    $repoWritable = Test-FuturionyxDirectoryWritable $paths.RepoLogDir
    $fallbackWritable = $false
    if ($repoWritable) {
        return [pscustomobject]@{
            Paths = $paths; Mode = 'repo'; LogDir = $paths.RepoLogDir
            RepoWritable = $true; FallbackWritable = $false
            Candidates = @($paths.RepoLogDir, $paths.FallbackLogDir)
        }
    }
    $fallbackWritable = Test-FuturionyxDirectoryWritable $paths.FallbackLogDir
    if ($fallbackWritable) {
        return [pscustomobject]@{
            Paths = $paths; Mode = 'temp-fallback'; LogDir = $paths.FallbackLogDir
            RepoWritable = $false; FallbackWritable = $true
            Candidates = @($paths.RepoLogDir, $paths.FallbackLogDir)
        }
    }
    return [pscustomobject]@{
        Paths = $paths; Mode = 'unavailable'; LogDir = $null
        RepoWritable = $false; FallbackWritable = $false
        Candidates = @($paths.RepoLogDir, $paths.FallbackLogDir)
    }
}

function Get-FuturionyxLogTailLines {
    param([string]$LogPath, [int]$TailLines = 30)
    if ([string]::IsNullOrWhiteSpace($LogPath) -or -not (Test-Path -LiteralPath $LogPath -PathType Leaf)) {
        return @("(log not found: $LogPath)")
    }
    try {
        $raw = @(Get-Content -LiteralPath $LogPath -Tail $TailLines -ErrorAction Stop)
        $clean = @()
        foreach ($line in $raw) {
            $text = [string]$line
            $text = [regex]::Replace($text, '\x1b\[[0-9;]*[A-Za-z]', '')
            if ($text.Length -gt 500) { $text = $text.Substring(0, 500) + '...' }
            $clean += $text
        }
        if ($clean.Count -eq 0) { return @('(log is empty)') }
        return $clean
    } catch {
        return @("(could not read log: $($_.Exception.Message))")
    }
}

function New-FuturionyxErrorReport {
    param(
        [string]$RepoRoot,
        $Context = $null,
        [string]$Title = 'Futurionyx could not start',
        [string]$Message = '',
        [string[]]$Details = @(),
        [string[]]$LogPaths = @()
    )
    if ($null -eq $Context) { $Context = Resolve-FuturionyxLogContext -RepoRoot $RepoRoot }
    $paths = $Context.Paths
    $lines = New-Object System.Collections.Generic.List[string]
    $lines.Add('Futurionyx launcher error report')
    $lines.Add('Generated (UTC): ' + (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'))
    $lines.Add('Repository root: ' + $paths.RepoRoot)
    $lines.Add('Log mode: ' + $Context.Mode)
    $lines.Add('')
    $lines.Add('== ' + $Title + ' ==')
    if ($Message) { $lines.Add($Message) }
    if ($Details -and $Details.Count -gt 0) {
        $lines.Add('')
        foreach ($d in $Details) { if ($null -ne $d -and [string]$d -ne '') { $lines.Add([string]$d) } }
    }
    foreach ($logPath in @($LogPaths)) {
        if ([string]::IsNullOrWhiteSpace($logPath)) { continue }
        $lines.Add('')
        $lines.Add('----- Log: ' + $logPath + ' -----')
        foreach ($tailLine in (Get-FuturionyxLogTailLines -LogPath $logPath)) { $lines.Add($tailLine) }
    }
    $lines.Add('')
    $lines.Add('You can close this Notepad window when you are done.')
    $content = ($lines -join "`r`n") + "`r`n"

    $stamp = (Get-Date).ToString('yyyyMMdd-HHmmss')
    $fileName = 'launcher-error-' + $stamp + '-' + $PID + '-' + (Get-Random -Minimum 1000 -Maximum 9999) + '.txt'
    $candidates = New-Object System.Collections.Generic.List[string]
    if ($Context.LogDir) { $candidates.Add($Context.LogDir) }
    if ($paths.FallbackLogDir) {
        $already = $false
        foreach ($c in $candidates) { if (Test-FuturionyxPathsEqual $c $paths.FallbackLogDir) { $already = $true } }
        if (-not $already) { $candidates.Add($paths.FallbackLogDir) }
    }
    if ($paths.FallbackRoot) { $candidates.Add($paths.FallbackRoot) }
    $candidates.Add((Join-Path ([System.IO.Path]::GetTempPath()) ('Futurionyx-' + $PID)))

    $errors = @()
    $encoding = New-Object System.Text.UTF8Encoding($false)
    foreach ($dir in $candidates) {
        try {
            if (-not (Test-FuturionyxDirectoryWritable $dir)) {
                $errors += ("cannot write to " + $dir)
                continue
            }
            $reportPath = Join-Path $dir $fileName
            [System.IO.File]::WriteAllText($reportPath, $content, $encoding)
            return [pscustomobject]@{
                Written = $true; ReportPath = $reportPath; LogDirectoryUsed = $dir; Errors = @($errors)
            }
        } catch {
            $errors += ($dir + ': ' + $_.Exception.Message)
        }
    }
    return [pscustomobject]@{ Written = $false; ReportPath = $null; LogDirectoryUsed = $null; Errors = @($errors) }
}

function Show-FuturionyxErrorReport {
    param([string]$ReportPath, [hashtable]$Options = @{})
    if ($Options -and $Options.ContainsKey('OpenReport') -and $Options.OpenReport) {
        & $Options.OpenReport $ReportPath
        return $true
    }
    if ([string]::IsNullOrWhiteSpace($ReportPath) -or -not (Test-Path -LiteralPath $ReportPath -PathType Leaf)) {
        return $false
    }
    try {
        Start-Process -FilePath 'notepad.exe' -ArgumentList ('"' + $ReportPath + '"') -ErrorAction Stop | Out-Null
        return $true
    } catch {
        try {
            Start-Process -FilePath 'cmd.exe' -ArgumentList ('/c start "" notepad.exe "' + $ReportPath + '"') -WindowStyle Hidden -ErrorAction Stop | Out-Null
            return $true
        } catch {
            return $false
        }
    }
}

# ---------------------------------------------------------------------------
#  Cross-process lock (named mutex; abandoned on crash and auto-recovered)
# ---------------------------------------------------------------------------

function Enter-FuturionyxLock {
    param([string]$RepoRoot, [int]$TimeoutSeconds = 75, [string]$MutexName)
    $paths = Get-FuturionyxPaths -RepoRoot $RepoRoot
    if (-not $MutexName) { $MutexName = $paths.MutexName }
    $mutex = $null
    $acquired = $false
    $abandoned = $false
    $errorMessage = $null
    try {
        $mutex = New-Object -TypeName System.Threading.Mutex -ArgumentList @($false, $MutexName)
        try {
            $acquired = $mutex.WaitOne([TimeSpan]::FromSeconds([Math]::Max(0, $TimeoutSeconds)))
        } catch [System.Threading.AbandonedMutexException] {
            $acquired = $true
            $abandoned = $true
        }
    } catch {
        $errorMessage = $_.Exception.Message
        $acquired = $false
    }
    if (-not $acquired) {
        if ($null -ne $mutex) { try { $mutex.Dispose() } catch { } }
        return [pscustomobject]@{ Acquired = $false; Abandoned = $false; Mutex = $null; Name = $MutexName; Error = $errorMessage }
    }
    return [pscustomobject]@{ Acquired = $true; Abandoned = $abandoned; Mutex = $mutex; Name = $MutexName; Error = $null }
}

function Exit-FuturionyxLock {
    param($Lock)
    if ($null -eq $Lock -or -not $Lock.Acquired -or $null -eq $Lock.Mutex) { return }
    try { $Lock.Mutex.ReleaseMutex() } catch { }
    try { $Lock.Mutex.Dispose() } catch { }
    $Lock.Acquired = $false
    $Lock.Mutex = $null
}

# ---------------------------------------------------------------------------
#  Process snapshots and health / port probes
# ---------------------------------------------------------------------------

function Get-FuturionyxProcessInfo {
    param([int]$ProcessId)
    try {
        $cim = Get-CimInstance -ClassName Win32_Process -Filter ('ProcessId=' + $ProcessId) -ErrorAction Stop | Select-Object -First 1
    } catch {
        return $null
    }
    if ($null -eq $cim) { return $null }
    $ticks = ''
    try {
        if ($null -ne $cim.CreationDate) {
            $ticks = [string]$cim.CreationDate.ToUniversalTime().ToFileTimeUtc()
        }
    } catch { $ticks = '' }
    return [pscustomobject]@{
        Pid = [int]$cim.ProcessId
        Name = [string]$cim.Name
        ExecutablePath = [string]$cim.ExecutablePath
        CommandLine = [string]$cim.CommandLine
        CreationTimeUtcTicks = $ticks
        ParentProcessId = [int]$cim.ParentProcessId
    }
}

function Get-FuturionyxResponseHeader {
    param($Response, [string]$Name)
    try {
        $headers = $Response.Headers
        foreach ($key in $headers.Keys) {
            if ([string]::Equals([string]$key, $Name, [System.StringComparison]::OrdinalIgnoreCase)) {
                $value = $headers[$key]
                if ($value -is [System.Array]) { return [string]($value -join ',') }
                return [string]$value
            }
        }
    } catch { }
    return ''
}

function Test-FuturionyxBackendHealth {
    param([string]$Url = 'http://127.0.0.1:8000/api/health', [int]$TimeoutSec = 2)
    try {
        $resp = Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec $TimeoutSec -ErrorAction Stop
        if ([int]$resp.StatusCode -ne 200) { return $false }
        $json = $resp.Content | ConvertFrom-Json -ErrorAction Stop
        return ([string]$json.name -eq 'Futurionyx' -and [string]$json.status -eq 'ok')
    } catch {
        return $false
    }
}

function Test-FuturionyxFrontendIdentity {
    param(
        [string]$Url = 'http://localhost:5173/',
        [string]$ExpectedMarker = $script:FuturionyxFrontendMarkerValue,
        [int]$TimeoutSec = 2
    )
    try {
        $resp = Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec $TimeoutSec -ErrorAction Stop
        if ([int]$resp.StatusCode -ne 200) { return $false }
        $marker = Get-FuturionyxResponseHeader -Response $resp -Name $script:FuturionyxFrontendMarkerHeader
        if ([string]::IsNullOrWhiteSpace($marker)) { return $false }
        return ([string]::Equals($marker.Trim(), $ExpectedMarker, [System.StringComparison]::OrdinalIgnoreCase))
    } catch {
        return $false
    }
}

function Test-FuturionyxFrontendProxyHealth {
    param([string]$Url = 'http://localhost:5173/api/health', [int]$TimeoutSec = 2)
    return (Test-FuturionyxBackendHealth -Url $Url -TimeoutSec $TimeoutSec)
}

function Test-FuturionyxPortListening {
    param([int]$Port)
    try {
        $conns = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop)
        if ($conns.Count -gt 0) { return $true }
    } catch { }
    try {
        $lines = @(netstat -ano 2>$null | Select-String -Pattern (':' + $Port + '\s+.*LISTENING'))
        return ($lines.Count -gt 0)
    } catch {
        return $false
    }
}

function Get-FuturionyxPortListeners {
    param([int]$Port)
    $results = @()
    try {
        $conns = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
        foreach ($c in $conns) {
            $ownerPid = [int]$c.OwningProcess
            $info = Get-FuturionyxProcessInfo -ProcessId $ownerPid
            $name = 'unknown'
            if ($null -ne $info -and $info.Name) { $name = $info.Name }
            $results += [pscustomobject]@{ Port = $Port; Pid = $ownerPid; Name = $name }
        }
        return $results
    } catch {
        return $results
    }
}

# ---------------------------------------------------------------------------
#  Prerequisite checks (read-only; never installs anything)
# ---------------------------------------------------------------------------

function Test-FuturionyxProjectFiles {
    param([string]$RepoRoot)
    $root = Get-FuturionyxNormalizedPath $RepoRoot
    $required = @(
        'backend\app\main.py',
        'backend\requirements.txt',
        'frontend\package.json',
        'frontend\vite.config.ts',
        'launcher\run-frontend.cmd',
        'launcher\start.ps1',
        'launcher\stop.ps1',
        'launcher\FuturionyxLauncher.psm1'
    )
    $missing = @()
    foreach ($rel in $required) {
        if (-not (Test-Path -LiteralPath (Join-Path $root $rel) -PathType Leaf)) { $missing += $rel }
    }
    return [pscustomobject]@{ Ok = ($missing.Count -eq 0); Missing = $missing }
}

function Test-FuturionyxPrerequisites {
    param([string]$RepoRoot)
    $root = Get-FuturionyxNormalizedPath $RepoRoot
    $problems = @()
    $venvPython = Join-Path $root 'backend\.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf)) {
        $problems += 'Backend virtual environment: backend\.venv\Scripts\python.exe'
    } else {
        try {
            & $venvPython -c 'import fastapi, uvicorn' 2>$null | Out-Null
            if ($LASTEXITCODE -ne 0) {
                $problems += 'Backend packages are missing from backend\.venv: fastapi / uvicorn cannot be imported.'
            }
        } catch {
            $problems += ('Backend packages cannot be checked: ' + $_.Exception.Message)
        }
    }
    if (-not (Test-Path -LiteralPath (Join-Path $root 'frontend\node_modules\vite\package.json') -PathType Leaf)) {
        $problems += 'Frontend dependencies: frontend\node_modules does not contain Vite.'
    }
    $npm = Get-Command 'npm.cmd' -ErrorAction SilentlyContinue
    if ($null -eq $npm) { $npm = Get-Command 'npm' -ErrorAction SilentlyContinue }
    if ($null -eq $npm) { $problems += 'Node.js / npm was not found on PATH.' }
    $setupLines = @(
        ('Run these commands from: ' + $root),
        '',
        '  cd backend',
        '  python -m venv .venv',
        '  .venv\Scripts\python.exe -m pip install -r requirements.txt',
        '  cd ..\frontend',
        '  npm install',
        '',
        'Then run start-futurionyx.bat again. Nothing was installed automatically.'
    )
    return [pscustomobject]@{ Ok = ($problems.Count -eq 0); Problems = $problems; SetupLines = $setupLines }
}

# ---------------------------------------------------------------------------
#  Ownership records: creation, storage, strict validation
# ---------------------------------------------------------------------------

function New-FuturionyxOwnershipRecord {
    param(
        [string]$RepoRoot,
        [string]$Service,
        [pscustomobject]$ProcessInfo,
        [int]$LauncherPid = $PID
    )
    if (-not $script:FuturionyxServiceSpecs.ContainsKey($Service)) { throw "Unknown service: $Service" }
    $spec = $script:FuturionyxServiceSpecs[$Service]
    $root = Get-FuturionyxNormalizedPath $RepoRoot
    return [pscustomobject][ordered]@{
        schema_version = 1
        service = $spec.Service
        identity = $spec.Identity
        port = [int]$spec.Port
        pid = [int]$ProcessInfo.Pid
        process_name = [string]$ProcessInfo.Name
        creation_time_utc_ticks = [string]$ProcessInfo.CreationTimeUtcTicks
        executable_path = [string]$ProcessInfo.ExecutablePath
        command_line = [string]$ProcessInfo.CommandLine
        repo_root = $root
        started_at_utc = (Get-Date).ToUniversalTime().ToString('o')
        launcher_pid = $LauncherPid
    }
}

function Write-FuturionyxOwnershipRecord {
    param([string]$RecordPath, $Record)
    $dir = Split-Path -Parent $RecordPath
    if (-not (Test-Path -LiteralPath $dir -PathType Container)) {
        New-Item -ItemType Directory -Path $dir -Force -ErrorAction Stop | Out-Null
    }
    if (Test-Path -LiteralPath $RecordPath -PathType Container) {
        throw "Ownership record path is a directory: $RecordPath"
    }
    $json = $Record | ConvertTo-Json -Depth 5
    $tmp = $RecordPath + '.tmp-' + $PID + '-' + [Guid]::NewGuid().ToString('N')
    $encoding = New-Object System.Text.UTF8Encoding($false)
    try {
        [System.IO.File]::WriteAllText($tmp, $json, $encoding)
        Move-Item -LiteralPath $tmp -Destination $RecordPath -Force -ErrorAction Stop
    } catch {
        try { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue } catch { }
        throw
    }
}

function Read-FuturionyxOwnershipRecord {
    param([string]$RecordPath)
    try {
        if (-not (Test-Path -LiteralPath $RecordPath -PathType Leaf)) {
            return [pscustomobject]@{ Ok = $false; Record = $null; Error = 'record file not found' }
        }
        $raw = [System.IO.File]::ReadAllText($RecordPath, [System.Text.Encoding]::UTF8)
        if ([string]::IsNullOrWhiteSpace($raw)) {
            return [pscustomobject]@{ Ok = $false; Record = $null; Error = 'record file is empty' }
        }
        $obj = $raw | ConvertFrom-Json -ErrorAction Stop
        return [pscustomobject]@{ Ok = $true; Record = $obj; Error = $null }
    } catch {
        return [pscustomobject]@{ Ok = $false; Record = $null; Error = $_.Exception.Message }
    }
}

function Test-FuturionyxOwnershipRecord {
    param($Record, [string]$RepoRoot, $ProcessInfo = $null)
    $result = {
        param($status, $reason, $canTerminate, $absent)
        return [pscustomobject]@{ Status = $status; Reason = $reason; CanTerminate = [bool]$canTerminate; RecordedProcessAbsent = [bool]$absent }
    }
    if ($null -eq $Record) { return (& $result 'InvalidRecord' 'ownership record is empty' $false $false) }
    $root = Get-FuturionyxNormalizedPath $RepoRoot

    $schema = [string](Get-FuturionyxMember $Record 'schema_version')
    $service = [string](Get-FuturionyxMember $Record 'service')
    $identity = [string](Get-FuturionyxMember $Record 'identity')
    $portRaw = [string](Get-FuturionyxMember $Record 'port')
    $pidRaw = [string](Get-FuturionyxMember $Record 'pid')
    $ticksRaw = [string](Get-FuturionyxMember $Record 'creation_time_utc_ticks')
    $exeRaw = [string](Get-FuturionyxMember $Record 'executable_path')
    $cmdRaw = [string](Get-FuturionyxMember $Record 'command_line')
    $repoRaw = [string](Get-FuturionyxMember $Record 'repo_root')

    if ($schema -ne '1') { return (& $result 'InvalidRecord' 'unsupported ownership record schema' $false $false) }
    if (-not $script:FuturionyxServiceSpecs.ContainsKey($service)) {
        return (& $result 'WrongService' ("unknown service '" + $service + "'") $false $false)
    }
    $spec = $script:FuturionyxServiceSpecs[$service]
    if ($identity -ne $spec.Identity) {
        return (& $result 'WrongService' ("identity mismatch: expected '" + $spec.Identity + "', record has '" + $identity + "'") $false $false)
    }
    if ($portRaw -notmatch '^\d+$' -or [int]$portRaw -ne [int]$spec.Port) {
        return (& $result 'WrongService' ("port mismatch: expected " + $spec.Port + ", record has '" + $portRaw + "'") $false $false)
    }
    if ($pidRaw -notmatch '^\d+$' -or [int]$pidRaw -le 0) {
        return (& $result 'InvalidRecord' 'invalid pid value' $false $false)
    }
    $recordPid = [int]$pidRaw
    $recordTicks = [int64]0
    if ($ticksRaw -notmatch '^\d+$' -or -not [int64]::TryParse($ticksRaw, [ref]$recordTicks) -or $recordTicks -le 0) {
        return (& $result 'InvalidRecord' 'invalid creation_time_utc_ticks value' $false $false)
    }
    if ([string]::IsNullOrWhiteSpace($exeRaw) -or [string]::IsNullOrWhiteSpace($cmdRaw) -or [string]::IsNullOrWhiteSpace($repoRaw)) {
        return (& $result 'InvalidRecord' 'record is missing executable_path, command_line or repo_root' $false $false)
    }
    if (-not (Test-FuturionyxPathsEqual $repoRaw $root)) {
        return (& $result 'WrongRepoRoot' ("record belongs to a different repository root: " + $repoRaw) $false $false)
    }
    if ($null -eq $ProcessInfo) {
        return (& $result 'Absent' ("no process with PID " + $recordPid + " exists") $false $true)
    }
    $livePidRaw = [string](Get-FuturionyxMember $ProcessInfo 'Pid')
    if ($livePidRaw -notmatch '^\d+$' -or [int]$livePidRaw -ne $recordPid) {
        return (& $result 'PidReused' 'live process id does not match the ownership record' $false $true)
    }
    $liveTicksRaw = [string](Get-FuturionyxMember $ProcessInfo 'CreationTimeUtcTicks')
    $liveTicks = [int64]0
    if ($liveTicksRaw -notmatch '^\d+$' -or -not [int64]::TryParse($liveTicksRaw, [ref]$liveTicks) -or $liveTicks -ne $recordTicks) {
        return (& $result 'PidReused' ("PID " + $recordPid + " was reused by a different process (creation time mismatch); left untouched") $false $true)
    }
    $liveExe = [string](Get-FuturionyxMember $ProcessInfo 'ExecutablePath')
    if (-not (Test-FuturionyxPathsEqual $liveExe $exeRaw)) {
        return (& $result 'WrongExecutable' ("executable mismatch for PID " + $recordPid + ": record has '" + $exeRaw + "', live process has '" + $liveExe + "'") $false $false)
    }
    $liveCmd = [string](Get-FuturionyxMember $ProcessInfo 'CommandLine')
    if ([string]::IsNullOrWhiteSpace($liveCmd) -or -not [string]::Equals($liveCmd.Trim(), $cmdRaw.Trim(), [System.StringComparison]::OrdinalIgnoreCase)) {
        return (& $result 'WrongCommandLine' 'live process command line does not match the ownership record' $false $false)
    }

    if ($service -eq 'backend') {
        $expectedExe = Get-FuturionyxNormalizedPath (Join-Path $root 'backend\.venv\Scripts\python.exe')
        if (-not (Test-FuturionyxPathsEqual $liveExe $expectedExe)) {
            return (& $result 'WrongExecutable' ("backend executable is not the repository virtual environment python: '" + $liveExe + "'") $false $false)
        }
        # The recorded root command line must be exactly the repository venv
        # python running `-m uvicorn app.main:app --reload --port 8000`.
        $expectedPattern = '(?i)^"?' + [regex]::Escape($expectedExe) + '"?\s+-m\s+uvicorn\s+app\.main:app\s+--reload\s+--port\s+8000\s*$'
        if (-not [regex]::IsMatch($liveCmd.Trim(), $expectedPattern)) {
            return (& $result 'WrongCommandLine' 'backend command line is not the expected repository venv python uvicorn --reload --port 8000 invocation' $false $false)
        }
    } elseif ($service -eq 'frontend') {
        $expectedCmdExe = $env:ComSpec
        if ([string]::IsNullOrWhiteSpace($expectedCmdExe)) { $expectedCmdExe = Join-Path $env:SystemRoot 'System32\cmd.exe' }
        $expectedCmdExe = Get-FuturionyxNormalizedPath $expectedCmdExe
        if (-not (Test-FuturionyxPathsEqual $liveExe $expectedCmdExe)) {
            return (& $result 'WrongExecutable' ("frontend executable is not the Windows command processor: '" + $liveExe + "'") $false $false)
        }
        $wrapper = Get-FuturionyxNormalizedPath (Join-Path $root 'launcher\run-frontend.cmd')
        $cmdTrim = $liveCmd.Trim()
        $wrapperPattern = '(?i)/c\s+"?' + [regex]::Escape($wrapper) + '"?\s*$'
        $hasD = [regex]::IsMatch($cmdTrim, '(?i)(?:^|\s)/d(?:\s|$)')
        $hasWrapper = [regex]::IsMatch($cmdTrim, $wrapperPattern)
        if (-not ($hasD -and $hasWrapper)) {
            return (& $result 'WrongCommandLine' 'frontend command line is not the expected cmd.exe /d /c "<repo>\launcher\run-frontend.cmd" invocation' $false $false)
        }
    }
    return (& $result 'Valid' 'ownership verified' $true $false)
}

function Get-FuturionyxOwnershipState {
    param($Record, [string]$RepoRoot, [hashtable]$Options = @{})
    $pidRaw = [string](Get-FuturionyxMember $Record 'pid')
    $procInfo = $null
    if ($pidRaw -match '^\d+$') {
        if ($Options -and $Options.ContainsKey('GetProcessInfo') -and $Options.GetProcessInfo) {
            $procInfo = & $Options.GetProcessInfo ([int]$pidRaw)
        } else {
            $procInfo = Get-FuturionyxProcessInfo -ProcessId ([int]$pidRaw)
        }
    }
    return (Test-FuturionyxOwnershipRecord -Record $Record -RepoRoot $RepoRoot -ProcessInfo $procInfo)
}

# ---------------------------------------------------------------------------
#  Verified process-tree termination
# ---------------------------------------------------------------------------

function Stop-FuturionyxOwnedProcess {
    param($Record, [string]$RepoRoot, [hashtable]$Options = @{})
    $root = Get-FuturionyxNormalizedPath $RepoRoot
    $state = Get-FuturionyxOwnershipState -Record $Record -RepoRoot $root -Options $Options
    if ($state.Status -ne 'Valid') {
        return [pscustomobject]@{
            Success = $false; Status = $state.Status; Message = $state.Reason
            Terminated = $false; TaskkillExitCode = $null; TaskkillOutput = ''
            RecordedProcessAbsent = $state.RecordedProcessAbsent
        }
    }
    # Re-verify immediately before termination to minimise the validation/kill window.
    $state2 = Get-FuturionyxOwnershipState -Record $Record -RepoRoot $root -Options $Options
    if ($state2.Status -ne 'Valid') {
        return [pscustomobject]@{
            Success = $false; Status = $state2.Status; Message = $state2.Reason
            Terminated = $false; TaskkillExitCode = $null; TaskkillOutput = ''
            RecordedProcessAbsent = $state2.RecordedProcessAbsent
        }
    }
    $pidValue = [int](Get-FuturionyxMember $Record 'pid')
    $ticks = [string](Get-FuturionyxMember $Record 'creation_time_utc_ticks')

    $kill = $null
    if ($Options -and $Options.ContainsKey('InvokeTreeKill') -and $Options.InvokeTreeKill) {
        $kill = & $Options.InvokeTreeKill $pidValue $Record
    } else {
        $taskkillCmd = 'taskkill.exe'
        if ($Options -and $Options.ContainsKey('TaskkillCommand') -and $Options.TaskkillCommand) { $taskkillCmd = [string]$Options.TaskkillCommand }
        $output = @()
        $exitCode = -1
        try {
            $output = @(& $taskkillCmd /PID $pidValue /T /F 2>&1 | ForEach-Object { [string]$_ })
            $exitCode = $LASTEXITCODE
            if ($null -eq $exitCode) { $exitCode = -1 }
        } catch {
            $output += $_.Exception.Message
            $exitCode = -1
        }
        $kill = [pscustomobject]@{ ExitCode = [int]$exitCode; Output = ($output -join "`n") }
    }
    if ($null -eq $kill) { $kill = [pscustomobject]@{ ExitCode = -1; Output = 'no kill result' } }
    $killExit = [int](Get-FuturionyxMember $kill 'ExitCode')
    $killOutput = [string](Get-FuturionyxMember $kill 'Output')

    $verifyTimeout = 5000
    if ($Options -and $Options.ContainsKey('KillVerifyTimeoutMilliseconds')) { $verifyTimeout = [int]$Options.KillVerifyTimeoutMilliseconds }
    $verifyInterval = 100
    if ($Options -and $Options.ContainsKey('KillVerifyIntervalMilliseconds')) { $verifyInterval = [int]$Options.KillVerifyIntervalMilliseconds }
    if ($verifyInterval -lt 1) { $verifyInterval = 1 }
    $iterations = [Math]::Max(1, [int][Math]::Ceiling($verifyTimeout / [double]$verifyInterval))

    $absent = $false
    for ($i = 0; $i -lt $iterations; $i++) {
        $live = $null
        if ($Options -and $Options.ContainsKey('GetProcessInfo') -and $Options.GetProcessInfo) {
            $live = & $Options.GetProcessInfo $pidValue
        } else {
            $live = Get-FuturionyxProcessInfo -ProcessId $pidValue
        }
        if ($null -eq $live) { $absent = $true; break }
        $liveTicks = [string](Get-FuturionyxMember $live 'CreationTimeUtcTicks')
        if ($liveTicks -ne $ticks) { $absent = $true; break }
        if ($i -lt ($iterations - 1)) {
            if ($Options -and $Options.ContainsKey('Sleep') -and $Options.Sleep) { & $Options.Sleep $verifyInterval }
            else { Start-Sleep -Milliseconds $verifyInterval }
        }
    }

    if ($absent) {
        $msg = 'process tree terminated'
        if ($killExit -ne 0) { $msg = 'process is no longer running (taskkill exited with code ' + $killExit + '; it was already gone or exited concurrently)' }
        return [pscustomobject]@{
            Success = $true; Status = 'Stopped'; Message = $msg
            Terminated = $true; TaskkillExitCode = $killExit; TaskkillOutput = $killOutput
            RecordedProcessAbsent = $true
        }
    }
    return [pscustomobject]@{
        Success = $false; Status = 'KillFailed'
        Message = ('taskkill exited with code ' + $killExit + ' and the process is still running')
        Terminated = $false; TaskkillExitCode = $killExit; TaskkillOutput = $killOutput
        RecordedProcessAbsent = $false
    }
}

# ---------------------------------------------------------------------------
#  Service process launching (hidden, redirected logs)
# ---------------------------------------------------------------------------

function Get-FuturionyxFreshProcessSnapshot {
    param([System.Diagnostics.Process]$Process, [int]$WaitMilliseconds = 3000)
    $procId = [int]$Process.Id
    $deadline = [DateTime]::UtcNow.AddMilliseconds($WaitMilliseconds)
    do {
        $info = Get-FuturionyxProcessInfo -ProcessId $procId
        if ($null -ne $info) {
            return [pscustomobject]@{
                Pid = $info.Pid; Name = $info.Name; ExecutablePath = $info.ExecutablePath
                CommandLine = $info.CommandLine; CreationTimeUtcTicks = $info.CreationTimeUtcTicks
                Exited = $false
            }
        }
        Start-Sleep -Milliseconds 100
    } while ([DateTime]::UtcNow -lt $deadline)
    return [pscustomobject]@{
        Pid = $procId; Name = ''; ExecutablePath = ''; CommandLine = ''
        CreationTimeUtcTicks = ''; Exited = $true
    }
}

function Start-FuturionyxBackendProcess {
    param([string]$RepoRoot, $Paths, [string]$LogDir)
    $root = Get-FuturionyxNormalizedPath $RepoRoot
    $exe = Join-Path $root 'backend\.venv\Scripts\python.exe'
    $outLog = Join-Path $LogDir $Paths.BackendOutLog
    $errLog = Join-Path $LogDir $Paths.BackendErrLog
    $portArg = [string]$Paths.BackendPort
    $proc = Start-Process -FilePath $exe -ArgumentList '-m', 'uvicorn', 'app.main:app', '--reload', '--port', $portArg -WorkingDirectory (Join-Path $root 'backend') -WindowStyle Hidden -PassThru -RedirectStandardOutput $outLog -RedirectStandardError $errLog -ErrorAction Stop
    return (Get-FuturionyxFreshProcessSnapshot -Process $proc)
}

function Start-FuturionyxFrontendProcess {
    param([string]$RepoRoot, $Paths, [string]$LogDir)
    $root = Get-FuturionyxNormalizedPath $RepoRoot
    $wrapper = Join-Path $root 'launcher\run-frontend.cmd'
    $outLog = Join-Path $LogDir $Paths.FrontendOutLog
    $errLog = Join-Path $LogDir $Paths.FrontendErrLog
    $cmdExe = $env:ComSpec
    if ([string]::IsNullOrWhiteSpace($cmdExe)) { $cmdExe = Join-Path $env:SystemRoot 'System32\cmd.exe' }
    $proc = Start-Process -FilePath $cmdExe -ArgumentList '/d', '/c', ('"' + $wrapper + '"') -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput $outLog -RedirectStandardError $errLog -ErrorAction Stop
    return (Get-FuturionyxFreshProcessSnapshot -Process $proc)
}

# ---------------------------------------------------------------------------
#  Readiness waits
# ---------------------------------------------------------------------------

function Wait-FuturionyxServiceReadiness {
    param(
        $Record,
        [scriptblock]$Probe,
        [scriptblock]$GetProcessInfo,
        [scriptblock]$Sleep,
        [int]$TimeoutSeconds = 60,
        [int]$PollMilliseconds = 500
    )
    $pidValue = [int](Get-FuturionyxMember $Record 'pid')
    $ticks = [string](Get-FuturionyxMember $Record 'creation_time_utc_ticks')
    if ($PollMilliseconds -lt 1) { $PollMilliseconds = 1 }
    $iterations = [Math]::Max(1, [int][Math]::Ceiling(($TimeoutSeconds * 1000.0) / [double]$PollMilliseconds))
    for ($i = 0; $i -lt $iterations; $i++) {
        $live = & $GetProcessInfo $pidValue
        $alive = ($null -ne $live -and ([string](Get-FuturionyxMember $live 'CreationTimeUtcTicks') -eq $ticks))
        if (-not $alive) {
            return [pscustomobject]@{ Ready = $false; Reason = 'ProcessExited'; Message = ('service process (PID ' + $pidValue + ') exited before becoming ready') }
        }
        $ready = [bool](& $Probe)
        if ($ready) {
            return [pscustomobject]@{ Ready = $true; Reason = 'Ready'; Message = '' }
        }
        if ($i -lt ($iterations - 1)) { & $Sleep $PollMilliseconds }
    }
    return [pscustomobject]@{ Ready = $false; Reason = 'Timeout'; Message = ('service did not become ready within ' + $TimeoutSeconds + ' seconds') }
}

# ---------------------------------------------------------------------------
#  Rollback of services started by the current launch
# ---------------------------------------------------------------------------

function Invoke-FuturionyxRollback {
    param(
        [object[]]$Entries,
        [string]$RepoRoot,
        [scriptblock]$StopOwnedProcess,
        [hashtable]$Options
    )
    $lines = @()
    $failed = $false
    if ($null -eq $Entries -or $Entries.Count -eq 0) {
        return [pscustomobject]@{ Lines = @('No services were started by this launch; nothing to roll back.'); Failed = $false }
    }
    for ($i = $Entries.Count - 1; $i -ge 0; $i--) {
        $entry = $Entries[$i]
        $service = [string]$entry.Service
        $pidValue = [string](Get-FuturionyxMember $entry.Record 'pid')
        $res = $null
        try {
            $res = & $StopOwnedProcess $entry.Record $RepoRoot $Options
        } catch {
            $res = [pscustomobject]@{ Success = $false; Status = 'Error'; Message = $_.Exception.Message; RecordedProcessAbsent = $false }
        }
        if ($null -eq $res) {
            $res = [pscustomobject]@{ Success = $false; Status = 'Error'; Message = 'no result from stop operation'; RecordedProcessAbsent = $false }
        }
        if ($res.Success) {
            try { if (Test-Path -LiteralPath $entry.RecordPath -PathType Leaf) { Remove-Item -LiteralPath $entry.RecordPath -Force -ErrorAction Stop } } catch { }
            $lines += ('Rolled back ' + $service + ' (PID ' + $pidValue + '): stopped and ownership record removed.')
        } elseif ($res.RecordedProcessAbsent) {
            try { if (Test-Path -LiteralPath $entry.RecordPath -PathType Leaf) { Remove-Item -LiteralPath $entry.RecordPath -Force -ErrorAction Stop } } catch { }
            $lines += ('Rolled back ' + $service + ' (PID ' + $pidValue + '): process already absent; stale ownership record removed.')
        } else {
            $failed = $true
            $lines += ('FAILED to roll back ' + $service + ' (PID ' + $pidValue + '): ' + [string]$res.Message + '. Ownership record kept at ' + $entry.RecordPath)
        }
    }
    return [pscustomobject]@{ Lines = $lines; Failed = $failed }
}

function Complete-FuturionyxStartFailure {
    param(
        [string]$RepoRoot,
        $Context,
        [string]$Title,
        [string]$Message,
        [string[]]$Details = @(),
        [string[]]$LogPaths = @(),
        [hashtable]$Options = @{},
        $Cleanup = $null
    )
    $allDetails = New-Object System.Collections.Generic.List[string]
    foreach ($d in @($Details)) { if ($null -ne $d -and [string]$d -ne '') { $allDetails.Add([string]$d) } }
    if ($null -ne $Cleanup) {
        $allDetails.Add('')
        $allDetails.Add('--- Startup cleanup ---')
        foreach ($l in @($Cleanup.Lines)) { $allDetails.Add([string]$l) }
    }
    $report = New-FuturionyxErrorReport -RepoRoot $RepoRoot -Context $Context -Title $Title -Message $Message -Details @($allDetails) -LogPaths @($LogPaths)
    $opened = $false
    if ($report.Written -and $report.ReportPath) {
        $opened = Show-FuturionyxErrorReport -ReportPath $report.ReportPath -Options $Options
    }
    return [pscustomobject]@{
        ExitCode = 1; Success = $false; ErrorTitle = $Title; ErrorMessage = $Message
        Details = @($allDetails); ReportPath = $report.ReportPath; ReportWritten = $report.Written
        ReportOpened = $opened; ReportWriteErrors = @($report.Errors)
        LogDir = $(if ($Context) { $Context.LogDir } else { $null })
        LogMode = $(if ($Context) { $Context.Mode } else { 'unavailable' })
        Cleanup = $Cleanup
    }
}

# ---------------------------------------------------------------------------
#  Start orchestration
# ---------------------------------------------------------------------------

function Invoke-FuturionyxStart {
    param([string]$RepoRoot, [hashtable]$Options = @{})
    if ([string]::IsNullOrWhiteSpace($RepoRoot)) { $RepoRoot = Split-Path -Parent $script:FuturionyxModuleDir }
    $root = Get-FuturionyxNormalizedPath $RepoRoot
    $paths = Get-FuturionyxPaths -RepoRoot $root
    $opt = @{ TimeoutSeconds = 60; PollMilliseconds = 500; LockTimeoutSeconds = 75; OpenBrowser = $true }
    foreach ($key in $Options.Keys) { $opt[$key] = $Options[$key] }

    $logContext = Resolve-FuturionyxLogContext -RepoRoot $root
    if ($logContext.Mode -eq 'unavailable') {
        return Complete-FuturionyxStartFailure -RepoRoot $root -Context $logContext -Title 'Log directory unavailable' -Message 'Could not create a writable log directory in data\logs or under %TEMP%\Futurionyx. No services were started.' -Options $opt
    }
    $logDir = $logContext.LogDir
    $sleep = { param($ms) if ($opt.ContainsKey('Sleep') -and $opt.Sleep) { & $opt.Sleep $ms } else { Start-Sleep -Milliseconds $ms } }
    $getProc = { param($procId) if ($opt.ContainsKey('GetProcessInfo') -and $opt.GetProcessInfo) { & $opt.GetProcessInfo $procId } else { Get-FuturionyxProcessInfo -ProcessId $procId } }
    $stopOwned = { param($rec, $rootArg, $optsArg) if ($opt.ContainsKey('StopOwnedProcess') -and $opt.StopOwnedProcess) { & $opt.StopOwnedProcess $rec $rootArg $optsArg } else { Stop-FuturionyxOwnedProcess -Record $rec -RepoRoot $rootArg -Options $optsArg } }
    $probeBackend = { if ($opt.ContainsKey('ProbeBackendHealth') -and $opt.ProbeBackendHealth) { & $opt.ProbeBackendHealth } else { Test-FuturionyxBackendHealth } }
    $probeFrontendIdentity = { if ($opt.ContainsKey('ProbeFrontendIdentity') -and $opt.ProbeFrontendIdentity) { & $opt.ProbeFrontendIdentity } else { Test-FuturionyxFrontendIdentity } }
    $probeFrontendProxy = { if ($opt.ContainsKey('ProbeFrontendProxyHealth') -and $opt.ProbeFrontendProxyHealth) { & $opt.ProbeFrontendProxyHealth } else { Test-FuturionyxFrontendProxyHealth } }
    $testPort = { param($portValue) if ($opt.ContainsKey('TestPortListening') -and $opt.TestPortListening) { & $opt.TestPortListening $portValue } else { Test-FuturionyxPortListening -Port ([int]$portValue) } }
    $writeRecord = { param($path, $rec) if ($opt.ContainsKey('WriteOwnershipRecord') -and $opt.WriteOwnershipRecord) { & $opt.WriteOwnershipRecord $path $rec } else { Write-FuturionyxOwnershipRecord -RecordPath $path -Record $rec } }

    $lock = Enter-FuturionyxLock -RepoRoot $root -TimeoutSeconds ([int]$opt.LockTimeoutSeconds)
    if (-not $lock.Acquired) {
        $details = @()
        if ($lock.Error) { $details += ('Lock error: ' + $lock.Error) }
        return Complete-FuturionyxStartFailure -RepoRoot $root -Context $logContext -Title 'Launcher busy' -Message ('Another Futurionyx launch or stop operation is still running (waited ' + $opt.LockTimeoutSeconds + ' seconds for the launcher lock). Try again when it finishes.') -Details $details -Options $opt
    }
    try {
        # 1. Project files and prerequisites (read-only checks; never installs anything).
        $projHook = { if ($opt.ContainsKey('TestProjectFiles') -and $opt.TestProjectFiles) { & $opt.TestProjectFiles $root } else { Test-FuturionyxProjectFiles -RepoRoot $root } }
        $proj = & $projHook
        if (-not $proj.Ok) {
            $details = @('Missing project files:') + @($proj.Missing | ForEach-Object { '  - ' + $_ })
            return Complete-FuturionyxStartFailure -RepoRoot $root -Context $logContext -Title 'Project files missing' -Message ('Futurionyx project files were not found under: ' + $root + '. Keep start-futurionyx.bat in the Futurionyx repository root.') -Details $details -Options $opt
        }
        $prereqHook = { if ($opt.ContainsKey('TestPrerequisites') -and $opt.TestPrerequisites) { & $opt.TestPrerequisites $root } else { Test-FuturionyxPrerequisites -RepoRoot $root } }
        $prereq = & $prereqHook
        if (-not $prereq.Ok) {
            $details = @('Missing prerequisites:') + @($prereq.Problems | ForEach-Object { '  - ' + $_ }) + @('') + @($prereq.SetupLines)
            return Complete-FuturionyxStartFailure -RepoRoot $root -Context $logContext -Title 'Setup required' -Message 'One-time setup is required. Nothing was installed automatically.' -Details $details -Options $opt
        }

        # 2. Detect already-running verified services.
        $backendUp = [bool](& $probeBackend)
        $frontendUp = [bool](& $probeFrontendIdentity)

        # 3. Validate ports for services that are not already running.
        if (-not $backendUp) {
            if ([bool](& $testPort $paths.BackendPort)) {
                return Complete-FuturionyxStartFailure -RepoRoot $root -Context $logContext -Title 'Port conflict' -Message ('Port ' + $paths.BackendPort + ' is already in use by another program that is not a verified Futurionyx backend. Close that program or free the port, then run start-futurionyx.bat again.') -Options $opt
            }
        }
        if (-not $frontendUp) {
            if ([bool](& $testPort $paths.FrontendPort)) {
                return Complete-FuturionyxStartFailure -RepoRoot $root -Context $logContext -Title 'Port conflict' -Message ('Port ' + $paths.FrontendPort + ' is already in use by another program (or a frontend without the Futurionyx identity marker). Close that program or free the port, then run start-futurionyx.bat again.') -Options $opt
            }
        }

        $startedEntries = New-Object System.Collections.Generic.List[object]
        $backendStarted = $false
        $frontendStarted = $false
        $backendLogs = @((Join-Path $logDir $paths.BackendErrLog), (Join-Path $logDir $paths.BackendOutLog))
        $frontendLogs = @((Join-Path $logDir $paths.FrontendErrLog), (Join-Path $logDir $paths.FrontendOutLog))

        # 4. Start backend if needed.
        if (-not $backendUp) {
            $startBackendHook = { if ($opt.ContainsKey('StartBackendProcess') -and $opt.StartBackendProcess) { & $opt.StartBackendProcess $root $paths $logDir } else { Start-FuturionyxBackendProcess -RepoRoot $root -Paths $paths -LogDir $logDir } }
            try {
                $procInfo = & $startBackendHook
            } catch {
                return Complete-FuturionyxStartFailure -RepoRoot $root -Context $logContext -Title 'Backend launch failed' -Message 'Could not launch the backend process.' -Details @($_.Exception.Message, ('Manual start: cd backend, then .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port ' + $paths.BackendPort)) -LogPaths $backendLogs -Options $opt
            }
            if ($null -eq $procInfo -or [bool]$procInfo.Exited -or -not $procInfo.Pid) {
                return Complete-FuturionyxStartFailure -RepoRoot $root -Context $logContext -Title 'Backend exited immediately' -Message 'The backend process started but exited before it could be tracked.' -Details @(('Manual start: cd backend, then .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port ' + $paths.BackendPort)) -LogPaths $backendLogs -Options $opt
            }
            $record = New-FuturionyxOwnershipRecord -RepoRoot $root -Service 'backend' -ProcessInfo $procInfo
            $recordPath = Join-Path $logDir $paths.BackendRecordName
            $entry = [pscustomobject]@{ Service = 'backend'; Record = $record; RecordPath = $recordPath }
            try {
                & $writeRecord $recordPath $record
            } catch {
                $tracked = @($entry)
                $rollback = Invoke-FuturionyxRollback -Entries $tracked -RepoRoot $root -StopOwnedProcess $stopOwned -Options $opt
                return Complete-FuturionyxStartFailure -RepoRoot $root -Context $logContext -Title 'Backend ownership record failed' -Message 'The backend started but its ownership record could not be written; the exact process started by this launch was terminated.' -Details @($_.Exception.Message) -LogPaths $backendLogs -Options $opt -Cleanup $rollback
            }
            $startedEntries.Add($entry)
            $backendStarted = $true
            $ready = Wait-FuturionyxServiceReadiness -Record $record -Probe $probeBackend -GetProcessInfo $getProc -Sleep $sleep -TimeoutSeconds ([int]$opt.TimeoutSeconds) -PollMilliseconds ([int]$opt.PollMilliseconds)
            if (-not $ready.Ready) {
                $rollback = Invoke-FuturionyxRollback -Entries @($startedEntries.ToArray()) -RepoRoot $root -StopOwnedProcess $stopOwned -Options $opt
                $title = 'Backend startup timeout'
                if ($ready.Reason -eq 'ProcessExited') { $title = 'Backend exited before ready' }
                return Complete-FuturionyxStartFailure -RepoRoot $root -Context $logContext -Title $title -Message ('The backend did not become ready at ' + $paths.BackendUrl + '/api/health: ' + $ready.Message + '.') -Details @(('Manual start: cd backend, then .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port ' + $paths.BackendPort)) -LogPaths $backendLogs -Options $opt -Cleanup $rollback
            }
        }

        # 5. Start frontend if needed.
        if (-not $frontendUp) {
            $startFrontendHook = { if ($opt.ContainsKey('StartFrontendProcess') -and $opt.StartFrontendProcess) { & $opt.StartFrontendProcess $root $paths $logDir } else { Start-FuturionyxFrontendProcess -RepoRoot $root -Paths $paths -LogDir $logDir } }
            try {
                $feInfo = & $startFrontendHook
            } catch {
                $rollback = Invoke-FuturionyxRollback -Entries @($startedEntries.ToArray()) -RepoRoot $root -StopOwnedProcess $stopOwned -Options $opt
                return Complete-FuturionyxStartFailure -RepoRoot $root -Context $logContext -Title 'Frontend launch failed' -Message 'Could not launch the frontend process.' -Details @($_.Exception.Message, 'Manual start: cd frontend, then npm run dev') -LogPaths $frontendLogs -Options $opt -Cleanup $rollback
            }
            if ($null -eq $feInfo -or [bool]$feInfo.Exited -or -not $feInfo.Pid) {
                $rollback = Invoke-FuturionyxRollback -Entries @($startedEntries.ToArray()) -RepoRoot $root -StopOwnedProcess $stopOwned -Options $opt
                return Complete-FuturionyxStartFailure -RepoRoot $root -Context $logContext -Title 'Frontend exited immediately' -Message 'The frontend process started but exited before it could be tracked.' -Details @('Manual start: cd frontend, then npm run dev') -LogPaths $frontendLogs -Options $opt -Cleanup $rollback
            }
            $feRecord = New-FuturionyxOwnershipRecord -RepoRoot $root -Service 'frontend' -ProcessInfo $feInfo
            $feRecordPath = Join-Path $logDir $paths.FrontendRecordName
            $feEntry = [pscustomobject]@{ Service = 'frontend'; Record = $feRecord; RecordPath = $feRecordPath }
            try {
                & $writeRecord $feRecordPath $feRecord
            } catch {
                $rollbackList = @($startedEntries.ToArray()) + @($feEntry)
                $rollback = Invoke-FuturionyxRollback -Entries $rollbackList -RepoRoot $root -StopOwnedProcess $stopOwned -Options $opt
                return Complete-FuturionyxStartFailure -RepoRoot $root -Context $logContext -Title 'Frontend ownership record failed' -Message 'The frontend started but its ownership record could not be written; the services started by this launch were terminated.' -Details @($_.Exception.Message) -LogPaths @($frontendLogs + $backendLogs) -Options $opt -Cleanup $rollback
            }
            $startedEntries.Add($feEntry)
            $frontendStarted = $true
            $frontendProbe = { if (-not [bool](& $probeFrontendIdentity)) { return $false }; return [bool](& $probeFrontendProxy) }
            $ready = Wait-FuturionyxServiceReadiness -Record $feRecord -Probe $frontendProbe -GetProcessInfo $getProc -Sleep $sleep -TimeoutSeconds ([int]$opt.TimeoutSeconds) -PollMilliseconds ([int]$opt.PollMilliseconds)
            if (-not $ready.Ready) {
                $rollback = Invoke-FuturionyxRollback -Entries @($startedEntries.ToArray()) -RepoRoot $root -StopOwnedProcess $stopOwned -Options $opt
                $title = 'Frontend startup timeout'
                if ($ready.Reason -eq 'ProcessExited') { $title = 'Frontend exited before ready' }
                return Complete-FuturionyxStartFailure -RepoRoot $root -Context $logContext -Title $title -Message ('The frontend did not become ready at ' + $paths.FrontendUrl + '/: ' + $ready.Message + '.') -Details @('Manual start: cd frontend, then npm run dev') -LogPaths @($frontendLogs + $backendLogs) -Options $opt -Cleanup $rollback
            }
        }

        # 6. Ready: open browser.
        if ($opt.OpenBrowser) {
            if ($opt.ContainsKey('OpenBrowserAction') -and $opt.OpenBrowserAction) {
                & $opt.OpenBrowserAction $paths.FrontendUrl
            } else {
                Start-Process -FilePath $paths.FrontendUrl | Out-Null
            }
        }
        return [pscustomobject]@{
            ExitCode = 0; Success = $true
            BackendStarted = $backendStarted; FrontendStarted = $frontendStarted
            BackendReused = [bool]($backendUp); FrontendReused = [bool]($frontendUp)
            LogDir = $logDir; LogMode = $logContext.Mode
            ReportPath = $null; ReportWritten = $false; ReportOpened = $false
            Cleanup = $null
        }
    } finally {
        Exit-FuturionyxLock $lock
    }
}

# ---------------------------------------------------------------------------
#  Stop orchestration
# ---------------------------------------------------------------------------

function Invoke-FuturionyxStop {
    param([string]$RepoRoot, [hashtable]$Options = @{})
    if ([string]::IsNullOrWhiteSpace($RepoRoot)) { $RepoRoot = Split-Path -Parent $script:FuturionyxModuleDir }
    $root = Get-FuturionyxNormalizedPath $RepoRoot
    $paths = Get-FuturionyxPaths -RepoRoot $root
    $opt = @{ LockTimeoutSeconds = 75; KillVerifyTimeoutMilliseconds = 5000; KillVerifyIntervalMilliseconds = 100; PortCheckDelayMilliseconds = 700 }
    foreach ($key in $Options.Keys) { $opt[$key] = $Options[$key] }

    $lines = New-Object System.Collections.Generic.List[string]
    $lock = Enter-FuturionyxLock -RepoRoot $root -TimeoutSeconds ([int]$opt.LockTimeoutSeconds)
    if (-not $lock.Acquired) {
        $lines.Add('[FAIL] Another Futurionyx launch or stop operation is still running (launcher lock wait timed out).')
        if ($lock.Error) { $lines.Add('       Lock error: ' + $lock.Error) }
        return [pscustomobject]@{ ExitCode = 1; Lines = @($lines); Failures = @('launcher lock unavailable'); StoppedPorts = @() }
    }
    try {
        $failures = @()
        $stoppedPorts = @()
        $candidateDirs = @($paths.RepoLogDir, $paths.FallbackLogDir)

        foreach ($service in @('backend', 'frontend')) {
            $spec = $script:FuturionyxServiceSpecs[$service]
            $foundRecord = $false
            foreach ($dir in $candidateDirs) {
                if (-not (Test-Path -LiteralPath $dir -PathType Container)) { continue }
                $legacy = Join-Path $dir $spec.LegacyPidName
                if (Test-Path -LiteralPath $legacy -PathType Leaf) {
                    try { Remove-Item -LiteralPath $legacy -Force -ErrorAction Stop; $lines.Add('[--] ' + $service + ': removed legacy bare PID file ' + $legacy + ' (not used for termination).') } catch { }
                }
                $recordPath = Join-Path $dir $spec.RecordName
                if (-not (Test-Path -LiteralPath $recordPath -PathType Leaf)) { continue }
                $foundRecord = $true
                $read = Read-FuturionyxOwnershipRecord -RecordPath $recordPath
                if (-not $read.Ok) {
                    $lines.Add('[FAIL] ' + $service + ': ownership record at ' + $recordPath + ' is unreadable or invalid (' + $read.Error + '); left untouched.')
                    $failures += ($service + ': invalid ownership record')
                    continue
                }
                $record = $read.Record
                $state = Get-FuturionyxOwnershipState -Record $record -RepoRoot $root -Options $opt
                $recPid = [string](Get-FuturionyxMember $record 'pid')
                switch ($state.Status) {
                    'Valid' {
                        $res = Stop-FuturionyxOwnedProcess -Record $record -RepoRoot $root -Options $opt
                        if ($res.Success) {
                            try { Remove-Item -LiteralPath $recordPath -Force -ErrorAction Stop } catch {
                                $lines.Add('[FAIL] ' + $service + ' was stopped but its ownership record could not be removed: ' + $_.Exception.Message)
                                $failures += ($service + ': ownership record removal failed')
                            }
                            $lines.Add('[OK] Stopped ' + $service + ' (PID ' + $recPid + '): ' + $res.Message + '; ownership record removed.')
                            if ($res.TaskkillExitCode -ne 0 -and $res.TaskkillExitCode -ne $null) {
                                $lines.Add('     Note: taskkill exited with code ' + $res.TaskkillExitCode + ' after the process was already absent.')
                            }
                            $stoppedPorts += [int]$spec.Port
                        } elseif ($res.RecordedProcessAbsent) {
                            try { Remove-Item -LiteralPath $recordPath -Force -ErrorAction Stop } catch { }
                            $lines.Add('[--] ' + $service + ': recorded process (PID ' + $recPid + ') is no longer running; stale ownership record removed.')
                        } else {
                            $lines.Add('[FAIL] Could not stop ' + $service + ' (PID ' + $recPid + '): ' + $res.Message + '. Ownership record kept at ' + $recordPath + '.')
                            $failures += ($service + ': termination failed')
                        }
                    }
                    'Absent' {
                        try { Remove-Item -LiteralPath $recordPath -Force -ErrorAction Stop } catch { }
                        $lines.Add('[--] ' + $service + ': not running (stale ownership record cleared for absent PID ' + $recPid + ').')
                    }
                    'PidReused' {
                        try { Remove-Item -LiteralPath $recordPath -Force -ErrorAction Stop } catch { }
                        $lines.Add('[--] ' + $service + ': recorded process (PID ' + $recPid + ') is gone; that PID now belongs to an unrelated process which was left untouched. Stale ownership record cleared.')
                    }
                    'WrongRepoRoot' {
                        $lines.Add('[FAIL] ' + $service + ': ownership record belongs to a different repository root (' + [string](Get-FuturionyxMember $record 'repo_root') + '); process left untouched and record kept at ' + $recordPath + '.')
                        $failures += ($service + ': wrong repository root')
                    }
                    default {
                        $lines.Add('[FAIL] ' + $service + ': ownership verification failed (' + $state.Status + ': ' + $state.Reason + '); process left untouched and record kept at ' + $recordPath + '.')
                        $failures += ($service + ': ' + $state.Status)
                    }
                }
            }
            if (-not $foundRecord) { $lines.Add('[--] ' + $service + ': not running under this launcher (no ownership record).') }
        }

        if ([int]$opt.PortCheckDelayMilliseconds -gt 0) {
            if ($opt.ContainsKey('Sleep') -and $opt.Sleep) { & $opt.Sleep ([int]$opt.PortCheckDelayMilliseconds) } else { Start-Sleep -Milliseconds ([int]$opt.PortCheckDelayMilliseconds) }
        }
        $portHook = { param($portValue) if ($opt.ContainsKey('GetPortListeners') -and $opt.GetPortListeners) { & $opt.GetPortListeners $portValue } else { Get-FuturionyxPortListeners -Port ([int]$portValue) } }
        $lines.Add('')
        foreach ($portValue in @([int]$paths.BackendPort, [int]$paths.FrontendPort)) {
            $listeners = @(& $portHook $portValue)
            if ($listeners.Count -eq 0) {
                $lines.Add('[OK] Port ' + $portValue + ' is free.')
            } else {
                foreach ($l in $listeners) {
                    $lines.Add('[WARN] Port ' + $portValue + ' is still in use by PID ' + [string](Get-FuturionyxMember $l 'Pid') + ' (' + [string](Get-FuturionyxMember $l 'Name') + '); not killed.')
                }
                if ($stoppedPorts -contains $portValue) {
                    $lines.Add('[FAIL] Port ' + $portValue + ' is still in use after stopping its Futurionyx service.')
                    $failures += ('port ' + $portValue + ' still in use after stop')
                }
            }
        }
        $lines.Add('')
        if ($failures.Count -eq 0) {
            $lines.Add('Futurionyx background services are stopped.')
        } else {
            $lines.Add('Stop completed with errors: see [FAIL] lines above.')
        }
        return [pscustomobject]@{
            ExitCode = $(if ($failures.Count -eq 0) { 0 } else { 1 })
            Lines = @($lines); Failures = @($failures); StoppedPorts = @($stoppedPorts)
        }
    } finally {
        Exit-FuturionyxLock $lock
    }
}

Export-ModuleMember -Function @(
    'Get-FuturionyxNormalizedPath', 'Test-FuturionyxPathsEqual', 'Get-FuturionyxHash', 'Get-FuturionyxMember',
    'Get-FuturionyxPaths', 'Test-FuturionyxDirectoryWritable', 'Resolve-FuturionyxLogContext',
    'New-FuturionyxErrorReport', 'Show-FuturionyxErrorReport',
    'Enter-FuturionyxLock', 'Exit-FuturionyxLock',
    'Get-FuturionyxProcessInfo', 'Get-FuturionyxResponseHeader', 'Test-FuturionyxBackendHealth', 'Test-FuturionyxFrontendIdentity',
    'Test-FuturionyxFrontendProxyHealth', 'Test-FuturionyxPortListening', 'Get-FuturionyxPortListeners',
    'Test-FuturionyxProjectFiles', 'Test-FuturionyxPrerequisites',
    'New-FuturionyxOwnershipRecord', 'Write-FuturionyxOwnershipRecord', 'Read-FuturionyxOwnershipRecord',
    'Test-FuturionyxOwnershipRecord', 'Get-FuturionyxOwnershipState',
    'Stop-FuturionyxOwnedProcess', 'Get-FuturionyxFreshProcessSnapshot',
    'Start-FuturionyxBackendProcess', 'Start-FuturionyxFrontendProcess',
    'Wait-FuturionyxServiceReadiness', 'Invoke-FuturionyxRollback', 'Complete-FuturionyxStartFailure',
    'Invoke-FuturionyxStart', 'Invoke-FuturionyxStop'
)
