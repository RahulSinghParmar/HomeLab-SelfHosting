"""Application-specific evidence using the current reusable storage adapters."""
import hashlib
import io
import json
from pathlib import Path
import re
import secrets
import ssl
import tarfile
import tempfile
import subprocess
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

from homelab.config import ConfigError, need
from homelab.kuma import recovery_archive
from homelab.privatefs import read_private
from security.control_images.trial import eventually, free_port
from tools.stateful_security_trial import static_container

PDF_MARKER = b'HomeLab synthetic utility recovery marker\n'


def start_with_private_restore(runtime, module, plan, pair):
    """Restore root-owned container data while keeping the host backup private."""
    if not plan['recovery'] or runtime.profile not in ('beszel', 'stirling'):
        runtime.start(module, plan)
        return
    original_docker = module.docker
    backup = Path(plan['recovery']['path'])
    targets = module.TARGETS if runtime.profile == 'beszel' else module.AREAS
    manifest = module.verify_backup(backup)
    need(module.digest(manifest) == plan['recovery']['manifest_id'], 'Restore backup identity changed')

    def docker(arguments, **options):
        if len(arguments) != 3 or arguments[0] != 'cp':
            return original_docker(arguments, **options)
        source, destination = arguments[1:]
        roles = [role for role in targets if source == str(backup / role) + '/.']
        need(len(roles) == 1, 'Unexpected owned restore source')
        role = roles[0]
        container, path = destination.split(':', 1)
        rows = runtime.bind_images(pair)
        service = role if runtime.profile == 'beszel' else 'stirling'
        row = rows[service]
        need(row['Id'] == container and row['State']['Status'] == 'created' and path == targets[role] + '/'
             and options.get('context') == plan['runtime']['context'], 'Restore requires an exact never-started container')
        with tempfile.TemporaryFile() as stream:
            recovery_archive(backup / role, stream)
            stream.seek(0)
            result = subprocess.run(['docker', '--context', options['context'], 'cp', '-a', '-', destination],
                                    stdin=stream, env=runtime.env, capture_output=True, timeout=180)
            need(result.returncode == 0, 'Root-owned private recovery stream failed')
        return ''

    module.docker = docker
    try:
        runtime.start(module, plan)
    finally:
        module.docker = original_docker
    need(module.digest(module.verify_backup(backup)) == plan['recovery']['manifest_id'],
         'Restore changed private backup content')


def refused(call, statuses):
    try:
        call()
    except HTTPError as error:
        if error.code in statuses:
            return
        raise
    except ValueError as error:
        if isinstance(error.__cause__, HTTPError) and error.__cause__.code in statuses:
            return
        raise
    raise ConfigError('Anonymous or invalid credential request was accepted')


def kuma_probe(runtime, module, plan, rows, action):
    payload = {**read_private(Path(plan['root']) / 'credentials.json'), 'action': action}
    helper = (module.MODULE / 'seed.cjs').read_text(encoding='utf-8')
    # A single wrong-password login confirms that authentication is enforced.
    login = "        await call('login', {username: request.username, password: request.password, token: ''});"
    rejected = """
        let wrong = await new Promise(resolve => socket.timeout(12000).emit('login',
            {username: request.username, password: request.password + '-invalid', token: ''},
            (error, result) => resolve(!error && result?.ok === false)));
        if (!wrong) throw new Error('invalid credentials were not rejected');
"""
    need(helper.count(login) == 1, 'Kuma authentication helper changed')
    # Only the explicit baseline/candidate fixture seed performs the failed login.
    # Repeated monitor polling must not trigger authentication rate limits.
    if action == 'seed':
        helper = helper.replace(login, rejected + login)
    response = runtime.run(['docker', 'exec', '-i', rows['kuma']['Id'], 'node', '-e', helper],
                           data=json.dumps(payload).encode(), check=False)
    need(response.returncode == 0, 'Synthetic Kuma login or monitor operation failed')
    result = json.loads(response.stdout)
    if action != 'seed':
        need(result['monitor_count'] == 2 and result['selected_public_monitor_count'] == 1
             and all(row['heartbeat_count'] and row['latest_status'] == 1 for row in result['monitors']),
             'Monitor or heartbeat evidence unavailable')
    return tuple(row['id'] for row in result['monitors'])


