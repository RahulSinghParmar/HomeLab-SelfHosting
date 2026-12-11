"""Reuse the hosted-only engine and frozen actual-output scanner boundaries."""
import copy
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
from homelab import glance
from homelab.config import need
from homelab.privatefs import create_private_directory
from security.custom_images.builder import Build
from security.personal_data.policy import read_policy, image_digest


def load_controller(name, phase, images):
    alias = 'personal_'+name+'_'+phase
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(alias, root/'homelab/__init__.py', submodule_search_locations=[str(root/'homelab')])
    package = importlib.util.module_from_spec(spec); sys.modules[alias] = package; spec.loader.exec_module(package)
    controller = importlib.import_module(alias+'.'+name)
    controller.images = lambda: dict(images)
    return controller


class Runtime(Build):
    def __init__(self, name, work, controller):
        # The shared guard refuses Windows/self-hosted/remote/nonempty engines.
        super().__init__('nextcloud', work, controller)
        self.scope = read_policy(); self.selected = self.scope['profiles'][name]; self.profile = name
        self.module = name
        self.composes = []; self.projects = set(); self.actual = {}; self.scan_keys = []; self.image_inputs = {}
        self.mark('pull-reviewed-immutable-images')
        for phase in ('before', 'after'):
            self.actual[phase] = dict(self.selected[phase])
            for role, reference in self.selected[phase].items():
                if phase == 'after' and name == 'nextcloud' and role == 'app': continue
                self.text(['docker', 'pull', '--platform', 'linux/amd64', reference], timeout=900)
        if name == 'nextcloud':
            # The exact batch-1 recipe is rebuilt; a scan of its base cannot substitute.
            self.actual['after']['app'] = self.build('after')
            self.custom_context = copy.deepcopy(self.contexts['after'])
        self.module = name
        self.controllers = {phase: load_controller(name, phase, self.actual[phase]) for phase in ('before', 'after')}
        if hasattr(self.controllers['before'], 'browser_specification'):
            browser = self.controllers['before'].browser_specification()['image']
            self.text(['docker', 'pull', '--platform', 'linux/amd64', browser], timeout=900)
        self.runtime = glance.local_runtime()
        need(self.runtime['context'] == 'default' and self.runtime['endpoint'] == 'unix:///var/run/docker.sock',
             'Default disposable local runtime required')

    def initialize_scans(self):
        for phase in ('before', 'after'):
            for role, reference in self.actual[phase].items():
                key = phase+'-'+role
                iid = json.loads(self.text(['docker', 'image', 'inspect', reference]))[0]['Id']
                need(re.fullmatch(r'sha256:[a-f0-9]{64}', iid), 'Runtime image identity missing')
                self.images[key] = iid
                if self.profile == 'nextcloud' and phase == 'after' and role == 'app':
                    context = self.custom_context
                    source = {'kind': 'batch1-custom-output', 'base': self.selected[phase][role]}
                else:
                    context = {'sha256': image_digest(self.selected[phase][role]).removeprefix('sha256:')}
                    source = {'kind': 'official-runtime-image', 'reference': self.selected[phase][role]}
                self.contexts[key] = context; self.image_inputs[key] = {**source, 'image_id': iid}
                self.scan_keys.append(key)

    def plan(self, phase, label, backup=None):
        parent = self.work/label; create_private_directory(parent)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
        module = self.controllers[phase]
        plan = module.make_plan(parent/self.profile, port, self.runtime, backup)
        pair = (Path(plan['root'])/'compose.json', module.project(plan))
        self.register(*pair)
        return plan

    def register(self, path, project):
        need(path.resolve().is_relative_to(self.work) and project.startswith('hl-'+self.profile+'-'), 'Foreign project refused')
        self.composes.append((path, project)); self.projects.add(project)

    def compose(self, pair, *arguments, **kwargs):
        return self.text(['docker', 'compose', '-p', pair[1], '--project-directory', pair[0].parent,
                          '-f', pair[0], *arguments], **kwargs)

    def pair(self, module, plan):
        return Path(plan['root'])/'compose.json', module.project(plan)

    def start(self, module, plan):
        deadline = time.monotonic()+75
        while True:
            try: glance.port_free(plan['port']); break
            except ValueError:
                if time.monotonic() >= deadline: raise
                time.sleep(2)
        return module.operate(plan, 'up', plan['plan_id'])

    def stop(self, module, plan):
        return module.operate(plan, 'stop', plan['plan_id'])

    def rows(self, pair):
        ids = self.compose(pair, 'ps', '-aq').split()
        result = {}
        for row in json.loads(self.text(['docker', 'inspect', *ids])) if ids else []:
            role = row['Config']['Labels']['com.docker.compose.service']
            need(role not in result and row['Config']['Labels']['com.docker.compose.project'] == pair[1], 'Container ownership mismatch')
            result[role] = row
        return result

    def wait(self, pair):
        expected = set(json.loads(pair[0].read_bytes())['services'])
        deadline = time.monotonic()+600
        while time.monotonic() < deadline:
            rows = self.rows(pair)
            need(set(rows) == expected, 'Incomplete owned service set')
            need(not any(role == 'migration' and row['State']['Status'] == 'exited' and row['State']['ExitCode'] != 0
                         for role, row in rows.items()), 'One-shot application migration failed')
            if rows and all((role == 'migration' and row['State']['Status'] == 'exited' and row['State']['ExitCode'] == 0)
                            or (row['State']['Status'] == 'running' and row['State'].get('Health', {}).get('Status', 'healthy') == 'healthy')
                            for role, row in rows.items()): return
            need(not any(row['State']['Status'] in ('dead', 'exited') and role != 'migration' for role, row in rows.items()),
                 'Owned application or database exited')
            time.sleep(2)
        raise RuntimeError('Application/database readiness deadline')

    def down(self, pair):
        need(pair in self.composes and pair[0].resolve().is_relative_to(self.work), 'Unowned cleanup refused')
        self.compose(pair, 'down', '--volumes', '--remove-orphans', timeout=240)

    def cleanup(self):
        for pair in reversed(self.composes):
            if pair[0].exists(): self.down(pair)
        for project in self.projects:
            for resource in ('volume', 'network'):
                need(not self.text(['docker', resource, 'ls', '-q', '--filter', 'label=com.docker.compose.project='+project]),
                     'Owned persistent test resource remains')

    def reference(self):
        name = 'hl-personal-reference-'+secrets.token_hex(5)
        image = self.actual['before']['app' if self.profile in ('nextcloud','karakeep','firefly','vaultwarden') else
                                       'server' if self.profile == 'immich' else 'paperless' if self.profile == 'paperless' else 'affine']
        self.text(['docker', 'run', '--rm', '-d', '--name', name, '--network', 'none', '--memory', '64m',
                   '--cap-drop', 'ALL', '--pids-limit', '32', '--entrypoint', '/bin/sleep', image, 'infinity'])
        return name, self.reference_state(name)

    def reference_state(self, name):
        row = json.loads(self.text(['docker', 'inspect', name]))[0]
        return {'id': row['Id'], 'image': row['Image'], 'started': row['State']['StartedAt'],
                'restarts': row['RestartCount'], 'status': row['State']['Status']}
