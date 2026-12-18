"""Exercise the launcher without starting WSL, Docker or any containers."""
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / 'Start-HomeLab-WSL.ps1').read_text(encoding='utf-8')
PREFLIGHT = SCRIPT.split("$preflight = @'\n", 1)[1].split("\n'@", 1)[0]


class UbuntuPath(PurePosixPath):
    """Model the default Ubuntu filesystem, including /var/run -> /run."""
    @classmethod
    def cwd(cls):
        return cls('/mnt/d/Published Kit')

    def resolve(self):
        return type(self)(str(self).replace('/var/run/', '/run/'))

    def stat(self):
        return SimpleNamespace(st_uid=0 if self.name == 'docker.sock' else 1000, st_dev=8)

    def read_text(self):
        return {'/run/docker.pid': '431', '/proc/431/comm': 'dockerd\n'}[str(self)]

    def is_dir(self):
        return str(self) == '/home/alex'

    def is_file(self):
        return str(self) == '/mnt/d/Published Kit/homelab_cli.py'

    def is_socket(self):
        return str(self) == '/run/docker.sock'

    def is_mount(self):
        return False

    def is_symlink(self):
        return False


class UbuntuPreflightTests(unittest.TestCase):
    def run_guest(self, *args, uid=1000, env=None, home='/home/alex', kernel='6.6-microsoft-standard-WSL2',
                  context='default', endpoint='unix:///var/run/docker.sock',
                  engine='linux x86_64 true true', compose='2.37.1'):
        self.probes = []

        def probe(command, **options):
            self.assertEqual(command[0], '/usr/bin/docker')
            self.assertFalse(options.get('shell'))
            self.probes.append(command[1])
            outputs = {('context', 'show'): context, ('context', 'inspect'): endpoint,
                       ('info', '--format'): engine, ('compose', 'version'): compose}
            return SimpleNamespace(stdout=outputs[tuple(command[1:3])])

        # Only the imports used in the embedded program are available to it.
        launch = Mock(side_effect=SystemExit(0))
        guest = {
            'os': SimpleNamespace(getuid=lambda: uid, geteuid=lambda: uid, environ=env or {},
                                  chdir=Mock(), umask=Mock(), execv=launch),
            'platform': SimpleNamespace(release=lambda: kernel, freedesktop_os_release=lambda: {'ID': 'ubuntu'}),
            'pwd': SimpleNamespace(getpwuid=lambda _: SimpleNamespace(pw_dir=home)),
            'pathlib': SimpleNamespace(Path=UbuntuPath),
            'subprocess': SimpleNamespace(run=probe, SubprocessError=subprocess.SubprocessError),
            'sys': SimpleNamespace(argv=['-c', *args], executable='/usr/bin/python3',
                                   version_info=(3, 12), exit=sys.exit),
        }
        with patch.dict(sys.modules, guest), self.assertRaises(SystemExit) as result:
            exec(compile(PREFLIGHT, 'Start-HomeLab-WSL.ps1', 'exec'), {})
        if result.exception.code != 0:
            launch.assert_not_called()
            return result.exception.code
        if not launch.called:
            return None
        executable, argv = launch.call_args.args
        self.assertEqual(executable, '/usr/bin/python3')
        self.assertEqual(argv[:4], [executable, '-I', '-B', '/mnt/d/Published Kit/homelab_cli.py'])
        return argv[4:]

    def test_default_ubuntu_pid_socket_and_linux_storage(self):
        self.assertEqual(self.run_guest('Start', 'HomeLabLocal'),
                         ['start', '--root', '/home/alex/HomeLabLocal'])
        self.assertEqual(self.probes, ['context', 'context', 'info', 'compose'])
        for mode, flag in [('Plan', '--plan-only'), ('Resume', '--resume')]:
            self.assertEqual(self.run_guest(mode, 'Fresh Test', 'glance,uptime-kuma'),
                             ['start', '--root', '/home/alex/Fresh Test', '--apps', 'glance,uptime-kuma', flag])

    def test_info_modes_do_not_launch_an_installation(self):
        for mode, command in [('Version', '--version'), ('Catalog', 'catalog')]:
            self.assertEqual(self.run_guest(mode, 'HomeLabLocal'), [command])
            self.assertFalse(self.probes)
        with patch('sys.stdout', new_callable=io.StringIO):
            self.assertIsNone(self.run_guest('Check', 'HomeLabLocal'))
        self.assertEqual(self.probes[-1], 'compose')

    def test_remote_or_unverified_daemon_never_gets_an_info_request(self):
        for options in [{'uid': 0}, {'kernel': '4.4-Microsoft'}, {'home': '/mnt/c/Users/alex'},
                        {'context': 'desktop-linux'}, {'endpoint': 'tcp://example.invalid:2375'},
                        {'env': {'DOCKER_HOST': 'ssh://example.invalid'}}]:
            with self.subTest(options=options):
                self.assertIn('HomeLab:', self.run_guest('Start', 'Trial', **options))
                self.assertNotIn('info', self.probes)
        for reads in [[PermissionError()], ['bad pid'], ['431', 'proxy\n'], ['431', FileNotFoundError()]]:
            with self.subTest(reads=reads), patch.object(UbuntuPath, 'read_text', side_effect=reads):
                self.assertIn('Start Docker Engine', self.run_guest('Start', 'Trial'))
                self.assertNotIn('info', self.probes)

    def test_missing_limits_or_plugin_block_start(self):
        for options in [{'engine': 'linux x86_64 true false'}, {'engine': 'linux amd64 false true'},
                        {'engine': 'linux aarch64 true true'}, {'compose': '1.29.2'}]:
            with self.subTest(options=options):
                self.assertIn('HomeLab:', self.run_guest('Start', 'Trial', **options))