def portainer_probe(runtime, module, plan, rows):
    captured = runtime.run(['docker', 'cp', rows['portainer']['Id'] + ':/data/certs/cert.pem', '-']).stdout
    need(len(captured) <= 1024 * 1024, 'Oversized owned certificate archive')
    with tarfile.open(fileobj=io.BytesIO(captured)) as archive:
        members = archive.getmembers()
        need(len(members) == 1 and members[0].isfile() and Path(members[0].name).name == 'cert.pem'
             and members[0].size < 65536, 'Malformed owned certificate archive')
        pem = archive.extractfile(members[0]).read().decode('ascii')
    fingerprint = hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.load_verify_locations(cadata=pem)
    need(context.verify_mode == ssl.CERT_REQUIRED, 'Portainer TLS verification is required')
    bad = module.PinnedHTTPSConnection('127.0.0.1', plan['port'], context=context, expected_digest='0' * 64, timeout=10)
    try:
        bad.connect()
    except ssl.SSLCertVerificationError as error:
        need('pin mismatch' in str(error), 'Portainer wrong pin did not reach peer verification')
    else:
        raise ConfigError('Portainer accepted a wrong certificate pin')
    finally:
        bad.close()
    # The caller has already checked the exact Compose labels and image IDs.
    # Keep the same verified API client while using the inspected trial container.
    previous = module.owned_tls
    module.owned_tls = lambda target: (context, fingerprint) if target == plan else previous(target)
    try:
        module.api(plan, '/api/endpoints', expected=(401, 403))
        token = module.authenticated(plan)
        _, endpoints = module.api(plan, '/api/endpoints', token=token)
        need(len(endpoints) == 1 and endpoints[0]['URL'] == 'tcp://engine:2375', 'Unexpected Docker endpoint')
        eid = endpoints[0]['Id']
        _, info = module.api(plan, f'/api/endpoints/{eid}/docker/info', token=token)
        need(info['Containers'] == 0 and 'ServerVersion' in info, 'Expected only the empty nested engine')
        _, status = module.api(plan, '/api/status')
        return {'endpoint': eid, 'portainer_version': status['Version'], 'engine_version': info['ServerVersion']}
    finally:
        module.owned_tls = previous


def stirling_probe(module, plan, key):
    source = module.synthetic_pdf()
    boundary, data = module.multipart_rotation(source)
    url = f"http://127.0.0.1:{plan['port']}/api/v1/general/rotate-pdf"
    opener = build_opener(ProxyHandler({}), module.NoRedirect())
    headers = {'Content-Type': 'multipart/form-data; boundary=' + boundary}
    refused(lambda: opener.open(Request(url, data, headers={**headers, 'X-API-KEY': 'invalid'}, method='POST'),
                                timeout=20), (401, 403))
    with opener.open(Request(url, data, headers={**headers, 'X-API-KEY': key}, method='POST'), timeout=45) as response:
        pdf = response.read(2_000_001)
        need(response.status == 200 and response.headers.get_content_type() == 'application/pdf',
             'Authenticated Stirling PDF response invalid')
    need(pdf.startswith(b'%PDF-') and len(pdf) <= 2_000_000 and b'%%EOF' in pdf[-1024:]
         and re.search(rb'/Rotate\s+90\b', module.pdf_syntax(pdf)), 'Expected verified PDF rotation')


