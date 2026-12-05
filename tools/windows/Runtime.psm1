# Windows PowerShell 5.1 and PowerShell 7; no system Python or elevation required.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$script:Repository = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..')).TrimEnd('\')

function Get-RuntimePolicy {
    $policy = Get-Content -LiteralPath (Join-Path $script:Repository 'modules/portability/windows-runtime.json') -Raw | ConvertFrom-Json
    if ($policy.contract -ne 'windows-private-python-v1' -or $policy.architecture -ne 'amd64' -or
        $policy.version -notmatch '^3\.14\.[0-9]+$' -or $policy.sha256 -cnotmatch '^[a-f0-9]{64}$' -or
        $policy.url -cne ('https://www.python.org/ftp/python/{0}/python-{0}-embed-amd64.zip' -f $policy.version) -or
        $policy.archive_bytes -lt 1000000 -or $policy.archive_bytes -gt 20000000 -or
        $policy.expanded_bytes -gt 50000000 -or $policy.file_count -gt 100) { throw 'Invalid reviewed runtime policy.' }
    return $policy
}

function Assert-LocalPath([string]$Path) {
    if (-not $Path -or $Path -notmatch '^[a-zA-Z]:[\\/]' -or $Path -match '[\x00-\x1f]') { throw 'Use an absolute local drive path.' }
    foreach ($part in ($Path.Substring(3) -split '[\\/]')) {
        if (-not $part -or $part -match '[<>:"|?*]' -or $part -match '[ .]$' -or
            $part -match '^(?i:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(?:\.|$)') { throw 'Ambiguous Windows path refused.' }
    }
    $full = [IO.Path]::GetFullPath($Path).TrimEnd('\')
    if ($full.Length -lt 4 -or $full.StartsWith($script:Repository + '\', [StringComparison]::OrdinalIgnoreCase) -or
        $script:Repository.StartsWith($full + '\', [StringComparison]::OrdinalIgnoreCase) -or
        $full.Equals($script:Repository, [StringComparison]::OrdinalIgnoreCase)) { throw 'Runtime storage must be separate from the checkout.' }
    $probe = $full
    while ($probe) {
        if (Test-Path -LiteralPath $probe) {
            $item = Get-Item -LiteralPath $probe -Force
            if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'Linked or junction storage refused.' }
            if (Test-Path -LiteralPath (Join-Path $probe '.git')) { throw 'Runtime storage cannot be inside a Git checkout.' }
        }
        $probe = [IO.Path]::GetDirectoryName($probe)
    }
    return $full
}

function Set-RuntimeDescriptor([string]$Path, [bool]$Directory, $Acl) {
    # Persist only changed sections; Set-Acl can request unrelated audit privileges.
    if ($PSVersionTable.PSVersion.Major -le 5) {
        if ($Directory) { [IO.Directory]::SetAccessControl($Path, $Acl) } else { [IO.File]::SetAccessControl($Path, $Acl) }
    } else { [IO.FileSystemAclExtensions]::SetAccessControl((Get-Item -LiteralPath $Path -Force), $Acl) }
}

function Assert-RuntimeAcl([string]$Path, [switch]$Create) {
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
    $approved = @($sid.Value, 'S-1-5-18', 'S-1-5-32-544') | Select-Object -Unique
    if ($Create) {
        $isDirectory = (Get-Item -LiteralPath $Path -Force).PSIsContainer
        $acl = if ($isDirectory) { New-Object Security.AccessControl.DirectorySecurity } else { New-Object Security.AccessControl.FileSecurity }
        $acl.SetAccessRuleProtection($true, $false)
        foreach ($value in $approved) {
            $identity = New-Object Security.Principal.SecurityIdentifier($value)
            $rule = if ($isDirectory) {
                New-Object Security.AccessControl.FileSystemAccessRule($identity, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')
            } else { New-Object Security.AccessControl.FileSystemAccessRule($identity, 'FullControl', 'Allow') }
            $acl.AddAccessRule($rule)
        }
        # A new object can inherit Modify without WriteOwner. Its creator can first
        # establish its private DACL, then assign its own SID using that DACL.
        Set-RuntimeDescriptor $Path $isDirectory $acl
        $ownerAcl = if ($isDirectory) { New-Object Security.AccessControl.DirectorySecurity } else { New-Object Security.AccessControl.FileSecurity }
        $ownerAcl.SetOwner($sid)
        Set-RuntimeDescriptor $Path $isDirectory $ownerAcl
    }
    $actual = Get-Acl -LiteralPath $Path
    if ($actual.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne $sid.Value) { throw 'Runtime owner mismatch; no permission repair performed.' }
    $rules = @($actual.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]))
    $ownerAccess = $false
    if ($rules.Count -eq 0) { throw 'Empty runtime permissions refused.' }
    foreach ($rule in $rules) {
        if ($rule.IdentityReference.Value -notin $approved -or $rule.AccessControlType -ne 'Allow') { throw 'Non-private runtime permissions refused.' }
        if ($rule.IdentityReference.Value -eq $sid.Value -and
            ($rule.FileSystemRights -band [Security.AccessControl.FileSystemRights]::FullControl) -eq [Security.AccessControl.FileSystemRights]::FullControl) { $ownerAccess = $true }
    }
    if (-not $ownerAccess) { throw 'Runtime owner access missing.' }
}

function Write-NewBytes([string]$Path, [byte[]]$Bytes) {
    $stream = [IO.File]::Open($Path, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try { $stream.Write($Bytes, 0, $Bytes.Length); $stream.Flush($true) } finally { $stream.Dispose() }
    Assert-RuntimeAcl $Path -Create
}

function Get-StreamHash($Stream) {
    $hash = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($hash.ComputeHash($Stream))).Replace('-', '').ToLowerInvariant() } finally { $hash.Dispose() }
}

