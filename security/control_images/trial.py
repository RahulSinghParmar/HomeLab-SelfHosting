"""Scan and rehearse isolated control, monitoring, chat and utility upgrades."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sys
import tarfile
import time
import traceback
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from homelab import glance, matrix
from homelab.config import ConfigError, need
from homelab.docker_updates import _repository
from homelab.io import write_private
from security.custom_images.builder import Build
from security.personal_data.policy import image_digest
from security.personal_data.runtime import Runtime, load_controller
from tools.stateful_security_trial import handoff, static_container, compose_literal

HERE = Path(__file__).resolve().parent
PROFILES = {
    'beszel': ('beszel/image.json', {'hub': 'hub', 'agent': 'agent'}),
    'kuma': ('uptime-kuma/image.json', {'kuma': 'image'}),
    'matrix': ('matrix/images.json', {'synapse': 'synapse', 'element': 'element', 'database': 'database'}),
    'portainer': ('portainer/images.json', {'portainer': 'portainer_image', 'engine': 'engine_image'}),
    'stirling': ('stirling-pdf/image.json', {'stirling': 'image'}),
}


def read_policy():
    profiles = json.loads((HERE / 'policy.json').read_bytes())['profiles']
    need(set(profiles) == set(PROFILES), 'Incomplete Batch 3 profile policy')
    for name, (filename, fields) in PROFILES.items():
        profile = profiles[name]
        raw = (ROOT / 'modules' / filename).read_bytes().replace(b'\r\n', b'\n')
        manifest = json.loads(raw)
        before = {role: manifest[key]['image'] if name == 'matrix' else manifest[key]
                  for role, key in fields.items()}
        need(profile['manifest'] == filename and profile['manifest_sha256'] == hashlib.sha256(raw).hexdigest()
             and profile['before'] == before and set(profile['after']) == set(before), 'Module pin drift')
        for role, source in before.items():
            target = profile['after'][role]
            image_digest(target)
            need(_repository(source) == _repository(target), 'Publisher substitution refused')
        if name == 'matrix':
            selected = matrix.validate_images(profile['matrix_images'])
            need(all(selected[role]['image'] == profile['after'][role] for role in fields)
                 and selected['database']['version'].startswith('15.'), 'Matrix must preserve PostgreSQL 15')
    return profiles


def free_port():
    with socket.socket() as server:
        server.bind(('127.0.0.1', 0))
        return server.getsockname()[1]


def eventually(check, seconds=160):
    deadline = time.monotonic() + seconds
    while True:
        try:
            return check()
        except (ValueError, OSError) as error:
            if time.monotonic() >= deadline:
                raise ConfigError('Isolated application evidence deadline') from error
            time.sleep(2)


class ControlRuntime(Runtime):
    def __init__(self, args, selected):
        Build.__init__(self, 'nextcloud', args.work_root, args.controller_sha)
        self.profile = self.module = args.profile
        self.selected = selected
        self.actual = {phase: dict(selected[phase]) for phase in ('before', 'after')}
        self.composes = []
        self.projects = set()
        self.image_inputs = {}
        self.custom_builds = {}
        self.scan_keys = []
        for reference in dict.fromkeys(ref for phase in self.actual.values() for ref in phase.values()):
            self.mark('pull-reviewed-publisher-image')
            self.pull(reference)
        if self.profile == 'kuma':
            self.build_kuma()
        os.environ.clear()
        os.environ.update(self.env)
        os.umask(0o077)
        self.runtime = glance.local_runtime()
        need(self.runtime['context'] == 'default' and self.runtime['endpoint'] == 'unix:///var/run/docker.sock',
             'Unexpected local trial runtime')

    def build_kuma(self):
        self.mark('build-kuma-signed-os-refresh')
        base = self.selected['after']['kuma']
        info = json.loads(self.text(['docker', 'image', 'inspect', base]))[0]
        user = info['Config']['User'] or '0'
        need(re.fullmatch(r'[A-Za-z0-9_.:-]+', user) is not None, 'Unsupported publisher runtime user')
        directory = self.work / 'kuma-context'
        directory.mkdir()
        files, arguments, identity = kuma_context(base, user)
        shutil.copyfile(HERE / 'kuma-os.Dockerfile', directory / 'Dockerfile')
        shutil.copyfile(HERE.parent / 'custom_images/freeze-debian-sources.sh', directory / 'freeze-debian-sources.sh')
        destination = self.work / 'kuma.iid'
        command = ['docker', 'build', '--platform', 'linux/amd64', '--pull=false', '--iidfile', destination]
        for key, value in arguments.items():
            command.extend(('--build-arg', key + '=' + value))
        output = self.run(command + [directory], timeout=1800, check=False)
        if output.returncode:
            snippets = [line[:260] for line in output.stderr.decode(errors='replace').splitlines()
                        if line.startswith(('ERROR:', 'E: '))]
            print(json.dumps({'stage': self.stage, 'public_build_errors': snippets[-3:]}), flush=True)
            raise ConfigError('Signed Kuma OS build failed')
        image = destination.read_text().strip()
        need(re.fullmatch(r'sha256:[a-f0-9]{64}', image), 'Kuma build has no actual image ID')
        self.actual['after']['kuma'] = image
        self.custom_builds['kuma'] = {'context': {'files': files, 'sha256': identity}, 'build_args': arguments,
                                     'publisher_base_image_id': info['Id'], 'publisher_runtime_user': info['Config']['User']}

    def controller_for(self, phase):
        name = self.profile
        images = self.actual[phase]
        module = load_controller(name, 'batch3_' + phase, images)
        source = module.load_json
        filename, fields = PROFILES[name]
        manifest = ROOT / 'modules' / filename

        def load_selected(path, *args, **kwargs):
            value = source(path, *args, **kwargs)
            if Path(path) == manifest:
                return {**value, **{field: images[role] for role, field in fields.items()}}
            return value

        module.load_json = load_selected
        return module

    def bind_images(self, pair, expected=None, original=None):
        config = json.loads(pair[0].read_bytes())
        rows = self.rows(pair)
        need(set(rows) == set(config['services']), 'Incomplete owned service set')
        for role, service in config['services'].items():
            row = rows[role]
            iid = self.text(['docker', 'image', 'inspect', '--format', '{{.Id}}', service['image']])
            need(row['Image'] == iid and row['Config']['Image'] == service['image']
                 and all(row['Config']['Labels'].get(key) == value for key, value in service.get('labels', {}).items()),
                 'Owned image or labels changed')
            if expected is None:
                continue
            need(static_container(row) == expected[role], 'Candidate permissions, resources or mounts changed')
            before_user = original[role]['Config']['User'] or '0'
            candidate_user = row['Config']['User'] or '0'
            need(candidate_user == before_user, 'Effective runtime user changed')
            need(all(key + '=' + str(value).replace('$$', '$') in row['Config']['Env']
                     for key, value in service.get('environment', {}).items()), 'Explicit environment drift')
            for key, field in (('command', 'Cmd'), ('entrypoint', 'Entrypoint')):
                if key in service:
                    need(row['Config'][field] == compose_literal(service[key]), 'Explicit command drift')
        return rows

    def candidate(self, pair, mapping):
        original = json.loads(pair[0].read_bytes())
        need(set(mapping) == set(original['services']), 'Incomplete candidate role map')
        replacements = {role: self.selected['after'][image] for role, image in mapping.items()}
        config = handoff(original, replacements)
        for role, key in mapping.items():
            config['services'][role]['image'] = self.actual['after'][key]
        target = self.work / 'candidate.compose.json'
        target.write_text(json.dumps(config), encoding='utf-8')
        self.register(target, pair[1])
        return target, pair[1]

    def failure_diagnostics(self):
        classes = {
            'permission-denied': b'permission denied',
            'read-only-file-system': b'read-only file system',
            'address-in-use': b'address already in use',
            'database-error': b'jdbc',
            'database-locked': b'database may be already in use',
            'application-started': b'started stirlingpdfapplication',
            'java-out-of-memory': b'outofmemoryerror',
            'sqlite-cannot-open': b'unable to open database',
            'sqlite-readonly': b'readonly database',
            'sqlite-lock': b'database is locked',
            'sqlite-io': b'disk i/o error',
            'sqlite-missing-table': b'no such table',
            'migration-error': b'migration',
            'startup-panic': b'panic:',
            'missing-file': b'no such file or directory',
            'launcher-settings-read-denied': b'cannot open /configs/settings.yml',
        }
        restore_files = {'hub': ('/beszel_data/data.db', '/beszel_data/id_ed25519'),
                         'stirling': ('/configs/settings.yml', '/customFiles/blueprint-marker.txt')}
        for pair in reversed(self.composes):
            if not pair[0].exists():
                continue
            rows = self.rows(pair)
            if not rows:
                continue
            for role, row in rows.items():
                result = self.run(['docker', 'logs', '--tail', '120', row['Id']], check=False, timeout=12)
                data = (result.stdout + result.stderr).lower()
                status = row['State']
                print(json.dumps({'owned_service': role, 'status': status['Status'],
                                  'health': status.get('Health', {}).get('Status'),
                                  'exit': status['ExitCode'], 'oom': status['OOMKilled'],
                                  'observed': [name for name, pattern in classes.items() if pattern in data]}),
                      flush=True)
                for index, filename in enumerate(restore_files.get(role, ())):
                    archive = self.run(['docker', 'cp', row['Id'] + ':' + filename, '-'],
                                       check=False, timeout=12)
                    if archive.returncode == 0 and len(archive.stdout) < 8_000_000:
                        with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as opened:
                            member = opened.next()
                            print(json.dumps({'owned_service': role, 'synthetic_file_index': index,
                                              'present': member is not None, 'uid': member.uid,
                                              'gid': member.gid, 'mode': oct(member.mode)}), flush=True)
                    else:
                        print(json.dumps({'owned_service': role, 'synthetic_file_index': index,
                                          'present': False}), flush=True)
            break


def run(args, runtime):
    if args.profile == 'matrix':
        from security.control_images.matrix_profile import exercise
    else:
        from security.control_images.stateful import exercise
    try:
        checks, details = exercise(runtime)
    except Exception:
        try:
            runtime.failure_diagnostics()
        except Exception:
            print(json.dumps({'owned_service_diagnostics_available': False}), flush=True)
        raise
    finally:
        runtime.cleanup()
        need(not runtime.text(['docker', 'ps', '-aq']), 'Disposable engine still contains containers')
    if not args.functional_only:
        runtime.initialize_scans()
        runtime.prepare_scanner()
        for key in runtime.scan_keys:
            runtime.scan(key)
            write_private(args.output.with_name(f'{args.profile}-{key}-sbom.json'), runtime.sboms[key])
    else:
        runtime.initialize_scans()
    proof = {
        'kind': 'control-image-functional-diagnostic' if args.functional_only else 'control-image-security-proof',
        'controller_commit': args.controller_sha, 'profile': args.profile, 'platform': 'linux/amd64',
        'checks': checks + ['owned-containers-volumes-networks-removed'], 'details': details,
        'policy_input': runtime.selected, 'image_inputs': runtime.image_inputs, 'contexts': runtime.contexts,
        'scans': runtime.scans, 'frozen_databases': getattr(runtime, 'database', {}),
        'production_data_used': False, 'live_services_changed': False, 'module_defaults_changed': False,
        'stable_production_approval': False, 'licenses_legally_cleared': False,
    }
    write_private(args.output, proof)
    print(json.dumps({'profile': args.profile, 'checks': proof['checks']}), flush=True)


def kuma_context(base, user):
    sources = {'Dockerfile': HERE / 'kuma-os.Dockerfile',
               'freeze-debian-sources.sh': HERE.parent / 'custom_images/freeze-debian-sources.sh'}
    files = {name: hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
             for name, path in sources.items()}
    arguments = {'BASE_IMAGE': base, 'RUNTIME_USER': user, 'DEBIAN_SNAPSHOT': '20261211T000000Z'}
    identity = hashlib.sha256(json.dumps({'files': files, 'build_args': arguments}, sort_keys=True).encode()).hexdigest()
    return files, arguments, identity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=PROFILES, required=True)
    parser.add_argument('--controller-sha', required=True)
    parser.add_argument('--work-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--functional-only', action='store_true')
    args = parser.parse_args()
    runtime = ControlRuntime.__new__(ControlRuntime)
    try:
        ControlRuntime.__init__(runtime, args, read_policy()[args.profile])
        run(args, runtime)
    except Exception as error:
        frames = traceback.extract_tb(error.__traceback__)
        chain = []
        while error is not None and len(chain) < 4:
            item = {'class': type(error).__name__}
            if isinstance(error, HTTPError):
                item['http_status'] = error.code
            elif isinstance(error, URLError):
                item['transport_error'] = type(error.reason).__name__
            static = str(error)
            if re.fullmatch(r'[A-Z][A-Za-z0-9 -]{10,130}', static) and not isinstance(error, (OSError, URLError)):
                if any(static in path.read_text(encoding='utf-8') for path in HERE.glob('*.py')):
                    item['reason'] = static
            chain.append(item)
            error = error.__cause__
        failure = {'kind': 'control-image-trial-failure', 'profile': args.profile,
                   'controller_commit': args.controller_sha, 'stage': getattr(runtime, 'stage', 'initialize'),
                   'causes': chain, 'locations': [f'{Path(frame.filename).name}:{frame.lineno}:{frame.name}'
                                                for frame in frames if Path(frame.filename).is_relative_to(ROOT)]}
        write_private(args.output, failure)
        print(json.dumps(failure), file=sys.stderr)
        raise SystemExit(2)


if __name__ == '__main__':
    main()