def exercise(runtime):
    name = runtime.profile
    before, after = (runtime.controller_for(phase) for phase in ('before', 'after'))
    checks = []
    details = {}
    api_key = secrets.token_urlsafe(36) if name == 'stirling' else None
    if name == 'stirling':
        password = 'T9-' + secrets.token_urlsafe(36)
        def enable_authentication(module):
            original = module.compose
            def compose(plan, owner):
                spec = original(plan, owner)
                spec['services']['stirling']['environment'].update({
                    'SECURITY_ENABLELOGIN': 'true', 'SECURITY_CUSTOMGLOBALAPIKEY': api_key,
                    'SECURITY_INITIALLOGIN_USERNAME': 'trial-admin',
                    'SECURITY_INITIALLOGIN_PASSWORD': password,
                    # The 2.14.2 launcher reads these as root after assigning
                    # configs to the app user. Supply the same publisher values
                    # explicitly so startup does not need to read private YAML.
                    'PROCESS_EXECUTOR_AUTO_UNO_SERVER': 'true',
                    'PROCESS_EXECUTOR_SESSION_LIMIT_LIBRE_OFFICE_SESSION_LIMIT': '1',
                    'PROCESS_EXECUTOR_TIMEOUT_MINUTES_LIBRE_OFFICETIMEOUT_MINUTES': '30',
                })
                return spec
            module.compose = compose
        for module in (before, after):
            enable_authentication(module)

    def plan_for(module, label, backup=None):
        path = runtime.work / label
        extra = (module.GRANT,) if name == 'portainer' else ()
        plan = module.make_plan(path, free_port(), runtime.runtime, *extra, backup=backup)
        pair = runtime.pair(module, plan)
        runtime.register(*pair)
        start_with_private_restore(runtime, module, plan, pair)
        return plan, pair

    def inspect(module, plan, pair, *, seed=False, expected=None):
        rows = runtime.bind_images(pair) if not (name == 'beszel' and seed) else None
        if name == 'beszel':
            if seed:
                eventually(lambda: module.api(plan, '/api/beszel/first-run'))
                module.operate(plan, 'seed', plan['plan_id'])
                runtime.bind_images(pair)
            def read_metrics():
                credentials = read_private(Path(plan['root']) / 'credentials.json')
                token, user = module.login(plan, credentials)
                value = module.metrics(plan, token, user)
                need(value['history_count'] > 0 and value['metric_fields'], 'Paired agent metric history unavailable')
                system = module.systems(plan, token, user)[0]['id']
                record = expected['record'] if expected else value['latest_record_id']
                need(re.fullmatch(r'[a-z0-9]{15}', record), 'Unexpected metric record identity')
                query = urlencode({'perPage': '1', 'filter': f'id = "{record}"'})
                matched = module.api(plan, '/api/collections/system_stats/records?' + query, token=token)
                need(len(matched['items']) == 1 and matched['items'][0]['id'] == record,
                     'Recorded metric no longer appears in the authorized history')
                old = matched['items'][0]
                need(old.get('system') == system and old.get('stats'), 'Recorded metric was lost')
                return {'system': system, 'record': record, 'metric_sha256': module.digest(old['stats'])}
            result = eventually(read_metrics, 225)
            refused(lambda: module.login(plan, {'email': module.EMAIL, 'password': 'invalid-fixture-password'}),
                    (400, 401, 403))
            return result
        if name == 'kuma':
            eventually(lambda: opener_status(plan, '/'))
            if seed:
                kuma_probe(runtime, module, plan, rows, 'seed')
            return eventually(lambda: kuma_probe(runtime, module, plan, rows, 'inspect-monitors'))
        if name == 'portainer':
            result = eventually(lambda: portainer_probe(runtime, module, plan, rows))
            if seed:
                module.exercise(plan, plan['plan_id'])
            return result
        if seed:
            marker = runtime.work / 'pdf-marker.txt'
            marker.write_bytes(PDF_MARKER)
            marker.chmod(0o644)
            runtime.text(['docker', 'cp', marker, rows['stirling']['Id'] + ':/customFiles/blueprint-marker.txt'])
        eventually(lambda: stirling_probe(module, plan, api_key), 180)
        observed = runtime.run(['docker', 'exec', '--user', '1001:1001', rows['stirling']['Id'],
                                'cat', '/customFiles/blueprint-marker.txt']).stdout
        need(observed == PDF_MARKER, 'Stored PDF utility configuration marker was lost')
        return {'rotation': 90, 'stored_marker_sha256': hashlib.sha256(observed).hexdigest()}

    def compare(result, original):
        if name == 'portainer':
            need(result['endpoint'] == original['endpoint'], 'Portainer endpoint identity changed')
        else:
            need(result == original, 'Original synthetic content changed')

    runtime.mark('baseline-authentication-and-content')
    plan, pair = plan_for(before, 'source')
    original = inspect(before, plan, pair, seed=True)
    checks.append('baseline-authentication-and-content')
    runtime.mark('quiesced-original-backup')
    runtime.stop(before, plan)
    baseline_backup = runtime.work / 'original-backup'
    before.backup(plan, baseline_backup, plan['plan_id'])
    before.verify_backup(baseline_backup)
    stable_bytes = (baseline_backup / 'manifest.json').read_bytes()
    checks.append('quiesced-original-backup')
    original_rows = runtime.bind_images(pair)
    reference = {role: static_container(row) for role, row in original_rows.items()}
    mapping = {'kuma': {'kuma': 'kuma', 'fixture': 'kuma'}}.get(name, {role: role for role in original_rows})
    upgraded = runtime.candidate(pair, mapping)
    runtime.mark('upgrade-original-authentication-and-content')
    runtime.compose(upgraded, 'up', '-d', '--pull', 'never', '--no-build', timeout=600)
    runtime.wait(upgraded)
    runtime.bind_images(upgraded, reference, original_rows)
    updated = inspect(before, plan, upgraded, expected=original)
    compare(updated, original)
    if name == 'portainer':
        need(updated['portainer_version'] == runtime.selected['candidate_version']
             and updated['engine_version'].startswith('29.'), 'Unexpected upgraded Portainer or engine version')
        details['observed_upgrade_versions'] = updated
    checks.extend(('candidate-preserves-runtime-restrictions', 'upgrade-original-authentication-and-content'))
    runtime.compose(upgraded, 'stop', '--timeout', '45', timeout=180)
    need(not any(row['State']['Running'] for row in runtime.rows(upgraded).values()), 'Controlled outage incomplete')
    runtime.compose(upgraded, 'up', '-d', '--pull', 'never', '--no-build', timeout=600)
    runtime.wait(upgraded)
    compare(inspect(before, plan, upgraded, expected=original), original)
    runtime.down(upgraded)
    checks.append('candidate-outage-and-restart-persistence')
    need((baseline_backup / 'manifest.json').read_bytes() == stable_bytes, 'Original backup manifest changed')
    before.verify_backup(baseline_backup)
    details['original_backup_manifest_sha256'] = hashlib.sha256(stable_bytes).hexdigest()
    runtime.mark('independent-original-image-recovery')
    recovered, recovered_pair = plan_for(before, 'old-recovered', baseline_backup)
    compare(inspect(before, recovered, recovered_pair, expected=original), original)
    runtime.down(recovered_pair)
    checks.append('independent-original-image-recovery')
    runtime.mark('candidate-fresh-install-and-backup')
    fresh, fresh_pair = plan_for(after, 'fresh')
    candidate_content = inspect(after, fresh, fresh_pair, seed=True)
    runtime.stop(after, fresh)
    candidate_backup = runtime.work / 'candidate-backup'
    after.backup(fresh, candidate_backup, fresh['plan_id'])
    after.verify_backup(candidate_backup)
    runtime.down(fresh_pair)
    checks.append('candidate-fresh-install-and-backup')
    runtime.mark('independent-candidate-recovery')
    current, current_pair = plan_for(after, 'candidate-recovered', candidate_backup)
    compare(inspect(after, current, current_pair, expected=candidate_content), candidate_content)
    runtime.compose(current_pair, 'restart', timeout=180)
    compare(inspect(after, current, current_pair, expected=candidate_content), candidate_content)
    checks.append('independent-candidate-recovery-and-restart')
    return checks, details


def opener_status(plan, path):
    with build_opener(ProxyHandler({})).open(f"http://127.0.0.1:{plan['port']}{path}", timeout=5) as response:
        need(response.status == 200, 'HTTP application is not ready')
