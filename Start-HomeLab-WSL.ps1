# Windows entry point for the Linux CLI in a dedicated Ubuntu WSL 2 distribution.
[CmdletBinding(DefaultParameterSetName='Start', PositionalBinding=$false)]
param(
    [ValidatePattern('\A[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\z')]
    [string]$Distro = 'Ubuntu-24.04',
    [ValidatePattern('\A[a-z_][a-z0-9_-]{0,31}\z')]
    [string]$User,
    [Parameter(ParameterSetName='Start')]
    [ValidatePattern('\A[a-z0-9-]+(,[a-z0-9-]+)*\z')]
    [string]$Apps,
    [Parameter(ParameterSetName='Start')]
    [ValidatePattern('\A[A-Za-z0-9][A-Za-z0-9_. -]{0,63}\z')]
    [string]$RootName = 'HomeLabLocal',
    [Parameter(ParameterSetName='Start')]
    [switch]$Resume,
    [Parameter(ParameterSetName='Start')]
    [switch]$PlanOnly,
    [Parameter(Mandatory,ParameterSetName='Check')]
    [switch]$Check,
    [Parameter(Mandatory,ParameterSetName='Catalog')]
    [switch]$Catalog,
    [Parameter(Mandatory,ParameterSetName='Version')]
    [switch]$Version
)
$ErrorActionPreference = 'Stop'
if ($Resume -and (!$Apps -or $PlanOnly)) { throw 'Use -Resume with -Apps and without -PlanOnly.' }
if ($RootName -ne $RootName.Trim()) { throw 'Remove leading or trailing spaces from -RootName.' }
$wsl = Join-Path $env:SystemRoot 'System32\wsl.exe'
if (!(Test-Path -LiteralPath $wsl -PathType Leaf)) { throw 'WSL is missing. See docs/windows-wsl.md.' }
if ($PSScriptRoot -notmatch '^[A-Za-z]:\\') { throw 'Extract the kit to a local Windows drive first.' }
$options = @('--distribution', $Distro)
if ($User) { $options += @('--user', $User) }
$mode = $PSCmdlet.ParameterSetName
if ($PlanOnly) { $mode = 'Plan' }
if ($Resume) { $mode = 'Resume' }

# --exec avoids a shell. Keep user arguments separate from this fixed program
# and leave stdin connected to the existing plan confirmation prompts.
$preflight = @'
import os, platform, pwd, subprocess, sys
from pathlib import Path

def require(ok, message):
    if not ok:
        raise SystemExit('HomeLab: ' + message + ' See docs/windows-wsl.md.')

require(sys.version_info >= (3, 12), 'Ubuntu Python 3.12 or newer is required.')
require('wsl2' in platform.release().lower() and platform.freedesktop_os_release().get('ID') == 'ubuntu',
        'Select Ubuntu running in WSL 2.')
require(os.getuid() != 0 and os.geteuid() == os.getuid(), 'Select an ordinary Ubuntu user.')
kit = Path.cwd() / 'homelab_cli.py'
require(kit.is_file(), 'Cannot read the extracted kit from Ubuntu.')
home = Path(pwd.getpwuid(os.getuid()).pw_dir)
require(home.parent == Path('/home') and home.resolve() == home and home.is_dir()
        and home.stat().st_uid == os.getuid() and home.stat().st_dev == Path('/').stat().st_dev,
        'Use an owner-controlled home directory on the Ubuntu root filesystem.')
os.chdir(home)
os.environ['HOME'] = str(home)
os.environ['PATH'] = '/usr/sbin:/usr/bin:/sbin:/bin'
os.umask(0o077)
mode, folder, *apps = sys.argv[1:]

def launch(*args):
    os.execv(sys.executable, [sys.executable, '-I', '-B', str(kit), *args])

if mode == 'Version':
    launch('--version')
if mode == 'Catalog':
    launch('catalog')

def docker(*args):
    try:
        return subprocess.run(['/usr/bin/docker', *args], check=True, capture_output=True,
                              text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        raise SystemExit('HomeLab: check Ubuntu Docker Engine, Compose and user permissions. See docs/windows-wsl.md.')

require(not any(os.environ.get(k) for k in ('DOCKER_HOST', 'DOCKER_CONTEXT', 'DOCKER_CONFIG',
        'DOCKER_TLS', 'DOCKER_TLS_VERIFY', 'DOCKER_CERT_PATH')), 'Remove Docker overrides before starting.')
require(docker('context', 'show') == 'default' and
        docker('context', 'inspect', 'default', '--format', '{{.Endpoints.docker.Host}}')
        in ('unix:///var/run/docker.sock', 'unix:///run/docker.sock'), 'Use the default Ubuntu Docker socket.')
sock = Path('/run/docker.sock')
require(sock.is_socket() and sock.resolve() == sock and sock.stat().st_uid == 0
        and Path('/var/run/docker.sock').resolve() == sock, 'A local Ubuntu Docker socket is required.')
try:
    pid = int(Path('/run/docker.pid').read_text().strip())
    local_daemon = Path(f'/proc/{pid}/comm').read_text().strip() == 'dockerd'
except (OSError, ValueError):
    local_daemon = False
require(local_daemon, 'Start Docker Engine inside this Ubuntu distribution. Check for Desktop integration.')
engine = docker('info', '--format', '{{.OSType}} {{.Architecture}} {{.MemoryLimit}} {{.SwapLimit}}')
require(engine in ('linux x86_64 true true', 'linux amd64 true true'),
        'An amd64 Linux engine with memory and swap limits is required.')
compose = docker('compose', 'version', '--short').lstrip('v').split('.')[0]
require(compose.isdecimal() and int(compose) >= 2, 'Install the Docker Compose v2 plugin or newer.')
if mode == 'Check':
    print('HomeLab: Ubuntu WSL 2, Python, local Docker, Compose, memory and swap checks passed.')
    sys.exit(0)
root = home / folder
require(root.parent == home and not root.is_symlink() and not root.is_mount(),
        'Choose a plain folder name under your Ubuntu home directory.')
args = ['start', '--root', str(root)]
if apps:
    args.extend(['--apps', apps[0]])
if mode == 'Plan':
    args.append('--plan-only')
elif mode == 'Resume':
    args.append('--resume')
launch(*args)
'@
$options += @('--cd', $PSScriptRoot, '--exec', '/usr/bin/python3', '-I', '-B', '-c',
              $preflight.Replace("`r`n", "`n"), $mode, $RootName)
if ($Apps) { $options += $Apps }
& $wsl @options
exit $LASTEXITCODE
