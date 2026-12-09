# Real official runtime and native launcher exercise. Synthetic, outside Git; no Docker changes.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Archive,
      [Parameter(Mandatory=$true)][string]$TestParent,
      [string]$Report)
$ErrorActionPreference = 'Stop'
$repository = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$expectedVersion = (Get-Content -LiteralPath (Join-Path $repository 'catalog/services.json') -Raw -Encoding UTF8 | ConvertFrom-Json).release
Import-Module (Join-Path $repository 'tools/windows/Runtime.psm1') -Force
if (-not (Test-Path -LiteralPath $TestParent -PathType Container)) { throw 'Create a separate test parent first.' }
$trial = Join-Path $TestParent ('Windows runtime trial ' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $trial | Out-Null
$runtime = Join-Path $trial 'Private Python runtime'
$checks = [ordered]@{}
function Expect-Refusal([string]$Name, [scriptblock]$Operation) {
    $refused = $false
    try { & $Operation | Out-Null } catch { $refused = $true }
    if (-not $refused) { throw ('Expected refusal: ' + $Name) }
    $checks[$Name] = $true
}
function Set-FixtureAccess([string]$Path, $Acl) {
    if ($PSVersionTable.PSVersion.Major -le 5) { [IO.File]::SetAccessControl($Path, $Acl) }
    else { [IO.FileSystemAclExtensions]::SetAccessControl((Get-Item -LiteralPath $Path), $Acl) }
}
$pathBefore = $env:PATH
$userPath = [Environment]::GetEnvironmentVariable('PATH', 'User')
$machinePath = [Environment]::GetEnvironmentVariable('PATH', 'Machine')
$shell = (Get-Process -Id $PID).Path
$entry = Join-Path $repository 'setup-windows.ps1'
try {
    # No python, py or python3 command is available to the tested launcher.
    $env:PATH = Join-Path $env:SystemRoot 'System32'
    foreach ($command in @('python', 'python3', 'py')) {
        if (Get-Command $command -CommandType Application -ErrorAction SilentlyContinue) { throw 'System Python remains visible in the trial.' }
    }
    $null = Initialize-HomelabRuntime -Root $runtime -Archive $Archive
    $python = Get-HomelabRuntime -Root $runtime
    $checks['official_runtime_without_system_python'] = $true
    $initialHash = (Get-FileHash -LiteralPath $python).Hash
    $null = Initialize-HomelabRuntime -Root $runtime -Archive $Archive
    if ((Get-FileHash -LiteralPath $python).Hash -ne $initialHash) { throw 'Reusing runtime changed the executable.' }
    $checks['verified_idempotent_prepare'] = $true
    $version = & $shell -NoProfile -NonInteractive -File $entry -Action Run -RuntimeRoot $runtime --version
    if ($LASTEXITCODE -ne 0 -or (($version -join "`n").Trim() -cne $expectedVersion)) { throw 'Native isolated CLI launcher failed.' }
    $checks['native_cli_with_spaces'] = $true
    Push-Location $trial
    try {
        Copy-Item -LiteralPath (Join-Path $repository 'examples/windows.settings.example.json') -Destination (Join-Path $trial 'example settings.json')
        $result = & $shell -NoProfile -NonInteractive -File $entry -Action Run -RuntimeRoot $runtime validate --config 'example settings.json'
        if ($LASTEXITCODE -ne 0) { throw 'Relative settings path or argument forwarding failed.' }
        $checks['preserved_working_directory_and_arguments'] = $true
        $null = & $shell -NoProfile -NonInteractive -File $entry -Action Run -RuntimeRoot $runtime portability plan --target windows-amd64 --modules core
        if ($LASTEXITCODE -ne 0) { throw 'Embedded runtime portability planning failed.' }
        $checks['embedded_core_planning'] = $true
        $priorPreference = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue' # Windows PowerShell represents native stderr as ErrorRecord.
            $null = & $shell -NoProfile -NonInteractive -File $entry -Action Run -RuntimeRoot $runtime validate --config 'missing settings.json' 2>&1
            $failureExit = $LASTEXITCODE
        } finally { $ErrorActionPreference = $priorPreference }
        if ($failureExit -ne 2) { throw 'CLI refusal exit code was lost.' }
        $checks['cli_failure_exit_preserved'] = $true
    } finally { Pop-Location }
    $fixture = Join-Path $trial 'owner content.txt'
    [IO.File]::WriteAllText($fixture, 'Synthetic owner content must survive refusals.')
    $fixtureHash = (Get-FileHash -LiteralPath $fixture).Hash
    $foreign = Join-Path $trial 'Unowned directory'
    New-Item -ItemType Directory -Path $foreign | Out-Null
    Expect-Refusal 'foreign_root_refused' { Initialize-HomelabRuntime -Root $foreign -Archive $Archive }
    Expect-Refusal 'missing_parent_refused' { Initialize-HomelabRuntime -Root (Join-Path $trial 'Missing parent/runtime') -Archive $Archive }
    Expect-Refusal 'checkout_storage_refused' { Initialize-HomelabRuntime -Root (Join-Path $repository 'runtime-test') -Archive $Archive }
    $badArchive = Join-Path $trial 'invalid archive.zip'
    [IO.File]::WriteAllText($badArchive, 'not a runtime')
    $badRoot = Join-Path $trial 'Bad archive runtime'
    Expect-Refusal 'bad_archive_refused_before_mutation' { Initialize-HomelabRuntime -Root $badRoot -Archive $badArchive }
    if (Test-Path -LiteralPath $badRoot) { throw 'Bad archive created runtime state.' }
    $permissionFile = Join-Path $runtime 'LICENSE.txt'
    $accessSection = [Security.AccessControl.AccessControlSections]::Access
    $originalSddl = (Get-Acl -LiteralPath $permissionFile).GetSecurityDescriptorSddlForm($accessSection)
    $changedAcl = New-Object Security.AccessControl.FileSecurity
    $changedAcl.SetSecurityDescriptorSddlForm($originalSddl, $accessSection)
    $users = New-Object Security.Principal.SecurityIdentifier('S-1-5-32-545')
    $broadRule = New-Object Security.AccessControl.FileSystemAccessRule($users, 'Read', 'Allow')
    $changedAcl.AddAccessRule($broadRule)
    Set-FixtureAccess $permissionFile $changedAcl
    $broadSddl = (Get-Acl -LiteralPath $permissionFile).GetSecurityDescriptorSddlForm($accessSection)
    Expect-Refusal 'permissive_file_acl_refused' { Get-HomelabRuntime -Root $runtime }
    Expect-Refusal 'existing_acl_not_repaired' { Initialize-HomelabRuntime -Root $runtime -Archive $Archive }
    if ((Get-Acl -LiteralPath $permissionFile).GetSecurityDescriptorSddlForm($accessSection) -cne $broadSddl) { throw 'Existing ACL was repaired automatically.' }
    # Restore only the deliberately modified synthetic test fixture for subsequent cases.
    $restoredAcl = New-Object Security.AccessControl.FileSecurity
    $restoredAcl.SetSecurityDescriptorSddlForm($originalSddl, $accessSection)
    Set-FixtureAccess $permissionFile $restoredAcl
    # Simulate a committed extraction boundary; a missing complete entry can resume.
    $removed = Join-Path $runtime 'LICENSE.txt'
    Remove-Item -LiteralPath $removed
    Expect-Refusal 'incomplete_runtime_cannot_run' { Get-HomelabRuntime -Root $runtime }
    $null = Initialize-HomelabRuntime -Root $runtime -Archive $Archive
    $checks['missing_complete_entry_resumed'] = Test-Path -LiteralPath $removed
    $unknown = Join-Path $runtime 'foreign.py'
    [IO.File]::WriteAllText($unknown, '# synthetic unexpected runtime file')
    Expect-Refusal 'unknown_runtime_file_refused' { Get-HomelabRuntime -Root $runtime }
    Remove-Item -LiteralPath $unknown
    # Partial/tampered existing files must be preserved and refused, never repaired in place.
    $tampered = Join-Path $runtime 'python314._pth'
    [IO.File]::AppendAllText($tampered, "`n# changed fixture")
    $tamperedHash = (Get-FileHash -LiteralPath $tampered).Hash
    Expect-Refusal 'tampered_runtime_cannot_run' { Get-HomelabRuntime -Root $runtime }
    Expect-Refusal 'tampered_runtime_not_overwritten' { Initialize-HomelabRuntime -Root $runtime -Archive $Archive }
    if ((Get-FileHash -LiteralPath $tampered).Hash -ne $tamperedHash) { throw 'Tampered file was overwritten.' }
    $link = Join-Path $trial 'Linked parent'
    New-Item -ItemType Junction -Path $link -Target $foreign | Out-Null
    Expect-Refusal 'junction_storage_refused' { Initialize-HomelabRuntime -Root (Join-Path $link 'runtime') -Archive $Archive }
    if ((Get-FileHash -LiteralPath $fixture).Hash -ne $fixtureHash) { throw 'Owner fixture changed.' }
    $checks['owner_content_preserved'] = $true
    if ($userPath -cne [Environment]::GetEnvironmentVariable('PATH', 'User') -or
        $machinePath -cne [Environment]::GetEnvironmentVariable('PATH', 'Machine')) { throw 'Persistent PATH changed.' }
    $checks['persistent_path_unchanged'] = $true
} finally { $env:PATH = $pathBefore }
$proof = [ordered]@{
    contract='windows-bootstrap-trial-v1'; platform='windows-amd64'; shell=$PSVersionTable.PSVersion.ToString()
    runtime='3.14.10'; checks=$checks; docker_touched=$false; clean_windows_os_tested=$false
    application_recovery_tested=$false; phase9_complete=$false
}
$proof['controller_commit'] = if ($env:GITHUB_SHA -match '^[a-f0-9]{40}$') { $env:GITHUB_SHA } else { $null }
$sourceHashes = [ordered]@{}
foreach ($relative in @('setup-windows.ps1', 'tools/windows/Runtime.psm1', 'homelab_cli.py', 'modules/portability/windows-runtime.json', 'tests/Test-WindowsBootstrap.ps1')) {
    $sourceHashes[$relative] = (Get-FileHash -LiteralPath (Join-Path $repository $relative) -Algorithm SHA256).Hash.ToLowerInvariant()
}
$proof['source_sha256'] = $sourceHashes
if (@($checks.Values | Where-Object { $_ -ne $true }).Count) { throw 'Incomplete bootstrap checks.' }
if ($Report) {
    if (Test-Path -LiteralPath $Report) { throw 'Report exists; no overwrite.' }
    # Caller selects an outside-Git destination; no paths or content enter the proof.
    $reportPath = [IO.Path]::GetFullPath($Report)
    if ($reportPath.StartsWith($repository, [StringComparison]::OrdinalIgnoreCase)) { throw 'Report must stay outside Git.' }
    $stream = [IO.File]::Open($reportPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try { $payload = [Text.Encoding]::UTF8.GetBytes(($proof | ConvertTo-Json -Depth 5)); $stream.Write($payload, 0, $payload.Length); $stream.Flush($true) } finally { $stream.Dispose() }
}
$proof | ConvertTo-Json -Depth 5
