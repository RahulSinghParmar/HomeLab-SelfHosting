"""Synthetic custom-image upgrade, restart and independent-root content recovery."""
from __future__ import annotations
import copy
import hashlib
import importlib
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import socket
import sys
import time

from security.custom_images.builder import ROOT, HERE, sha, safe_reason
from homelab import glance
from homelab.config import need
from homelab.privatefs import create_private_directory, read_private
from tools.stateful_security_trial import static_container


def extension_updates_disabled(settings):
    auto = settings.get('extensions.autoUpdate')
    return (auto is False or auto == 'off') and settings.get('extensions.autoCheckUpdates') is False


class Functional:
    def __init__(self, build):
        self.build = build; self.work = build.work
        self.prefix = 'hl-custom-'+build.module+'-'+secrets.token_hex(4)
        self.composes = []; self.helpers = []; self.checks = []; self.details = {}

    def mark(self, name):
        self.build.mark(name)

    def passed(self, name):
        need(name not in self.checks, 'Duplicate acceptance check')
        self.checks.append(name)

    def docker(self, *arguments, **kwargs):
        return self.build.text(['docker', *arguments], **kwargs)

    def compose(self, path, project, *arguments, **kwargs):
        return self.docker('compose', '-p', project, '-f', path, *arguments, **kwargs)

    def save_compose(self, name, specification, project=None):
        if 'code-server' in specification.get('services', {}) and 'ports' not in specification['services']['code-server']:
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
            specification['services']['code-server']['ports'] = [{'target': 8080, 'published': str(port), 'host_ip': '127.0.0.1', 'protocol': 'tcp'}]
        path = self.work/(name+'.compose.json')
        path.write_text(json.dumps(specification), encoding='utf-8')
        project = project or self.prefix+'-'+name
        need(path.resolve().is_relative_to(self.work) and project.startswith(('hl-custom-', 'hl-nextcloud-')), 'Foreign project')
        self.composes.append((path, project))
        return path, project

    def exec(self, container, *arguments, **kwargs):
        return self.docker('exec', container, *arguments, **kwargs)

    def identity(self, compose, service):
        return self.compose(*compose, 'ps', '-aq', service).splitlines()[0]

    def row(self, container):
        return json.loads(self.docker('inspect', container))[0]

    def wait(self, container, timeout=480):
        deadline = time.monotonic()+timeout
        while time.monotonic() < deadline:
            state = self.row(container)['State']
            need(state['Status'] not in ('dead', 'exited'), 'Owned synthetic container exited')
            if state['Status'] == 'running' and (not state.get('Health') or state['Health']['Status'] == 'healthy'): return
            time.sleep(2)
        raise RuntimeError('Owned service readiness deadline')

    def baseline(self):
        image = self.build.images['before']
        name = self.prefix+'-unrelated'
        self.docker('run', '--rm', '-d', '--name', name, '--network', 'none', '--cap-drop', 'ALL', '--memory', '64m',
                    '--pids-limit', '32', '--entrypoint', '/bin/sleep', image, 'infinity')
        self.helpers.append(name)
        return self.reference_state(name)

    def reference_state(self, name):
        row = self.row(name)
        return {'id': row['Id'], 'image': row['Image'], 'started': row['State']['StartedAt'],
                'status': row['State']['Status'], 'restarts': row['RestartCount']}

    def cleanup(self):
        # The engine guard permits no preexisting containers. Names/Compose files
        # here were created by this invocation only; there is no global prune.
        for name in reversed(self.helpers):
            need(name.startswith(self.prefix), 'Foreign helper cleanup refused')
            self.docker('rm', '-f', name, check=False)
        for path, project in reversed(self.composes):
            need(path.resolve().is_relative_to(self.work) and project.startswith(('hl-custom-', 'hl-nextcloud-')), 'Foreign cleanup refused')
            self.compose(path, project, 'down', '--volumes', '--remove-orphans', timeout=180, check=False)
        need(not self.docker('ps', '-aq'), 'Owned test containers remain after cleanup')
        self.passed('owned-test-resources-cleaned')

    def helper(self, compose, image, script, *, mounts=()):
        container = self.identity(compose, 'code-server')
        command = ['run', '--rm', '--user', '0:0', '--volumes-from', container, '--network', 'none']
        for source, target, readonly in mounts:
            need(Path(source).resolve().is_relative_to(self.work), 'Helper bind outside synthetic root')
            command += ['--mount', f'type=bind,source={source},target={target}'+(',readonly' if readonly else '')]
        return self.docker(*command, '--entrypoint', '/bin/sh', image, '-ec', script, timeout=240)

    def code_spec(self, phase):
        image = self.build.images[phase]; version = self.build.policy['code-server'][phase]['version']
        mounts = [{'type': 'volume', 'source': name, 'target': target} for name, target in
                  (('config', '/home/coder/.config'), ('local', '/home/coder/.local'),
                   ('secure', '/home/coder/.secure'), ('workspace', '/home/coder/project'))]
        return {'services': {'code-server': {'image': image, 'pull_policy': 'never', 'user': '1000:1000',
                'init': True, 'security_opt': ['no-new-privileges:true'], 'cap_drop': ['ALL'],
                'mem_limit': '2g', 'cpus': 2, 'pids_limit': 512, 'volumes': mounts,
                'environment': {'CODE_SERVER_EXPECTED_VERSION': version},
                'command': ['--config', '/home/coder/.config/code-server/config.yaml', '/home/coder/project'],
                'tmpfs': ['/tmp:rw,nosuid,size=256m,mode=1777'], 'networks': ['editor'],
                'healthcheck': {'test': ['CMD', 'curl', '--fail', '--silent', 'http://127.0.0.1:8080/healthz'],
                                'interval': '5s', 'timeout': '5s', 'retries': 24, 'start_period': '30s'}}},
                'volumes': {name: {} for name in ('config', 'local', 'secure', 'workspace')},
                'networks': {'editor': {'internal': False}}}

    def initialize_code(self, compose, phase, label):
        self.compose(*compose, 'create')
        seed = self.work/(label+'-seed'); seed.mkdir(mode=0o700)
        password = secrets.token_urlsafe(32)
        (seed/'config.yaml').write_text('bind-addr: 0.0.0.0:8080\nauth: password\npassword: '+password+'\ncert: false\n')
        (seed/'main.c').write_text('// HOMELAB_ISOLATED_COMPILER_FIXTURE\n#include <stdio.h>\nint main(void){ puts("42"); return 0; }\n')
        (seed/'main.go').write_text('package main\nimport "fmt"\nfunc main(){fmt.Println(42)}\n')
        (seed/'marker.txt').write_text('Synthetic identity/state marker; not a real credential\n')
        settings_seed = ''
        if phase == 'before':
            settings = json.loads((ROOT/'modules/code-server/image/settings.json').read_bytes())
            settings.update({'extensions.autoUpdate': 'off', 'extensions.autoCheckUpdates': False})
            (seed/'settings.json').write_text(json.dumps(settings))
            settings_seed = ('mkdir -p /home/coder/.local/share/code-server/User; '
                             'cp /seed/settings.json /home/coder/.local/share/code-server/User/settings.json; ')
        self.helper(compose, self.build.images[phase],
                    'mkdir -p /home/coder/.config/code-server /home/coder/.local /home/coder/.secure /home/coder/project; '
                    'cp /seed/config.yaml /home/coder/.config/code-server/config.yaml; '
                    'cp /seed/main.c /home/coder/project/main.c; cp /seed/main.go /home/coder/project/main.go; '
                    'cp /seed/marker.txt /home/coder/.secure/marker.txt; '
                    'cp /seed/marker.txt /home/coder/.local/marker.txt; '
                    +settings_seed+
                    'chown -R 1000:1000 /home/coder/.config /home/coder/.local /home/coder/.secure /home/coder/project; '
                    'chmod 0700 /home/coder/.secure; '
                    'chmod 0600 /home/coder/.config/code-server/config.yaml', mounts=[(seed, '/seed', True)])
        self.compose(*compose, 'up', '-d', '--no-build'); self.wait(self.identity(compose, 'code-server'))
        return password

    def code_content(self, compose, phase, *, compile_name=None):
        container = self.identity(compose, 'code-server')
        observed = re.search(r'(?m)^(\d+\.\d+\.\d+)\b', self.exec(container, 'code-server', '--version'))
        need(observed is not None, 'Actual IDE version line missing')
        version = observed[1]
        selected = self.build.policy['code-server'][phase]
        need(version == selected['version'], 'Actual IDE version mismatch')
        node = self.exec(container, 'node', '--version')
        need(node == 'v'+selected['node']['version'], 'Actual Node version mismatch')
        self.details.setdefault('observed_versions', {})[phase] = {'code_server': version, 'node': node}
        go = re.fullmatch(r'go version go([0-9.]+) linux/amd64', self.exec(container, 'go', 'version'))
        github = re.match(r'gh version ([0-9.]+)\b', self.exec(container, 'gh', '--version'))
        need(go is not None and github is not None, 'Developer tool version output missing')
        tools = {'go': go[1], 'github_cli': github[1]}
        wanted = selected['developer_tool_versions'] if phase == 'before' else {key: selected[key]['version'] for key in ('go','github_cli')}
        need(tools == wanted, 'Actual Go or GitHub CLI version differs from reviewed input')
        self.details.setdefault('observed_developer_tool_versions', {})[phase] = tools
        self.exec(container, 'gh', 'help', 'repo', 'create')
        extensions = sorted(line for line in self.exec(container, 'code-server', '--extensions-dir',
                            '/home/coder/.local/share/code-server/extensions', '--list-extensions', '--show-versions').splitlines() if '@' in line)
        expected = {row['id']+'@'+row['version'] for row in self.build.policy['code-server']['extensions']}
        if not expected <= set(extensions):
            print(json.dumps({'missing_declared_extensions': sorted(expected-set(extensions))}), flush=True)
        need(expected <= set(extensions), 'Declared extension functionality missing')
        settings = json.loads(self.exec(container, 'cat', '/home/coder/.local/share/code-server/User/settings.json'))
        if not extension_updates_disabled(settings):
            observed = {key: settings.get(key) if type(settings.get(key)) in (bool, type(None)) or settings.get(key) in ('on','off') else 'unexpected-type'
                        for key in ('extensions.autoUpdate', 'extensions.autoCheckUpdates')}
            print(json.dumps({'extension_update_settings': observed}), flush=True)
        need(extension_updates_disabled(settings),
             'Extension updates must remain explicit and controlled')
        if compile_name:
            self.exec(container, 'gcc', '-O2', '/home/coder/project/main.c', '-o', '/home/coder/project/'+compile_name)
            need(self.exec(container, '/home/coder/project/'+compile_name) == '42', 'Server-side compiled output mismatch')
            self.exec(container, 'env', 'GOTOOLCHAIN=local', 'GOPROXY=off', 'GOSUMDB=off', 'GOCACHE=/tmp/go-build',
                      'go', 'build', '-trimpath', '-o', '/home/coder/project/'+compile_name+'-go', '/home/coder/project/main.go', timeout=360)
            need(self.exec(container, '/home/coder/project/'+compile_name+'-go') == '42', 'Go compiled output mismatch')
        paths = ['/home/coder/project/main.c', '/home/coder/project/main.go', '/home/coder/project/baseline-artifact',
                 '/home/coder/project/baseline-artifact-go',
                 '/home/coder/.config/code-server/config.yaml', '/home/coder/.secure/marker.txt', '/home/coder/.local/marker.txt',
                 '/home/coder/.local/share/code-server/User/settings.json']
        values = self.exec(container, 'sha256sum', *paths).splitlines()
        return {'hashes': [line.split()[0] for line in values], 'extensions': extensions}

    def browser(self, compose, password):
        if not hasattr(self, 'browser_root'):
            self.browser_root = self.work/'browser'; self.browser_root.mkdir()
            for name in ('package.json', 'package-lock.json'):
                (self.browser_root/name).write_bytes((ROOT/'modules/affine/browser'/name).read_bytes())
            (self.browser_root/'editor.mjs').write_bytes((HERE/'editor_browser.mjs').read_bytes())
            self.browser_image = json.loads((ROOT/'modules/affine/browser.json').read_bytes())['image']
            self.docker('run', '--rm', '--mount', f'type=bind,source={self.browser_root},target=/validation',
                        '-w', '/validation', self.browser_image, 'npm', 'ci', '--ignore-scripts', '--no-audit', '--no-fund', timeout=300)
        selected = json.loads(compose[0].read_bytes())['services']['code-server']['ports'][0]
        origin = 'http://127.0.0.1:'+selected['published']
        evidence = self.work/'browser-evidence'; evidence.mkdir(exist_ok=True)
        result = self.build.run(['docker', 'run', '--rm', '-i', '--network', 'host',
                    '--mount', f'type=bind,source={self.browser_root},target=/validation,readonly',
                    '--mount', f'type=bind,source={evidence},target=/evidence',
                    '-w', '/validation', self.browser_image, 'node', '/validation/editor.mjs'],
                    timeout=240, data=json.dumps({'password': password, 'origin': origin}).encode(), check=False)
        lines = result.stdout.decode().splitlines()
        value = json.loads(next(line for line in reversed(lines) if line.startswith('{')))
        if result.returncode:
            print(json.dumps({'browser_stage': value.get('stage'), 'state': value.get('state'), 'error_class': value.get('error_class')}), flush=True)
            raise RuntimeError('Synthetic editor browser acceptance failed')
        need(value['synthetic_source_rendered'] and value['logout_protected'], 'Browser acceptance incomplete')
        return value

    def code_backup(self, compose, phase, name):
        self.compose(*compose, 'stop', 'code-server')
        folder = self.work/name; folder.mkdir(mode=0o700)
        self.helper(compose, self.build.images[phase],
                    'tar -C /home/coder -cf /backup/state.tar .config .local .secure project', mounts=[(folder, '/backup', False)])
        need((folder/'state.tar').stat().st_size > 1024, 'Empty state backup')
        self.compose(*compose, 'start', 'code-server'); self.wait(self.identity(compose, 'code-server'))
        return folder

    def code_restore(self, phase, backup, label):
        compose = self.save_compose(label, self.code_spec(phase)); self.compose(*compose, 'create')
        self.helper(compose, self.build.images[phase], 'tar -C /home/coder -xf /backup/state.tar', mounts=[(backup, '/backup', True)])
        self.compose(*compose, 'up', '-d', '--no-build'); self.wait(self.identity(compose, 'code-server'))
        return compose

    def code(self):
        need(self.build.image_hygiene['after']['baked_access_configuration_present'] is False,
             'Candidate access configuration was baked into the image')
        self.passed('candidate-access-configuration-not-baked')
        need(self.build.image_hygiene['after']['unused_privileged_uid_helper_and_passwordless_sudo_configuration_absent'] is True,
             'Candidate unused privileged UID helper remains')
        self.passed('candidate-unused-privileged-uid-helper-absent')
        self.mark('baseline-actual-editor-and-content')
        original = self.code_spec('before'); source = self.save_compose('source', original)
        password = self.initialize_code(source, 'before', 'source')
        content = self.code_content(source, 'before', compile_name='baseline-artifact')
        browser = self.browser(source, password)
        content = self.code_content(source, 'before')
        self.passed('baseline-nonempty-content-and-compiler'); self.passed('baseline-authenticated-rendered-editor')
        self.mark('baseline-consistent-backup')
        backup = self.code_backup(source, 'before', 'pre-upgrade-backup')
        self.passed('application-consistent-pre-upgrade-backup')
        before = self.row(self.identity(source, 'code-server'))
        upgraded = copy.deepcopy(original)
        upgraded['services']['code-server']['image'] = self.build.images['after']
        upgraded['services']['code-server']['environment']['CODE_SERVER_EXPECTED_VERSION'] = self.build.policy['code-server']['after']['version']
        candidate = self.save_compose('candidate', upgraded, source[1])
        self.mark('upgrade-existing-state')
        self.compose(*candidate, 'up', '-d', '--no-build', '--force-recreate'); self.wait(self.identity(candidate, 'code-server'))
        after = self.row(self.identity(candidate, 'code-server'))
        need(static_container(before) == static_container(after), 'Runtime permissions, limits or storage changed')
        need(self.code_content(candidate, 'after') == content, 'Original editor state changed on upgrade')
        self.code_content(candidate, 'after', compile_name='candidate-artifact'); self.browser(candidate, password)
        self.passed('different-application-and-node-version'); self.passed('upgraded-original-content-and-compiler')
        self.passed('runtime-permissions-storage-limits-preserved'); self.passed('upgraded-authenticated-editor')
        self.passed('upgraded-go-compiler-and-github-cli')
        self.compose(*candidate, 'restart'); self.wait(self.identity(candidate, 'code-server'))
        need(self.code_content(candidate, 'after') == content, 'Upgraded restart lost original content')
        self.passed('upgraded-restart-persistence')
        self.mark('fresh-root-old-version-recovery')
        self.compose(*candidate, 'stop'); self.passed('controlled-candidate-outage')
        recovered = self.code_restore('before', backup, 'old-recovered')
        need(self.code_content(recovered, 'before') == content, 'Old-version recovery lost original content')
        self.browser(recovered, password); self.passed('fresh-root-old-version-content-recovery')
        self.compose(*recovered, 'restart'); self.wait(self.identity(recovered, 'code-server'))
        need(self.code_content(recovered, 'before') == content, 'Old recovery restart lost content')
        self.passed('old-recovery-restart-persistence')
        self.mark('fresh-candidate-install-and-independent-recovery')
        fresh = self.save_compose('fresh', self.code_spec('after')); fresh_password = self.initialize_code(fresh, 'after', 'fresh')
        self.code_content(fresh, 'after', compile_name='baseline-artifact'); self.browser(fresh, fresh_password)
        fresh_content = self.code_content(fresh, 'after')
        self.passed('current-candidate-fresh-install')
        fresh_backup = self.code_backup(fresh, 'after', 'candidate-backup'); self.passed('current-candidate-consistent-backup')
        current = self.code_restore('after', fresh_backup, 'candidate-recovered')
        need(self.code_content(current, 'after') == fresh_content, 'Candidate independent recovery lost content')
        self.browser(current, fresh_password); self.passed('current-candidate-independent-content-recovery')
        self.compose(*current, 'restart'); self.wait(self.identity(current, 'code-server'))
        need(self.code_content(current, 'after') == fresh_content, 'Candidate recovery restart lost content')
        self.passed('current-candidate-recovered-restart-persistence')
        self.details.update(compiler_output_sha256=sha(b'42\n'), declared_extensions=len(self.build.policy['code-server']['extensions']),
                            persistent_scopes=['config', 'local', 'secure', 'workspace'], browser=browser,
                            baseline_fixture_disables_extension_auto_updates=True, candidate_fresh_default_disables_extension_auto_updates=True)

    def nc_controller(self, phase):
        alias = 'custom_nextcloud_'+phase
        specification = importlib.util.spec_from_file_location(alias, ROOT/'homelab/__init__.py', submodule_search_locations=[str(ROOT/'homelab')])
        package = importlib.util.module_from_spec(specification); sys.modules[alias] = package; specification.loader.exec_module(package)
        controller = importlib.import_module(alias+'.nextcloud')
        refs = json.loads((ROOT/'modules/nextcloud/images.json').read_bytes()); refs['app'] = self.build.images[phase]
        controller.images = lambda: dict(refs)
        return controller

    def nc_plan(self, controller, label, backup=None):
        parent = self.work/label; create_private_directory(parent)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
        plan = controller.make_plan(parent/'nextcloud', port, glance.local_runtime(), backup)
        self.composes.append((Path(plan['root'])/'compose.json', controller.project(plan)))
        return plan

    def nc_action(self, controller, plan, action):
        return controller.operate(plan, action, plan['plan_id'])

    def nc_fixture(self, controller, plan, compose=None):
        selected = compose or (Path(plan['root'])/'compose.json', controller.project(plan))
        app = self.identity(selected, 'app')
        phase = 'after' if compose or plan['images']['app'] == self.build.images.get('after') else 'before'
        status = json.loads(self.docker('exec', '--user', '33:33', app, 'php', 'occ', 'status', '--output=json'))
        need(status['versionstring'] == self.build.policy['nextcloud'][phase]['version'] and not status['maintenance'],
             'Actual Nextcloud version/status mismatch')
        self.details.setdefault('observed_versions', {})[phase] = status['versionstring']
        return controller.fixture_evidence(plan, read_private(Path(plan['root'])/'credentials.json'))

    def smb(self, plan, app):
        network = self.nc_before.project(plan)+'_backend'
        if not hasattr(self, 'samba'):
            context = self.work/'smb-context'; context.mkdir()
            (context/'Dockerfile').write_bytes((HERE/'samba-fixture.Dockerfile').read_bytes())
            iid = self.work/'smb.iid'
            self.build.run(['docker', 'build', '--build-arg', 'NEXTCLOUD_BASE='+self.build.policy['nextcloud']['before']['base'],
                            '--iidfile', iid, context], timeout=900)
            self.samba = self.prefix+'-smb'; self.helpers.append(self.samba)
            self.docker('run', '--rm', '-d', '--name', self.samba, '--network', network, '--network-alias', 'smb-fixture', iid.read_text().strip())
        else:
            self.docker('network', 'connect', '--alias', 'smb-fixture', network, self.samba, check=False)
        deadline = time.monotonic()+60
        while time.monotonic() < deadline:
            result = self.build.run(['docker', 'exec', app, 'smbclient', '//smb-fixture/synthetic', '-N', '-m', 'SMB3',
                                     '-c', 'get marker.txt /tmp/homelab-smb-marker'], check=False)
            if result.returncode == 0: break
            time.sleep(2)
        need(result.returncode == 0, 'Actual SMB client transfer failed')
        checksum = self.exec(app, 'sha256sum', '/tmp/homelab-smb-marker').split()[0]
        need(checksum == sha(b'HomeLab isolated SMB transfer fixture v1\n'), 'SMB download bytes changed')
        return checksum

    def nc(self):
        self.nc_before = self.nc_controller('before'); current = self.nc_controller('after')
        for key, image in json.loads((ROOT/'modules/nextcloud/images.json').read_bytes()).items():
            if key != 'app': self.docker('pull', '--platform', 'linux/amd64', image, timeout=480)
        source = self.nc_plan(self.nc_before, 'source'); self.mark('baseline-webdav-and-smb')
        self.nc_action(self.nc_before, source, 'up'); exercised = self.nc_before.exercise(source, source['plan_id'])
        fixture = self.nc_fixture(self.nc_before, source)
        source_compose = (Path(source['root'])/'compose.json', self.nc_before.project(source))
        before = self.row(self.identity(source_compose, 'app'))
        smb_hash = self.smb(source, before['Id'])
        self.passed('baseline-nonempty-webdav-and-cron'); self.passed('baseline-smb-transfer')
        backup = self.work/'pre-upgrade-backup'; self.mark('baseline-consistent-backup')
        self.nc_before.backup(source, backup, source['plan_id']); self.nc_before.verify_backup(backup)
        self.passed('application-consistent-pre-upgrade-backup'); self.nc_action(self.nc_before, source, 'stop')
        original = json.loads(source_compose[0].read_bytes()); candidate_spec = copy.deepcopy(original)
        for service in ('app', 'cron'): candidate_spec['services'][service]['image'] = self.build.images['after']
        candidate = self.save_compose('candidate', candidate_spec, source_compose[1]); self.mark('upgrade-existing-webdav-state')
        self.compose(*candidate, 'up', '-d', '--no-build', timeout=480)
        app = self.identity(candidate, 'app'); self.wait(app)
        deadline = time.monotonic()+480
        while time.monotonic() < deadline:
            try:
                need(self.nc_fixture(self.nc_before, source, candidate) == fixture, 'Upgraded original bytes changed'); break
            except Exception:
                if time.monotonic()+3 >= deadline: raise
                time.sleep(3)
        need(static_container(before) == static_container(self.row(app)), 'Nextcloud runtime permissions/storage changed')
        need(self.smb(source, app) == smb_hash, 'Upgraded SMB behavior changed')
        self.compose(*candidate, 'stop', 'cron')
        try: self.docker('exec', '--user', '33:33', app, 'php', 'cron.php', timeout=180)
        finally: self.compose(*candidate, 'start', 'cron')
        self.passed('different-application-binary-version'); self.passed('upgraded-webdav-cron-and-smb')
        self.passed('runtime-permissions-storage-limits-preserved')
        self.compose(*candidate, 'restart'); self.wait(app)
        need(self.nc_fixture(self.nc_before, source, candidate) == fixture, 'Upgraded restart lost WebDAV content')
        self.passed('upgraded-restart-persistence'); self.compose(*candidate, 'stop'); self.passed('controlled-candidate-outage')
        self.mark('fresh-root-old-version-recovery')
        recovered = self.nc_plan(self.nc_before, 'old-recovered', backup); self.nc_action(self.nc_before, recovered, 'up')
        need(self.nc_fixture(self.nc_before, recovered) == fixture, 'Old-version recovery content mismatch')
        self.passed('fresh-root-old-version-content-recovery')
        self.nc_action(self.nc_before, recovered, 'stop'); self.nc_action(self.nc_before, recovered, 'up')
        need(self.nc_fixture(self.nc_before, recovered) == fixture, 'Old-version recovery restart mismatch')
        self.passed('old-recovery-restart-persistence')
        self.mark('fresh-candidate-backup-and-recovery')
        fresh = self.nc_plan(current, 'fresh'); self.nc_action(current, fresh, 'up'); current.exercise(fresh, fresh['plan_id'])
        fresh_fixture = self.nc_fixture(current, fresh); self.passed('current-candidate-fresh-install')
        fresh_backup = self.work/'candidate-backup'; current.backup(fresh, fresh_backup, fresh['plan_id']); current.verify_backup(fresh_backup)
        self.passed('current-candidate-consistent-backup')
        restored = self.nc_plan(current, 'candidate-recovered', fresh_backup); self.nc_action(current, restored, 'up')
        need(self.nc_fixture(current, restored) == fresh_fixture, 'Candidate independent restore failed')
        self.passed('current-candidate-independent-content-recovery')
        self.nc_action(current, restored, 'stop'); self.nc_action(current, restored, 'up')
        need(self.nc_fixture(current, restored) == fresh_fixture, 'Candidate recovered restart failed')
        self.passed('current-candidate-recovered-restart-persistence')
        self.details.update(fixture_sha256=fixture['sha256'], smb_transfer_sha256=smb_hash,
                            backup_method='application-quiesced-postgres-and-authoritative-files',
                            baseline_background_job_run=exercised['background_job_run'], smb_php_extension_claimed=False,
                            supporting_images={key: value for key, value in source['images'].items() if key != 'app'},
                            live_database_compatibility_tested=False)

    def run(self):
        started = self.baseline()
        failed = False
        try:
            if self.build.module == 'code-server': self.code()
            else: self.nc()
            need(self.reference_state(self.prefix+'-unrelated') == started, 'Unrelated reference container changed')
            self.passed('unrelated-container-unchanged')
            return self.checks, self.details
        except Exception as error:
            failed = True
            diagnostic = []
            for path, project in self.composes:
                if not path.exists(): continue
                try:
                    for container in self.compose(path, project, 'ps', '-aq', check=False).split():
                        row = self.row(container)
                        diagnostic.append({'role': row['Config']['Labels'].get('com.docker.compose.service'),
                                           'image': row['Config']['Image'], 'status': row['State']['Status'],
                                           'exit_code': row['State']['ExitCode'], 'health': row['State'].get('Health', {}).get('Status')})
                except Exception: pass
            self.build.failure_diagnostics = diagnostic
            print(json.dumps({'module': self.build.module, 'reason': safe_reason(error), 'synthetic_service_states': diagnostic}), flush=True)
            raise
        finally:
            try: self.cleanup()
            except Exception as error:
                if not failed: raise
                print(json.dumps({'module': self.build.module, 'cleanup_error': safe_reason(error)}), flush=True)

    def baseline_probe(self):
        """Fresh-install diagnostics only; never accepted as upgrade/recovery proof."""
        self.baseline()
        try:
            if self.build.module == 'code-server':
                self.mark('probe-baseline-editor')
                source = self.save_compose('probe-source', self.code_spec('before'))
                password = self.initialize_code(source, 'before', 'probe')
                self.code_content(source, 'before', compile_name='baseline-artifact')
                self.browser(source, password)
                self.code_content(source, 'before')
            else:
                self.mark('probe-baseline-nextcloud')
                self.nc_before = self.nc_controller('before')
                for key, image in json.loads((ROOT/'modules/nextcloud/images.json').read_bytes()).items():
                    if key != 'app': self.docker('pull', '--platform', 'linux/amd64', image, timeout=480)
                plan = self.nc_plan(self.nc_before, 'probe-source')
                self.nc_action(self.nc_before, plan, 'up')
                self.nc_before.exercise(plan, plan['plan_id'])
                self.nc_fixture(self.nc_before, plan)
                compose = (Path(plan['root'])/'compose.json', self.nc_before.project(plan))
                self.smb(plan, self.identity(compose, 'app'))
        finally:
            self.cleanup()
