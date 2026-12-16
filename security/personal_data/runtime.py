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
import shutil
from homelab import glance
from homelab.config import need
from homelab.privatefs import create_private_directory
from security.custom_images.builder import Build
from security.personal_data.policy import read_policy, image_digest, package_profile, TARGET_PATCHES


def load_controller(name, phase, images):
    alias = 'personal_'+name+'_'+phase
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(alias, root/'homelab/__init__.py', submodule_search_locations=[str(root/'homelab')])
    package = importlib.util.module_from_spec(spec); sys.modules[alias] = package; spec.loader.exec_module(package)
    controller = importlib.import_module(alias+'.'+name)
    controller.images = lambda: dict(images)
    return controller


class Runtime(Build):
    def __init__(self, name, work, controller, *, prepare_candidates=True, package_only=False):
        # The shared guard refuses Windows/self-hosted/remote/nonempty engines.
        super().__init__('nextcloud', work, controller)
        self.scope = read_policy(); self.selected = self.scope['profiles'][name]; self.profile = name
        self.package_only = package_only
        if package_only:
            self.selected = package_profile(name, self.selected)
        self.module = name
        self.composes = []; self.projects = set(); self.actual = {}; self.scan_keys = []; self.image_inputs = {}; self.custom_builds = {}
        self.mark('pull-reviewed-immutable-images')
        for phase in ('before', 'after'):
            self.actual[phase] = dict(self.selected[phase])
            if phase == 'after' and (not prepare_candidates or package_only): continue
            for role, reference in self.selected[phase].items():
                if phase == 'after' and name == 'nextcloud' and role == 'app': continue
                self.mark('pull-'+phase+'-'+role)
                self.pull(reference)
        if name == 'nextcloud' and prepare_candidates:
            # The exact batch-1 recipe is rebuilt; a scan of its base cannot substitute.
            self.actual['after']['app'] = self.build('after')
            self.custom_context = copy.deepcopy(self.contexts['after'])
        self.module = name
        if prepare_candidates:
            for role, options in self.scope['overlays'][name].items(): self.refresh(role, options)
        if package_only:
            from security.personal_data.package_patch import build
            # Both test projects use the prior candidate's database and helper
            # images. The new package transaction is the only image difference.
            self.actual['before'] = dict(self.actual['after'])
            build(self)
        self.controllers = {phase: load_controller(name, phase, self.actual[phase]) for phase in ('before', 'after')}
        if hasattr(self.controllers['before'], 'browser_specification'):
            browser = self.controllers['before'].browser_specification()['image']
            self.mark('pull-public-browser-helper'); self.pull(browser)
        if name in ('affine','karakeep'):
            from security.personal_data.browser_overlay import install
            for module in self.controllers.values():install(self,module,name)
        self.runtime = glance.local_runtime()
        need(self.runtime['context'] == 'default' and self.runtime['endpoint'] == 'unix:///var/run/docker.sock',
             'Default disposable local runtime required')

    def pull(self, reference):
        for attempt in range(3):
            result = self.run(['docker','pull','--platform','linux/amd64',reference],timeout=900,check=False)
            if result.returncode == 0: return
            error = (result.stderr+result.stdout).decode(errors='replace').lower()
            category = ('registry-access' if any(value in error for value in ('429','denied','unauthorized','too many requests')) else
                        'insufficient-disk' if 'no space left' in error else 'platform-unavailable' if 'no matching manifest' in error else
                        'manifest-unavailable' if 'manifest unknown' in error else 'registry-or-network-error')
            print(json.dumps({'profile':self.profile,'stage':self.stage,'public_reference':reference,'pull_failure':category}),flush=True)
            if category not in ('registry-access','registry-or-network-error') or attempt==2: break
            time.sleep(3*(attempt+1))
        raise RuntimeError('Immutable public image pull failed')

    def refresh(self, role, options):
        self.mark('build-hardened-'+role)
        need(shutil.disk_usage(self.work).free > 8*1024**3, 'Insufficient candidate build disk space')
        context = self.work/('after-'+role+'-context');context.mkdir()
        root = Path(__file__).resolve().parent
        for source, target in ((root/(options['recipe']+'.Dockerfile'),'Dockerfile'),
                               (root/('firefly-prepare-snapshot.sh' if options['recipe']=='firefly-os-refresh' else 'prepare-snapshot.sh'),'prepare-snapshot.sh'),
                               (root.parent/'custom_images/freeze-debian-sources.sh','freeze-debian-sources.sh')):
            shutil.copyfile(source,context/target)
        base = self.selected['after'][role]
        info = json.loads(self.text(['docker','image','inspect',base]))[0]
        inspect_script='. /etc/os-release; printf "%s|%s\\n" "$ID" "${VERSION_CODENAME:-none}"; if [ -f /usr/share/keyrings/debian-archive-keyring.gpg ]; then echo keyring-present; else echo keyring-absent; fi; if [ -d /etc/apt/sources.list.d ]; then find /etc/apt/sources.list.d -maxdepth 1 -type f -name "*.list" -printf "%f\\n"; find /etc/apt/sources.list.d -maxdepth 1 -type f -name "*.sources" -printf "%f\\n"; fi'
        metadata=self.text(['docker','run','--rm','--network','none','--entrypoint','/bin/sh',base,'-ec',inspect_script]).splitlines()
        safe=[line for line in metadata if re.fullmatch(r'[A-Za-z0-9_.|:-]{1,100}',line)]
        print(json.dumps({'profile':self.profile,'stage':self.stage,'public_os_origin':safe}),flush=True)
        user = info['Config'].get('User') or '0'
        need(re.fullmatch(r'[A-Za-z0-9_.:-]+',user), 'Unsupported publisher runtime user')
        args = {'BASE_IMAGE':base,'RUNTIME_USER':user,'DEBIAN_SNAPSHOT':'20261211T000000Z'}
        if options['recipe']=='database-refresh':
            gosu = self.scope['gosu']
            args.update(GOSU_BUILD_IMAGE=gosu['builder'],GOSU_SOURCE_URL=gosu['source_archive'],
                        GOSU_SOURCE_SHA256=gosu['source_archive_sha256'],GOSU_VERSION=gosu['version'],
                        OS_REFRESH='1' if options['os_refresh'] else '0',
                        ALLOW_PGDG_DISABLE='1' if options['os_refresh'] else '0',
                        EXPECTED_POSTGRES_MAJOR=options['postgres_major'])
        iid = self.work/('after-'+role+'.iid')
        command=['docker','build','--platform','linux/amd64','--pull=false','--iidfile',iid]
        for key,value in args.items():command+=['--build-arg',key+'='+value]
        result=self.run(command+[context],timeout=2400,check=False)
        (self.work/('build-'+role+'.log')).write_bytes(result.stdout+result.stderr)
        if result.returncode:
            diagnostics=[line.decode(errors='replace')[:300] for line in (result.stdout+result.stderr).splitlines()
                         if any(term in line for term in (b'ERROR:',b'E: ',b'error:',b'FAILED',b'exit code'))]
            print(json.dumps({'profile':self.profile,'stage':self.stage,'public_build_errors':diagnostics[-5:]}),flush=True)
            raise RuntimeError('Hardened candidate build failed')
        image=iid.read_text().strip();need(re.fullmatch(r'sha256:[a-f0-9]{64}',image),'Custom output image ID missing')
        files={path.name:__import__('hashlib').sha256(path.read_bytes()).hexdigest() for path in sorted(context.iterdir())}
        identity=__import__('hashlib').sha256(json.dumps({'files':files,'build_args':args},sort_keys=True).encode()).hexdigest()
        self.actual['after'][role]=image
        self.custom_builds[role]={'context':{'files':files,'sha256':identity},'build_args':args,
                                  'publisher_base_image_id':info['Id'],'publisher_runtime_user':info['Config'].get('User','')}

    def initialize_scans(self):
        for phase in ('before', 'after'):
            for role, reference in self.actual[phase].items():
                if self.package_only and role != TARGET_PATCHES[self.profile]['role']:
                    continue
                key = phase+'-'+role
                iid = json.loads(self.text(['docker', 'image', 'inspect', reference]))[0]['Id']
                need(re.fullmatch(r'sha256:[a-f0-9]{64}', iid), 'Runtime image identity missing')
                self.images[key] = iid
                if self.package_only and phase == 'after':
                    context = self.package_build['context']
                    source = {'kind':'package-only-output', 'base':self.selected[phase][role],
                              **self.package_build}
                elif (phase == 'after' or self.package_only) and role in self.custom_builds:
                    context = self.custom_builds[role]['context']
                    source = {'kind':'hardened-runtime-output','base':self.selected[phase][role],**self.custom_builds[role]}
                elif self.profile == 'nextcloud' and phase == 'after' and role == 'app':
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
