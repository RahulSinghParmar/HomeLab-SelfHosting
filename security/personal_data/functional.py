"""Nonempty application, same-major database and independent-root recovery trials."""
import copy
import json
from pathlib import Path
import re
import urllib.request
from homelab.config import need
from homelab.privatefs import create_private_directory, read_private
from security.personal_data.policy import digest, OVERLAYS, SERVICE_KEYS, TARGET_PATCHES
from tools.stateful_security_trial import handoff, static_container, compose_literal

CHECKS = {'baseline-nonempty-content', 'baseline-application-and-database-versions',
          'application-consistent-pre-upgrade-backup', 'explicit-reviewed-image-handoff',
          'candidate-application-and-database-versions', 'runtime-restrictions-and-authoritative-storage-preserved',
          'upgraded-original-content', 'upgraded-restart-persistence', 'controlled-candidate-outage',
          'original-backup-unchanged', 'fresh-root-original-version-content-recovery', 'old-recovery-restart-persistence',
          'candidate-fresh-install-content', 'candidate-consistent-backup',
          'candidate-independent-content-recovery', 'candidate-recovery-restart-persistence',
          'unrelated-reference-unchanged', 'owned-containers-volumes-networks-cleaned'}

def candidate_spec(name, original, published, effective, *, package_only=False):
    mapping = SERVICE_KEYS.get(name, {role:role for role in original['services']})
    need(set(mapping) == set(original['services']), 'Every application and helper service must be covered')
    if package_only:
        need(name in TARGET_PATCHES, 'Unknown package patch profile')
        patched = TARGET_PATCHES[name]['role']
        result = copy.deepcopy(original)
        for service, role in mapping.items():
            candidate = effective[role]
            if role == patched:
                need(re.fullmatch(r'sha256:[a-f0-9]{64}', candidate), 'Patched application image ID missing')
                result['services'][service]['image'] = candidate
            else:
                need(candidate == original['services'][service]['image'], 'Package trial changed a supporting service')
        return result
    result = handoff(original, {role:published[key] for role,key in mapping.items()})
    allowed = set(OVERLAYS[name]) | ({'app'} if name=='nextcloud' else set())
    for role, key in mapping.items():
        selected = effective.get(key, published[key])
        if selected != published[key]:
            need(key in allowed and re.fullmatch(r'sha256:[a-f0-9]{64}',selected), 'Unreviewed custom runtime output')
            result['services'][role]['image'] = selected
    if name == 'nextcloud': need(result['services']['app']['image'].startswith('sha256:'), 'Actual rebuilt Nextcloud output required')
    return result


def derived_reference(reference, old, new):
    """Only an explicitly selected derived search path may differ; no broad normalizer."""
    if isinstance(reference, dict): return {k: derived_reference(v, old, new) for k, v in reference.items()}
    if isinstance(reference, list): return [derived_reference(v, old, new) for v in reference]
    if isinstance(reference, str):
        if reference == old: return new
        if reference.startswith(old+':'): return new+reference[len(old):]
    return reference


def postgres_observation(payload, family):
    value = json.loads(payload)
    need(isinstance(value,dict) and set(value)=={'version','extensions'} and isinstance(value['version'],str)
         and value['version'].startswith(family+'.') and isinstance(value['extensions'],dict),
         'PostgreSQL major family changed')
    need(all(isinstance(key,str) and isinstance(version,str) for key,version in value['extensions'].items()),
         'PostgreSQL extension version evidence missing')
    return value


