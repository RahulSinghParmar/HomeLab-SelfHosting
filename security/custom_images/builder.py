"""Build and scan public custom contexts on a disposable GitHub Linux runner."""
from __future__ import annotations
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from homelab import releases, security_review
from homelab.config import need
from tools.security_review_trial import install

HERE = Path(__file__).resolve().parent


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def file_sha(path):
    value = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024*1024), b''): value.update(block)
    return value.hexdigest()


def safe_reason(error):
    """Only an exact literal message already present in public source may leave."""
    allowed = set(); public_keys = set()
    paths = [ROOT/'homelab'/name for name in ('nextcloud.py', 'privatefs.py', 'config.py', 'glance.py')]
    paths += [HERE/name for name in ('builder.py', 'functional.py', 'trial.py')]
    for path in paths:
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
            if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
                public_keys.add(node.slice.value)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                index = 1 if node.func.id == 'need' else 0 if node.func.id in ('ConfigError', 'RuntimeError') else None
                if index is not None and len(node.args) > index and isinstance(node.args[index], ast.Constant) and isinstance(node.args[index].value, str):
                    allowed.add(node.args[index].value)
    if isinstance(error, KeyError) and error.args and error.args[0] in public_keys:
        return 'missing-public-field:'+error.args[0]
    return str(error) if str(error) in allowed else 'detail-withheld'


def policy():
    record = json.loads((HERE/'policy.json').read_bytes())
    need(record['contract'] == 'custom-image-security-v1' and record['platform'] == 'linux/amd64'
         and record['production_changes_allowed'] is False and record['automatic_promotion_allowed'] is False,
         'Unsupported custom-image scope')
    for module in ('nextcloud', 'code-server'):
        for phase in ('before', 'after'):
            ref = record[module][phase]['base']
            need(re.fullmatch(r'[A-Za-z0-9./:_-]+@sha256:[a-f0-9]{64}', ref), 'Immutable public base required')
            publisher = 'docker.io/library/nextcloud:' if module == 'nextcloud' else 'ghcr.io/coder/code-server:'
            need(ref.startswith(publisher), 'Custom candidates cannot change publisher')
    for name, checksum in record['baseline_context_sha256'].items():
        need(re.fullmatch(r'[a-zA-Z0-9.-]+', name) and sha((ROOT/'modules/code-server/image'/name).read_bytes().replace(b'\r\n', b'\n')) == checksum,
             'Baseline source changed; review a new baseline')
    return record


def hosted_guard():
    need(sys.platform == 'linux' and os.environ.get('GITHUB_ACTIONS') == 'true'
         and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
         and os.environ.get('RUNNER_OS') == 'Linux', 'Only disposable GitHub-hosted Linux is permitted')
    need(not os.environ.get('DOCKER_HOST') and not os.environ.get('DOCKER_CONTEXT'), 'Remote Docker overrides forbidden')


