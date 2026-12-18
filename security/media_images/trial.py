"""Hosted-only scans and recovery trials for optional media and build helpers."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from homelab import media_management as media
from homelab.config import need
from homelab.docker_updates import _repository
from homelab.io import write_private
from security.control_images.trial import ControlRuntime
from security.personal_data.policy import image_digest
from security.media_images import fixtures
from security.media_images.http_probe import probe, probe_image
from tools import media_management_trial as previous
from tools.stateful_security_trial import static_container

HERE = Path(__file__).resolve().parent
GROUPS = {
    'media-video': ('bazarr', 'radarr', 'sonarr'),
    'media-index': ('lidarr', 'prowlarr'),
    'media-request': ('seerr',),
    'media-client': ('qbittorrent',),
}
SPECIAL = ('jellyfin', 'browser')


def hash_file(path):
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def policy():
    value = json.loads((HERE/'policy.json').read_bytes())
    need(value['contract'] == 'media-image-security-v1', 'Unexpected media security policy')
    need(set(value['source_inputs_sha256']) == {
        'modules/media-management/images.json', 'modules/jellyfin/image.json',
        'modules/beszel-windows-host/Dockerfile.agent-windows', 'modules/vaultwarden/browser.json'},
        'Public source input coverage changed')
    for name, digest in value['source_inputs_sha256'].items():
        need(hash_file(ROOT/name) == digest, 'Original source pin changed')
    original = media.load_images()['components']
    need(set(value['components']) == set(original), 'Media image coverage changed')
    for role, row in value['components'].items():
        need(row['before'] == original[role] and _repository(row['before']['image']) == _repository(row['after']['image']),
             'Baseline or media publisher changed')
        image_digest(row['after']['image'])
    flare = value['components']['flaresolverr']
    need(image_digest(flare['before']['image']) == image_digest(flare['after']['image']),
         'FlareSolverr findings need a new publisher review')
    return value


def normalized(reference):
    return reference.rsplit('@', 1)[0].split(':', 1)[0] + '@' + image_digest(reference)


def selected_images(name, data):
    if name in SPECIAL:
        role = 'jellyfin' if name == 'jellyfin' else 'playwright'
        refs = data['helpers'][role]
        need(_repository(refs['before']) == _repository(refs['after']['image']), 'Helper publisher changed')
        return {'before': {role: refs['before']}, 'after': {role: refs['after']['image']}}
    return {phase: {role: normalized(data['components'][role][phase]['image']) for role in GROUPS[name]}
            for phase in ('before', 'after')}


class MediaRuntime(ControlRuntime):
    def initialize_scans(self):
        if self.profile != 'browser':
            return super().initialize_scans()
        for key, source in self.browser_outputs.items():
            self.scan_keys.append(key)
            self.images[key] = source['image_id']
            self.contexts[key] = source['context']
            self.image_inputs[key] = {name:value for name,value in source.items() if name != 'context'}


def copy_tree(source, destination):
    # Keep internal hardlinks while giving each installation its own inode set.
    links = {}

    def copy_file(src, dst):
        item = os.stat(src, follow_symlinks=False)
        identity = (item.st_dev, item.st_ino)
        if item.st_nlink > 1 and identity in links:
            os.link(links[identity], dst)
        else:
            shutil.copy2(src, dst)
            if item.st_nlink > 1:
                links[identity] = dst
        return dst

    shutil.copytree(source, destination, copy_function=copy_file)


def verify_shared(plan, evidence):
    library = Path(plan['roots']['data'])/'library/phase6/fixture.bin'
    moved = Path(plan['roots']['data'])/'downloads/phase6/fixture.moved.bin'
    need(library.is_file() and moved.is_file() and os.path.samefile(library, moved)
         and previous.sha256(library) == evidence['sha256'], 'Recovered shared bytes or hardlink differ')


def remove_seerr_log_aliases(config):
    logs = config/'seerr/logs'
    need(not (config/'seerr').is_symlink() and not logs.is_symlink(),
         'Seerr fixture log directory must stay inside the snapshot')
    aliases = {'seerr.log': r'seerr-\d{4}-\d{2}-\d{2}\.log(?:\.\d+)?',
               '.machinelogs.json': r'\.machinelogs-\d{4}-\d{2}-\d{2}\.json(?:\.\d+)?'}
    removed = []
    for name, pattern in aliases.items():
        link = logs/name
        if not link.is_symlink():
            continue
        target = Path(os.readlink(link))
        sibling = logs/target.name
        need(str(target.parent) in ('.', '/app/config/logs') and re.fullmatch(pattern, target.name)
             and sibling.is_file() and not sibling.is_symlink(), 'Unexpected Seerr log symlink target')
        link.unlink()
        removed.append(name)
    return sorted(removed)


class MediaLifecycle:
    # Follow-up trials can exercise a previously reviewed publisher as baseline.
    reviewed_baseline = False

    def __init__(self, runtime, data):
        self.runtime = runtime
        self.roles = GROUPS[runtime.profile]
        self.data = data
        self.checks = []
        self.details = {'versions': {}, 'content': {}, 'snapshots': {}}

    def plan(self, phase, label, *, restore=None, prepare=True):
        root = self.runtime.work/label
        root.mkdir()
        selection = previous.selection(root, list(self.roles), previous.free_ports())
        selection.update(uid=os.getuid(), gid=os.getgid())
        manifest = media.load_images()
        for role in self.roles:
            manifest['components'][role] = {'version': self.data['components'][role][phase]['version'],
                                            'image': self.runtime.selected[phase][role]}
        loader = media.load_images
        try:
            if phase == 'after' or self.reviewed_baseline:
                media.load_images = lambda: manifest
            plan = media.make_plan(selection, manifest)
            config = media.compose(plan, trial_internal_network=True)
        finally:
            media.load_images = loader
        if prepare:
            if restore:
                for area, target in plan['roots'].items():
                    copy_tree(restore/area, Path(target))
            else:
                previous.prepare_roots(plan)
        for role, service in config['services'].items():
            need(service['image'] == self.runtime.selected[phase][role], 'Unexpected plan image')
            service['image'] = self.runtime.actual[phase][role]
            service['restart'] = 'no'
        if 'seerr' in self.roles:
            config['services']['seerr']['user'] = f'{os.getuid()}:{os.getgid()}'
        file = root/'compose.json'
        previous.write_json(file, config)
        pair = file, 'hl-'+self.runtime.profile+'-'+plan['plan_id'][:12]
        self.runtime.register(*pair)
        return plan, pair

    def start(self, pair, reference=None, original=None):
        self.runtime.compose(pair, 'up', '-d', '--no-build', '--pull', 'never', timeout=420)
        self.runtime.wait(pair)
        rows = self.runtime.bind_images(pair, reference, original)
        spec = json.loads(pair[0].read_bytes())
        for role, row in rows.items():
            network = row['NetworkSettings']['Networks']
            need(len(network) == 1, 'Unexpected network membership')
            name = next(iter(network))
            actual = json.loads(self.runtime.text(['docker','network','inspect',name]))[0]
            need(actual['Internal'] is True and actual['Labels']['com.docker.compose.project'] == pair[1],
                 'Only the isolated internal network may be used')
            need(not row['HostConfig']['Privileged'] and not row['HostConfig']['Devices']
                 and all(mount.get('Destination') != '/var/run/docker.sock' for mount in row['Mounts']),
                 'Media runtime control boundary changed')
            for port_bindings in row['HostConfig']['PortBindings'].values():
                need(all(binding['HostIp']=='127.0.0.1' for binding in port_bindings), 'Unexpected media port binding')
            need(len(row['HostConfig']['PortBindings']) == len(spec['services'][role]['ports']),
                 'Unexpected torrent port publication')
        return rows

    def content(self, plan, pair, cred, phase, label, shared, *, seed=False):
        rows = self.runtime.bind_images(pair)
        targets = {plan['ports'][role]: (row['Id'],media.PUBLISHED[role]) for role,row in rows.items()}
        fixtures.transport = lambda port,route,method,headers,data: probe(
            self.runtime,*targets[port],route,method,headers,data)
        versions = {role:self.data['components'][role][phase]['version'] for role in self.roles}
        result = fixtures.probe(self.runtime, plan, rows, cred, versions, seed=seed)
        if shared:
            verify_shared(plan, shared)
        self.details['versions'][label] = versions
        self.details['content'][label] = result
        return result

    def seed_seerr(self, plan, pair):
        if 'seerr' not in self.roles:
            return
        self.runtime.compose(pair,'stop','--timeout','60',timeout=150)
        path = Path(plan['roots']['config'])/'seerr/settings.json'
        settings = json.loads(path.read_bytes())
        settings['main']['applicationTitle'] = fixtures.TITLE
        previous.write_json(path,settings)
        self.start(pair)

    def snapshot(self, plan, pair, label):
        self.runtime.mark('quiesced-backup-'+label)
        self.runtime.compose(pair, 'stop', '--timeout', '60', timeout=180)
        need(not any(row['State']['Running'] for row in self.runtime.rows(pair).values()), 'Backup source must be stopped')
        config = Path(plan['roots']['config'])
        disposable_aliases = remove_seerr_log_aliases(config) if 'seerr' in self.roles else []
        integrity = previous.sqlite_quick_check(config)
        if set(self.roles) != {'qbittorrent'}:
            need(integrity > 0, 'Expected actual application databases in stopped backup')
        snapshot = self.runtime.work/label
        snapshot.mkdir()
        for area, source in plan['roots'].items():
            tree = previous.tree_manifest(Path(source))
            copy_tree(Path(source), snapshot/area)
            need(previous.tree_manifest(snapshot/area) == tree, 'Backup bytes drifted during copy')
        document = self.snapshot_manifest(snapshot)
        identity = hashlib.sha256(json.dumps(document, sort_keys=True).encode()).hexdigest()
        self.details['snapshots'][label] = {'sha256': identity, 'sqlite_checked': integrity,
                                            'disposable_log_aliases_removed': disposable_aliases}
        return snapshot, document

    @staticmethod
    def snapshot_manifest(snapshot):
        return {area: previous.tree_manifest(snapshot/area) for area in ('config','data')}

    def recover(self, phase, label, saved, expected, cred, shared):
        snapshot, document = saved
        plan, pair = self.plan(phase, label, restore=snapshot)
        need(all(previous.tree_manifest(Path(path)) == document[area] for area, path in plan['roots'].items()),
             'Independent recovery did not reproduce snapshot bytes')
        self.start(pair)
        need(self.content(plan, pair, cred, phase, label, shared) == expected, 'Recovered application fixture changed')
        return plan, pair

    def run(self):
        self.runtime.mark('source-baseline')
        original, source = self.plan('before','source')
        credential = fixtures.new_credentials(self.roles)
        fixtures.prepare(original, credential)
        shared = previous.shared_storage_exercise(Path(original['roots']['data'])) if original['shared_data'] else None
        self.start(source)
        self.seed_seerr(original, source)
        expected = self.content(original, source, credential, 'before', 'original', shared, seed=True)
        saved = self.snapshot(original, source, 'original-backup')
        self.checks.extend(('baseline-application-state','stopped-pre-upgrade-backup'))
        old_rows = self.runtime.bind_images(source)
        restrictions = {role:static_container(row) for role,row in old_rows.items()}
        candidate = self.runtime.candidate(source, {role:role for role in self.roles})
        self.runtime.mark('candidate-upgrade')
        self.start(candidate, restrictions, old_rows)
        need(self.content(original, candidate, credential, 'after', 'upgraded', shared) == expected,
             'Upgraded application settings changed')
        self.runtime.compose(candidate, 'stop', '--timeout', '60', timeout=180)
        self.start(candidate, restrictions, old_rows)
        need(self.content(original, candidate, credential, 'after', 'upgraded-restart', shared) == expected,
             'Candidate restart lost state')
        self.runtime.down(candidate)
        need(self.snapshot_manifest(saved[0]) == saved[1], 'Original backup changed during upgrade')
        self.checks.extend(('restrictions-preserved','original-state-after-upgrade-and-restart'))
        self.runtime.mark('recover-original')
        _, recovered = self.recover('before', 'recovered-old', saved, expected, credential, shared)
        self.runtime.down(recovered)
        self.checks.append('fresh-root-original-image-recovery')
        self.runtime.mark('fresh-candidate')
        fresh, new_pair = self.plan('after', 'fresh')
        candidate_cred = fixtures.new_credentials(self.roles)
        fixtures.prepare(fresh, candidate_cred)
        new_shared = previous.shared_storage_exercise(Path(fresh['roots']['data'])) if fresh['shared_data'] else None
        self.start(new_pair)
        self.seed_seerr(fresh, new_pair)
        fresh_content = self.content(fresh, new_pair, candidate_cred, 'after', 'candidate-fresh', new_shared, seed=True)
        new_saved = self.snapshot(fresh, new_pair, 'candidate-backup')
        self.runtime.down(new_pair)
        restored, end_pair = self.recover('after','recovered-candidate',new_saved,fresh_content,candidate_cred,new_shared)
        self.runtime.compose(end_pair,'stop','--timeout','60',timeout=180)
        self.start(end_pair)
        need(self.content(restored,end_pair,candidate_cred,'after','recovered-restart',new_shared)==fresh_content,
             'Candidate recovery lost details after restart')
        self.checks.extend(('fresh-candidate-consistent-backup','independent-candidate-restore-and-restart'))
        return self.checks, self.details


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=(*GROUPS, *SPECIAL), required=True)
    parser.add_argument('--controller-sha', required=True)
    parser.add_argument('--work-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    runtime = MediaRuntime.__new__(MediaRuntime)
    try:
        data = policy()
        selected = selected_images(args.profile, data)
        MediaRuntime.__init__(runtime, args, selected)
        if args.profile != 'browser':
            runtime.probe_image = probe_image(ROOT)
            runtime.pull(runtime.probe_image)
        try:
            if args.profile in SPECIAL:
                from security.media_images.helpers import exercise
                checks, details = exercise(runtime, data)
            else:
                checks, details = MediaLifecycle(runtime,data).run()
        except Exception:
            try:
                runtime.failure_diagnostics()
            except Exception:
                print('Sanitized service status unavailable', flush=True)
            raise
        finally:
            runtime.cleanup()
            need(not runtime.text(['docker','ps','-aq']), 'Disposable engine still has containers')
        checks.append('owned-resources-cleaned')
        runtime.initialize_scans()
        runtime.prepare_scanner()
        for key in runtime.scan_keys:
            runtime.scan(key)
            write_private(args.output.with_name(f'{args.profile}-{key}-sbom.json'), runtime.sboms[key])
        proof = {'kind':'homelab-media-image-proof', 'controller_commit':args.controller_sha, 'profile':args.profile,
                 'checks':checks, 'details':details, 'platform':'linux/amd64', 'image_inputs':runtime.image_inputs,
                 'contexts':runtime.contexts, 'scans':runtime.scans, 'frozen_databases':runtime.database,
                 'live_services_changed':False, 'production_data_used':False, 'stable_production_approval':False}
        write_private(args.output, proof)
        print(json.dumps({'profile':args.profile, 'checks':checks}), flush=True)
    except Exception as error:
        positions = traceback.extract_tb(error.__traceback__)
        static = {node.args[1].value for path in HERE.glob('*.py')
                  for node in ast.walk(ast.parse(path.read_text(encoding='utf-8')))
                  if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='need'
                  and len(node.args)>1 and isinstance(node.args[1],ast.Constant)
                  and isinstance(node.args[1].value,str)}
        allowed = str(error) in static or re.fullmatch(r'Unexpected local API status [1-5][0-9][0-9]',str(error))
        proof = {'kind':'homelab-media-image-failure','controller_commit':args.controller_sha,'profile':args.profile,
                 'stage':getattr(runtime,'stage','initialize'),'error':type(error).__name__,
                 'safe_reason':str(error) if allowed else None,
                 'locations':[f'{Path(frame.filename).name}:{frame.lineno}:{frame.name}' for frame in positions
                              if Path(frame.filename).is_relative_to(ROOT)]}
        write_private(args.output, proof)
        print(json.dumps(proof), file=sys.stderr)
        raise SystemExit(2)


if __name__ == '__main__':
    main()