@unittest.skipUnless(os.name == 'nt', 'Windows PowerShell process handoff')
class WindowsLauncherTests(unittest.TestCase):
    def test_piped_confirmation_reaches_child_unchanged(self):
        # Replace only the guest program with an argv/stdin recorder in a private
        # temporary copy. Never resolve or execute the system WSL binary.
        original = r"$wsl = Join-Path $env:SystemRoot 'System32\wsl.exe'"
        self.assertEqual(SCRIPT.count(original), 1)
        self.assertEqual(SCRIPT.count('& $wsl @options'), 1)
        instrumented = SCRIPT.replace(original, '$wsl = $env:TRIAL_PYTHON').replace(
            '& $wsl @options', '& $wsl -I -B "$PSScriptRoot\\capture.py" @options')
        self.assertNotIn('wsl.exe', instrumented.lower())
        with tempfile.TemporaryDirectory(prefix='kit with spaces ') as directory:
            wrapper = Path(directory) / 'test.ps1'
            wrapper.write_text(instrumented, encoding='utf-8')
            (wrapper.parent / 'capture.py').write_text(
                'import json, sys\nprint(json.dumps([sys.argv[1:], sys.stdin.read()]))\nsys.exit(17)\n',
                encoding='utf-8')
            confirmation = '0123456789abcdef' * 4 + '\n\n'
            for shell in ['powershell.exe', 'pwsh.exe']:
                if shell == 'pwsh.exe' and not shutil.which(shell):
                    continue
                with self.subTest(shell=shell):
                    command = [shell, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned',
                               '-File', str(wrapper), '-Distro', 'Ubuntu-24.04', '-User', 'alex',
                               '-RootName', 'Fresh Test', '-Apps', 'glance,uptime-kuma', '-Resume']
                    result = subprocess.run(command, input=confirmation, capture_output=True, text=True,
                                            env={**os.environ, 'TRIAL_PYTHON': sys.executable}, timeout=30)
                    self.assertEqual(result.returncode, 17, result.stderr)
                    argv, stdin = json.loads(result.stdout)
                    self.assertEqual(stdin, confirmation)
                    self.assertEqual(argv[:5], ['--distribution', 'Ubuntu-24.04', '--user', 'alex', '--cd'])
                    # Windows may give Python an 8.3 TEMP alias while
                    # PowerShell expands the script directory to its long name.
                    # Compare the actual directory and keep all other args exact.
                    self.assertTrue(Path(argv[5]).samefile(wrapper.parent))
                    self.assertEqual(argv[6:11], ['--exec', '/usr/bin/python3', '-I', '-B', '-c'])
                    self.assertEqual(argv[11], PREFLIGHT)
                    self.assertEqual(argv[12:], ['Resume', 'Fresh Test', 'glance,uptime-kuma'])