class Build:
    def __init__(self, module, work, controller):
        hosted_guard()
        self.policy = policy(); self.module = module; self.work = work.resolve(); self.controller = controller
        need(module in ('code-server', 'nextcloud') and self.work.parent == Path(os.environ['RUNNER_TEMP']).resolve()
             and not self.work.exists(), 'Use a new direct child of the hosted runner temporary directory')
        need(releases.git(ROOT, 'rev-parse', 'HEAD').decode().strip() == controller, 'Exact build controller required')
        self.work.mkdir(mode=0o700); (self.work/'home').mkdir(mode=0o700)
        self.env = {key: value for key, value in os.environ.items() if key in ('PATH', 'LANG', 'LC_ALL', 'SSL_CERT_FILE', 'SSL_CERT_DIR')}
        self.env.update(HOME=str(self.work/'home'), TMPDIR=str(self.work), DOCKER_CONFIG=str(self.work/'home/.docker'),
                        GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1', DOCKER_BUILDKIT='1')
        self.stage = 'initialize'; self.images = {}; self.contexts = {}; self.scans = {}; self.sboms = {}
        need(self.run(['docker', 'context', 'show']).stdout.decode().strip() == 'default', 'Default local hosted engine required')
        context = json.loads(self.run(['docker', 'context', 'inspect', 'default']).stdout)[0]
        need(context['Endpoints']['docker']['Host'] == 'unix:///var/run/docker.sock', 'Unexpected engine endpoint')
        need(not self.run(['docker', 'ps', '-aq']).stdout.strip(), 'Disposable engine must start without containers')

    def mark(self, stage):
        self.stage = stage
        print(json.dumps({'module': self.module, 'stage': stage}), flush=True)

    def run(self, arguments, timeout=180, data=None, check=True):
        result = subprocess.run(list(map(str, arguments)), cwd=self.work, env=self.env,
                                input=data, capture_output=True, timeout=timeout)
        if check and result.returncode:
            (self.work/'last-command.log').write_bytes(result.stdout+result.stderr)
            raise RuntimeError('Isolated command failed')
        return result

    def text(self, arguments, **kwargs):
        return self.run(arguments, **kwargs).stdout.decode().strip()

    def context(self, phase):
        destination = self.work/(phase+'-context'); destination.mkdir()
        if self.module == 'code-server':
            for name in self.policy['baseline_context_sha256']:
                shutil.copyfile(ROOT/'modules/code-server/image'/name, destination/name)
            recipe = ROOT/'modules/code-server/image/Dockerfile' if phase == 'before' else HERE/'code-server.Dockerfile'
        else:
            recipe = HERE/('nextcloud-baseline.Dockerfile' if phase == 'before' else 'nextcloud.Dockerfile')
        shutil.copyfile(recipe, destination/'Dockerfile')
        if phase == 'after': shutil.copyfile(HERE/'freeze-debian-sources.sh', destination/'freeze-debian-sources.sh')
        inputs = {path.name: sha(path.read_bytes()) for path in sorted(destination.iterdir())}
        self.contexts[phase] = {'files': inputs, 'sha256': sha(releases.json_bytes(inputs))}
        return destination

    def build(self, phase):
        self.mark('build-'+phase)
        need(shutil.disk_usage(self.work).free > 12*1024**3, 'Insufficient hosted build disk space')
        selected = self.policy[self.module][phase]
        arguments = ['docker', 'build', '--pull=false', '--platform', 'linux/amd64', '--progress', 'plain',
                     '--iidfile', self.work/(phase+'.iid')]
        values = {'DEBIAN_SNAPSHOT': self.policy['snapshot']}
        if self.module == 'nextcloud':
            values.update(NEXTCLOUD_BASE=selected['base'], NEXTCLOUD_EXPECTED_VERSION=selected['version'])
        else:
            node = selected['node']
            values.update(CODE_SERVER_BASE=selected['base'], CODE_SERVER_VERSION=selected['version'],
                          CODE_SERVER_PLATFORM_DIGEST=selected['platform_digest'], NODE_VERSION=node['version'],
                          NODE_ARCHIVE_SHA256=node['archives']['amd64']['sha256'],
                          NODE_SHA256_AMD64=node['archives']['amd64']['sha256'], NODE_SHA256_ARM64=node['archives']['arm64']['sha256'])
            if phase == 'after':
                for key, prefix in (('go', 'GO'), ('github_cli', 'GH')):
                    tool = selected[key]; values[prefix+'_VERSION'] = tool['version']
                    for arch in ('amd64', 'arm64'): values[prefix+'_SHA256_'+arch.upper()] = tool['archives'][arch]['sha256']
        for key, value in values.items(): arguments += ['--build-arg', key+'='+value]
        arguments.append(self.context(phase))
        result = self.run(arguments, timeout=2400, check=False)
        (self.work/('build-'+phase+'.log')).write_bytes(result.stdout+result.stderr)
        if result.returncode:
            # Only public build inputs are present; keep raw logs runner-private.
            errors = [line.decode(errors='replace')[:400] for line in (result.stdout+result.stderr).splitlines()
                      if any(term in line for term in (b'E: ', b'ERROR:', b'error:', b'Unsupported', b'Pinned extension'))]
            print(json.dumps({'stage': self.stage, 'build_diagnostics': errors[-6:]}), flush=True)
            raise RuntimeError('Custom image build failed')
        image = (self.work/(phase+'.iid')).read_text().strip()
        need(re.fullmatch(r'sha256:[a-f0-9]{64}', image), 'Built image identity missing')
        self.images[phase] = image
        if self.module == 'code-server':
            present = self.run(['docker', 'run', '--rm', '--network', 'none', '--cap-drop', 'ALL',
                                '--entrypoint', '/bin/sh', image, '-ec',
                                'test -e /home/coder/.config/code-server/config.yaml'], check=False)
            need(present.returncode in (0, 1), 'Image access-configuration check failed')
            if not hasattr(self, 'image_hygiene'): self.image_hygiene = {}
            self.image_hygiene[phase] = {'baked_access_configuration_present': present.returncode == 0}
            if phase == 'after': need(present.returncode == 1, 'Candidate must not bake an access configuration into the image')
            if phase == 'after':
                helper = self.run(['docker', 'run', '--rm', '--network', 'none', '--cap-drop', 'ALL',
                                   '--entrypoint', '/bin/sh', image, '-ec',
                                   'test ! -e /usr/local/bin/fixuid && test ! -e /etc/sudoers.d/nopasswd'], check=False)
                need(helper.returncode == 0, 'Unused privileged UID helper or passwordless sudo configuration remains')
                self.image_hygiene[phase]['unused_privileged_uid_helper_and_passwordless_sudo_configuration_absent'] = True
        return image

    def prepare_scanner(self):
        self.mark('prepare-frozen-scanners')
        self.scanner = install('trivy', self.work)
        (self.work/'empty.yaml').write_text('{}\n'); (self.work/'empty.ignore').write_text('')
        self.scan_env = {**self.env, 'TRIVY_CACHE_DIR': str(self.work/'scanner-cache')}
        self.scan_base = [self.scanner, 'image', '--config', self.work/'empty.yaml', '--ignorefile', self.work/'empty.ignore', '--no-progress']
        self.scan_run(self.scan_base+['--download-db-only'], 600)
        self.scan_run(self.scan_base+['--download-java-db-only'], 600)
        self.database = {}
        for kind in ('db', 'java-db'):
            folder = self.work/'scanner-cache'/kind
            self.database[kind] = {path.name: file_sha(path) for path in folder.iterdir() if path.is_file()}

    def scan_run(self, arguments, timeout):
        result = subprocess.run(list(map(str, arguments)), cwd=self.work, env=self.scan_env,
                                capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
        if result.returncode:
            (self.work/'scanner-error.log').write_bytes(result.stdout+result.stderr)
            raise RuntimeError('Custom output scan failed')
        return result

    def scan(self, phase):
        self.mark('scan-actual-'+phase)
        need(shutil.disk_usage(self.work).free > 4*1024**3, 'Insufficient scanner scratch space')
        target = self.work/(phase+'-scan.json')
        flags = ['--skip-db-update', '--skip-java-db-update', '--image-src', 'docker', '--platform', 'linux/amd64',
                 '--list-all-pkgs', '--timeout', '18m', '--parallel', '2']
        self.scan_run(self.scan_base+flags+['--scanners', 'vuln,license', '--format', 'json', '--output', target,
                                         '--exit-code', '0', self.images[phase]], 1140)
        raw = json.loads(target.read_bytes())
        reduced = security_review.reduce_trivy(raw)
        security_review.validate_reduced(reduced)
        self.scans[phase] = {'built_image_id': self.images[phase], 'context_sha256': self.contexts[phase]['sha256'], **reduced}
        destination = self.work/(phase+'-sbom.json')
        self.scan_run(self.scan_base+flags+['--format', 'cyclonedx', '--output', destination, self.images[phase]], 1140)
        bom = json.loads(destination.read_bytes())
        need(bom.get('bomFormat') == 'CycloneDX' and isinstance(bom.get('components'), list), 'Actual output SBOM missing')
        self.sboms[phase] = {'kind': 'homelab-custom-image-sbom', 'controller_commit': self.controller,
                            'module': self.module, 'variant': phase, 'built_image_id': self.images[phase],
                            'context_sha256': self.contexts[phase]['sha256'], 'raw_sbom_sha256': sha(destination.read_bytes()),
                            'production_data_used': False, 'legal_clearance': False, 'sbom': bom}
        for kind, hashes in self.database.items():
            folder = self.work/'scanner-cache'/kind
            need({path.name: file_sha(path) for path in folder.iterdir() if path.is_file()} == hashes,
                 'CVE or Java database changed between output scans')
        print(json.dumps({'phase': phase, 'counts': reduced['vulnerability_counts'], 'packages': reduced['package_count']}), flush=True)

    def report(self, checks, details):
        return {'kind': 'homelab-custom-image-security', 'contract': self.policy['contract'],
                'controller_commit': self.controller, 'module': self.module, 'platform': 'linux/amd64',
                'scan_time_utc': datetime.now(timezone.utc).isoformat(), 'contexts': self.contexts,
                'base_inputs': self.policy[self.module], 'images': self.images, 'scans': self.scans,
                'scanner_version': '0.77.0', 'frozen_database_files_sha256': self.database,
                'checks': checks, 'details': details, 'status': 'passed-with-remaining-findings',
                'image_hygiene': getattr(self, 'image_hygiene', {}),
                'actual_output_scanned': True, 'production_services_changed': False, 'production_data_used': False,
                'deployed_image_exported': False, 'private_configuration_uploaded': False,
                'application_defaults_promoted': False, 'stable_production_approval': False,
                'schema_migration_interruption_tested': False, 'non_amd64_runtime_tested': False,
                'licenses_legally_cleared': False, 'extensions_transitive_content_fully_locked': False}