class Functional:
    def __init__(self, runtime):
        self.r = runtime; self.name = runtime.profile; self.checks = []; self.details = {'versions': {}, 'databases': {}}
        self.selected = runtime.selected

    def passed(self, name):
        need(name in CHECKS and name not in self.checks, 'Unexpected or duplicate application check')
        self.checks.append(name)

    def execute(self, container, *args, **kwargs):
        return self.r.text(['docker', 'exec', container, *args], **kwargs)

    def versions(self, module, plan, pair, phase):
        rows = self.r.rows(pair)
        role = {'immich': 'immich-server', 'paperless': 'paperless', 'affine': 'affine'}.get(self.name, 'app')
        app = rows[role]['Id']
        if self.name == 'nextcloud':
            value = json.loads(self.r.text(['docker', 'exec', '--user', '33:33', app, 'php', 'occ', 'status', '--output=json']))
            need(value['maintenance'] is False, 'Nextcloud maintenance mode remains active'); version = value['versionstring']
        elif self.name == 'immich':
            value = json.loads(module._request(plan, 'GET', '/server/version', expected=(200,))[1])
            version = '.'.join(str(value[key]) for key in ('major', 'minor', 'patch'))
        elif self.name == 'paperless':
            version = self.execute(app, 'python3', '-c', 'from paperless.version import __full_version_str__; print(__full_version_str__)')
        elif self.name == 'firefly':
            version = self.execute(app, 'php', '-r', 'require "vendor/autoload.php"; $app=require "bootstrap/app.php"; '
                                   '$kernel=$app->make(Illuminate\\Contracts\\Console\\Kernel::class); '
                                   '$kernel->bootstrap(); echo config("firefly.version");')
        elif self.name == 'vaultwarden':
            value = self.execute(app, '/vaultwarden', '--version'); version = re.search(r'vaultwarden\s+v?([0-9.]+)', value, re.I)[1]
        elif self.name == 'karakeep':
            version = self.execute(app, 'node', '-p', 'process.env.SERVER_VERSION').removeprefix('v')
        else:
            code = "const r=await fetch('http://127.0.0.1:3010/graphql',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({query:'{serverConfig{version}}'})});const d=await r.json();if(!d.data?.serverConfig?.version)process.exit(2);console.log(d.data.serverConfig.version);"
            version = self.execute(app, 'node', '--input-type=module', '-e', code).removeprefix('v')
        need(version == self.selected['versions'][phase], 'Actual application version differs from reviewed pair')
        self.details['versions'][phase] = version
        family = self.selected['database_family']
        if family:
            database = rows['postgres' if self.name == 'affine' else 'database']['Id']
            if self.name == 'firefly':
                script = 'export MYSQL_PWD="$(cat "$MYSQL_PASSWORD_FILE")"; exec mariadb -u "$MYSQL_USER" -D "$MYSQL_DATABASE" -N -e "SELECT VERSION();"'
                version = self.execute(database, 'sh', '-ec', script).splitlines()[0]
                need(version.startswith(family+'.'), 'Database major/minor family changed')
                observed = {'version': version, 'extensions': {}}
            else:
                # One result set also works with older psql clients, whose -c
                # multi-statement execution returns only the last result.
                script = '''export PGPASSWORD="${POSTGRES_PASSWORD:-}"; if [ -n "${POSTGRES_PASSWORD_FILE:-}" ]; then PGPASSWORD="$(cat "$POSTGRES_PASSWORD_FILE")"; export PGPASSWORD; fi; exec psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT json_build_object('version',current_setting('server_version'),'extensions',(SELECT json_object_agg(extname,extversion) FROM pg_extension));"'''
                observed = postgres_observation(self.execute(database, 'sh', '-ec', script),family)
                if self.name == 'affine': need('vector' in observed['extensions'], 'Required pgvector extension missing')
                if self.name == 'immich': need('vector' in observed['extensions'] and 'vchord' in observed['extensions'], 'Immich vector extensions missing')
            self.details['databases'][phase] = observed
        observation = {'phase': phase, 'installation': Path(plan['root']).parent.name,
                       'application': self.details['versions'][phase], 'database': self.details['databases'].get(phase)}
        if self.r.package_only:
            from security.personal_data.package_patch import observe
            observation.update(observe(self, rows, phase))
        self.details.setdefault('version_observations', []).append(observation)
        return version

    def evidence(self, module, plan, label, *, rebuild=False):
        root = Path(plan['root'])
        if self.name == 'immich':
            return module._fixture_evidence(plan, read_private(root/'credentials.json'))
        if self.name == 'nextcloud': return module.fixture_evidence(plan, read_private(root/'credentials.json'))
        if self.name == 'paperless': return module.content_inventory(plan)
        if self.name == 'firefly':
            auth = module._php_payload(plan, create_user=False); return module.fixture_inventory(plan, auth['token'])
        if self.name == 'affine':
            browser = module.browser_validate(plan, 'verify', read_private(root/'browser-fixture.json'), label)
            return {'sync': module.content_inventory(plan), 'browser': {k: browser[k] for k in ('workspace_id','doc_id','title_sha256','body_sha256')}}
        source = module.verify_backup(Path(plan['recovery']['path']))['browser'] if plan.get('recovery') else read_private(root/'browser-fixture.json')
        if self.name == 'vaultwarden':
            browser = module.browser_validate(plan, 'verify', source, label)
            return {k: browser[k] for k in ('item_id','title_sha256','body_sha256','attachment')}
        browser = module.browser_validate(plan, 'restore' if rebuild else 'verify', source, label)
        return {k: browser[k] for k in ('text_id','asset_id','asset_bookmark_id','title_sha256','body_sha256','asset')}

    def restart(self, pair):
        roles = [role for role in json.loads(pair[0].read_bytes())['services'] if role != 'migration']
        self.r.compose(pair, 'restart', *roles, timeout=300); self.r.wait(pair)

    def guard_handoff(self, pair, reference):
        rows = self.r.rows(pair); specification = json.loads(pair[0].read_bytes())
        need(set(rows) == set(specification['services']), 'Candidate service set changed')
        for role, row in rows.items():
            expected = reference[role]
            if self.name == 'karakeep' and role == 'search':
                expected = derived_reference(expected, self.old_search, self.new_search)
            need(static_container(row) == expected, 'Runtime restrictions or authoritative storage changed')
            spec = specification['services'][role]
            iid = json.loads(self.r.text(['docker', 'image', 'inspect', spec['image']]))[0]['Id']
            need(row['Image'] == iid and row['Config']['Image'] == spec['image'], 'Candidate image identity drift')
            need(all(key+'='+str(value).replace('$$','$') in row['Config']['Env'] for key,value in spec.get('environment',{}).items()),
                 'Explicit candidate environment changed')
            for key, config in (('command','Cmd'), ('entrypoint','Entrypoint')):
                if key in spec: need(row['Config'][config] == compose_literal(spec[key]), 'Candidate command changed')

    def upgrade_spec(self, original):
        return candidate_spec(self.name, original, self.selected['after'], self.r.actual['after'],
                              package_only=self.r.package_only)

    def run(self, probe=False):
        before = self.r.controllers['before']; after = self.r.controllers['after']
        reference, initial = self.r.reference()
        completed = False
        try:
            self.r.mark('baseline-nonempty-application')
            source = self.r.plan('before', 'source'); pair = self.r.pair(before, source)
            self.r.start(before, source); before.exercise(source, source['plan_id'])
            expected = self.evidence(before, source, 'baseline-read')
            self.versions(before, source, pair, 'before')
            self.passed('baseline-nonempty-content'); self.passed('baseline-application-and-database-versions')
            self.details['content_sha256'] = digest(json.dumps(expected, sort_keys=True).encode())
            if probe: return self.checks, self.details
            self.r.mark('consistent-pre-upgrade-backup')
            backup = self.r.work/'before-backup'; before.backup(source, backup, source['plan_id'])
            before.verify_backup(backup); manifest_hash = digest((backup/'manifest.json').read_bytes())
            self.passed('application-consistent-pre-upgrade-backup'); self.r.stop(before, source)
            original = json.loads(pair[0].read_bytes())
            references = {role: static_container(row) for role,row in self.r.rows(pair).items()}
            candidate = self.upgrade_spec(original)
            if self.name == 'karakeep':
                self.old_search = str(Path(source['root'])/'search'); target = self.r.work/'candidate-derived-search'
                create_private_directory(target); self.new_search = str(target)
                candidate['services']['search']['volumes'][0]['source'] = self.new_search
                self.details['derived_search_rebuilt_from_authoritative_bookmarks'] = True
            path = self.r.work/'candidate.compose.json'; path.write_text(json.dumps(candidate))
            upgraded = path, pair[1]; self.r.register(*upgraded)
            self.r.mark('explicit-candidate-upgrade')
            self.r.compose(upgraded, 'up', '-d', '--pull', 'never', '--no-build', timeout=900)
            self.r.wait(upgraded); self.guard_handoff(upgraded, references)
            self.passed('explicit-reviewed-image-handoff'); self.passed('runtime-restrictions-and-authoritative-storage-preserved')
            self.versions(before, source, upgraded, 'after'); self.passed('candidate-application-and-database-versions')
            need(self.evidence(before, source, 'upgraded-read', rebuild=self.name=='karakeep') == expected, 'Upgraded content differs from original')
            self.passed('upgraded-original-content')
            self.restart(upgraded); self.guard_handoff(upgraded, references)
            need(self.evidence(before, source, 'upgraded-restart') == expected, 'Upgraded restart lost content')
            self.passed('upgraded-restart-persistence')
            self.r.compose(upgraded, 'stop', '--timeout', '60', timeout=240)
            need(not any(row['State']['Running'] for row in self.r.rows(upgraded).values()), 'Candidate outage incomplete')
            self.passed('controlled-candidate-outage'); self.r.down(upgraded)
            need(digest((backup/'manifest.json').read_bytes()) == manifest_hash, 'Original backup manifest was changed')
            before.verify_backup(backup); self.passed('original-backup-unchanged')
            self.details['original_backup_manifest_sha256'] = manifest_hash
            self.r.mark('original-version-independent-recovery')
            recovered = self.r.plan('before', 'old-recovered', backup); recovered_pair = self.r.pair(before, recovered)
            self.r.start(before, recovered); self.versions(before, recovered, recovered_pair, 'before')
            need(self.evidence(before, recovered, 'old-recovered-read') == expected, 'Original-version recovery lost content')
            self.passed('fresh-root-original-version-content-recovery')
            self.restart(recovered_pair)
            need(self.evidence(before, recovered, 'old-recovered-restart') == expected, 'Old recovery restart lost content')
            self.passed('old-recovery-restart-persistence'); self.r.down(recovered_pair)
            self.r.mark('candidate-fresh-install-and-independent-recovery')
            fresh = self.r.plan('after', 'fresh-candidate'); fresh_pair = self.r.pair(after, fresh)
            self.r.start(after, fresh); after.exercise(fresh, fresh['plan_id'])
            fresh_expected = self.evidence(after, fresh, 'candidate-fresh-read'); self.versions(after, fresh, fresh_pair, 'after')
            self.passed('candidate-fresh-install-content')
            fresh_backup = self.r.work/'candidate-backup'; after.backup(fresh, fresh_backup, fresh['plan_id'])
            after.verify_backup(fresh_backup); self.passed('candidate-consistent-backup'); self.r.down(fresh_pair)
            current = self.r.plan('after', 'candidate-recovered', fresh_backup); current_pair = self.r.pair(after, current)
            self.r.start(after, current); self.versions(after, current, current_pair, 'after')
            need(self.evidence(after, current, 'candidate-recovered-read') == fresh_expected, 'Candidate independent recovery lost content')
            self.passed('candidate-independent-content-recovery'); self.restart(current_pair)
            need(self.evidence(after, current, 'candidate-recovered-restart') == fresh_expected, 'Candidate recovery restart lost content')
            self.passed('candidate-recovery-restart-persistence')
            need(self.r.reference_state(reference) == initial, 'Unrelated reference container changed')
            self.passed('unrelated-reference-unchanged'); completed = True
            return self.checks, self.details
        finally:
            self.r.cleanup()
            self.r.text(['docker', 'rm', '-f', reference])
            need(not self.r.text(['docker', 'ps', '-aq']), 'Owned test container remains')
            if completed: self.passed('owned-containers-volumes-networks-cleaned')
