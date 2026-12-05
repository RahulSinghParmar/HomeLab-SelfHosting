# Private CLI runtime only. Never installs Docker, changes PATH, elevates or reboots.
[CmdletBinding(PositionalBinding=$false)]
param(
    [ValidateSet('Inspect', 'Prepare', 'Run')][string]$Action = 'Inspect',
    [string]$RuntimeRoot,
    [string]$Archive,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$CliArguments
)
$ErrorActionPreference = 'Stop'
try {
    Import-Module (Join-Path $PSScriptRoot 'tools/windows/Runtime.psm1') -Force
    if ($Action -eq 'Inspect') {
        if ($RuntimeRoot -or $Archive -or $CliArguments) { throw 'Inspect accepts no runtime or CLI arguments.' }
        Get-HomelabWindowsReadiness | ConvertTo-Json -Depth 4
        exit 0
    }
    if (-not $RuntimeRoot) { throw 'An explicit private RuntimeRoot is required.' }
    if ($Action -eq 'Prepare') {
        if ($CliArguments) { throw 'Prepare accepts no CLI arguments.' }
        Initialize-HomelabRuntime -Root $RuntimeRoot -Archive $Archive | ConvertTo-Json
        exit 0
    }
    if ($Archive) { throw 'Run cannot download or prepare a runtime; use Prepare first.' }
    if (-not $CliArguments) { throw 'Run requires CLI arguments, for example --version.' }
    $python = Get-HomelabRuntime -Root $RuntimeRoot
    & $python -I -B (Join-Path $PSScriptRoot 'homelab_cli.py') @CliArguments
    exit $LASTEXITCODE
} catch {
    # Exception details may include local paths; keep the public failure line reduced.
    [Console]::Error.WriteLine('Windows bootstrap refused: ' + $_.Exception.Message)
    exit 2
}