function Assert-Archive([string]$Path, $Policy) {
    if ((Get-Item -LiteralPath $Path).Length -ne $Policy.archive_bytes -or
        (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() -cne $Policy.sha256) { throw 'Runtime archive size or SHA256 mismatch.' }
}

function Receive-RuntimeArchive([string]$Path, $Policy) {
    Add-Type -AssemblyName System.Net.Http
    $handler = New-Object Net.Http.HttpClientHandler
    $handler.AllowAutoRedirect = $false
    $client = New-Object Net.Http.HttpClient($handler)
    $client.Timeout = [TimeSpan]::FromSeconds(90)
    $response = $null
    try {
        $response = $client.GetAsync($Policy.url, [Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult()
        if ([int]$response.StatusCode -ne 200 -or $response.Content.Headers.ContentLength -ne $Policy.archive_bytes) { throw 'Official runtime download size/status refused.' }
        $inputStream = $response.Content.ReadAsStreamAsync().GetAwaiter().GetResult()
        $outputStream = [IO.File]::Open($Path, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
        try {
            $buffer = New-Object byte[] 65536
            $total = 0
            $deadline = [DateTime]::UtcNow.AddSeconds(90)
            while ($true) {
                $pending = $inputStream.ReadAsync($buffer, 0, $buffer.Length)
                $remaining = [int][Math]::Max(1, ($deadline - [DateTime]::UtcNow).TotalMilliseconds)
                if (-not $pending.Wait($remaining)) { throw 'Runtime download timed out.' }
                $count = $pending.GetAwaiter().GetResult()
                if ($count -eq 0) { break }
                $total += $count
                if ($total -gt $Policy.archive_bytes -or [DateTime]::UtcNow -gt $deadline) { throw 'Runtime download limit exceeded.' }
                $outputStream.Write($buffer, 0, $count)
            }
            $outputStream.Flush($true)
        } finally { $inputStream.Dispose(); $outputStream.Dispose() }
        Assert-RuntimeAcl $Path -Create
    } finally { if ($response) { $response.Dispose() }; $client.Dispose(); $handler.Dispose() }
}

function Open-RuntimeRoot([string]$Root, $Policy, [switch]$Create) {
    $full = Assert-LocalPath $Root
    if (-not (Test-Path -LiteralPath ([IO.Path]::GetDirectoryName($full)) -PathType Container)) { throw 'Create the private storage parent first.' }
    $marker = Join-Path $full 'bootstrap.json'
    if (-not (Test-Path -LiteralPath $full)) {
        if (-not $Create) { throw 'Runtime is not prepared.' }
        New-Item -ItemType Directory -Path $full -ErrorAction Stop | Out-Null
        Assert-RuntimeAcl $full -Create
        $receipt = @{contract=$Policy.contract; version=$Policy.version; archive_sha256=$Policy.sha256} | ConvertTo-Json -Compress
        Write-NewBytes $marker ([Text.Encoding]::UTF8.GetBytes($receipt))
    }
    if (-not (Test-Path -LiteralPath $marker -PathType Leaf)) { throw 'Existing directory has no matching installer ownership marker.' }
    Assert-RuntimeAcl $full
    foreach ($item in Get-ChildItem -LiteralPath $full -Force) {
        if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'Unexpected directory or link in private runtime.' }
        Assert-RuntimeAcl $item.FullName
    }
    if ((Get-Item -LiteralPath $marker).Length -gt 4096) { throw 'Invalid runtime marker.' }
    $receipt = Get-Content -LiteralPath $marker -Raw | ConvertFrom-Json
    if (@($receipt.PSObject.Properties).Count -ne 3 -or $receipt.contract -cne $Policy.contract -or
        $receipt.version -cne $Policy.version -or $receipt.archive_sha256 -cne $Policy.sha256) { throw 'Runtime policy changed; use a separate versioned directory.' }
    return $full
}

function Test-RuntimeFiles([string]$Root, $Policy, [switch]$FillMissing) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = Join-Path $Root 'runtime.zip'
    Assert-Archive $archive $Policy
    $zip = [IO.Compression.ZipFile]::OpenRead($archive)
    try {
        $names = @{}
        $bytes = 0L
        foreach ($entry in $zip.Entries) {
            # The reviewed archive is flat; no directory extraction, ADS or traversal.
            if ($entry.FullName -notmatch '^[a-zA-Z0-9_][a-zA-Z0-9_.-]*$' -or $names.ContainsKey($entry.FullName) -or
                $entry.FullName -in @('runtime.zip', 'bootstrap.json') -or $entry.FullName -match '[.]$' -or
                (($entry.ExternalAttributes -shr 16) -band 0xF000) -eq 0xA000) { throw 'Unsafe runtime archive entry.' }
            $names[$entry.FullName] = $true
            $bytes += $entry.Length
            if ($bytes -gt $Policy.expanded_bytes -or $names.Count -gt $Policy.file_count) { throw 'Runtime extraction bounds exceeded.' }
        }
        if ($bytes -ne $Policy.expanded_bytes -or $names.Count -ne $Policy.file_count -or
            -not $names.ContainsKey('python.exe') -or -not $names.ContainsKey('python314._pth')) { throw 'Runtime archive layout changed.' }
        foreach ($file in Get-ChildItem -LiteralPath $Root -Force) {
            if ($file.Name -notin @('runtime.zip', 'bootstrap.json') -and -not $names.ContainsKey($file.Name)) { throw 'Unrecognized runtime file; no overwrite or cleanup performed.' }
        }
        foreach ($entry in $zip.Entries) {
            $destination = Join-Path $Root $entry.FullName
            if (-not (Test-Path -LiteralPath $destination)) {
                if (-not $FillMissing) { throw 'Incomplete runtime; rerun Prepare with the reviewed archive.' }
                $source = $entry.Open()
                $target = [IO.File]::Open($destination, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
                try { $source.CopyTo($target); $target.Flush($true) } finally { $source.Dispose(); $target.Dispose() }
                Assert-RuntimeAcl $destination -Create
            }
            $source = $entry.Open()
            try { $expected = Get-StreamHash $source } finally { $source.Dispose() }
            if ((Get-Item -LiteralPath $destination).Length -ne $entry.Length -or
                (Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash.ToLowerInvariant() -cne $expected) { throw 'Modified or partial runtime file refused; preserve it for review.' }
        }
    } finally { $zip.Dispose() }
}

function Initialize-HomelabRuntime {
    [CmdletBinding()]
    param([Parameter(Mandatory=$true)][string]$Root, [string]$Archive)
    $policy = Get-RuntimePolicy
    if ($env:OS -ne 'Windows_NT' -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64' -or -not [Environment]::Is64BitProcess) { throw 'Use native 64-bit PowerShell on Windows amd64.' }
    # Verify a supplied archive before creating any runtime state.
    if ($Archive) { $Archive = Assert-LocalPath $Archive; Assert-Archive $Archive $policy }
    $full = Open-RuntimeRoot $Root $policy -Create
    $cached = Join-Path $full 'runtime.zip'
    if (-not (Test-Path -LiteralPath $cached)) {
        if ($Archive) {
            [IO.File]::Copy($Archive, $cached, $false)
            Assert-RuntimeAcl $cached -Create
        } else {
            $partial = Join-Path $full 'runtime.download'
            Receive-RuntimeArchive $partial $policy
            Assert-Archive $partial $policy
            [IO.File]::Move($partial, $cached)
        }
    }
    Test-RuntimeFiles $full $policy -FillMissing
    $null = Get-HomelabRuntime $full
    return [pscustomobject]@{contract=$policy.contract; version=$policy.version; integrity='verified'; system_changed=$false; application_recovery_tested=$false}
}

function Get-HomelabRuntime {
    [CmdletBinding()]
    param([Parameter(Mandatory=$true)][string]$Root)
    if ($env:OS -ne 'Windows_NT' -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64' -or -not [Environment]::Is64BitProcess) { throw 'Use native 64-bit PowerShell on Windows amd64.' }
    $policy = Get-RuntimePolicy
    $full = Open-RuntimeRoot $Root $policy
    Test-RuntimeFiles $full $policy
    $python = Join-Path $full 'python.exe'
    $version = & $python -I -B -c 'import platform; print(platform.python_version())'
    if ($LASTEXITCODE -ne 0 -or $version -cne $policy.version) { throw 'Prepared runtime version probe failed.' }
    return $python
}

function Get-HomelabWindowsReadiness {
    if ($env:OS -ne 'Windows_NT') { throw 'Windows bootstrap requires Windows.' }
    $commands = @{}
    foreach ($name in @('git', 'docker', 'wsl')) { $commands[$name] = [bool](Get-Command $name -CommandType Application -ErrorAction SilentlyContinue) }
    return [pscustomobject]@{
        contract='windows-bootstrap-readiness-v1'; architecture=$env:PROCESSOR_ARCHITECTURE
        powershell=$PSVersionTable.PSVersion.ToString(); commands=$commands
        docker_engine_checked=$false; wsl_version_checked=$false; system_python_required=$false
        changes_performed=$false; clean_windows_application_recovery_tested=$false
        next_step='Prepare a private runtime, then Run doctor --json. Install Docker/WSL separately on the disposable test host.'
    }
}

Export-ModuleMember -Function Initialize-HomelabRuntime, Get-HomelabRuntime, Get-HomelabWindowsReadiness
