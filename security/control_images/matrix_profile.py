"""Matrix upgrades with a real room, authenticated media and identity recovery."""
import hashlib
import json
import os
from pathlib import Path
import re
import uuid

from homelab import matrix
from homelab.config import need
from security.control_images.stateful import refused
from security.control_images.trial import free_port
from tools import matrix_trial
from tools.stateful_security_trial import static_container


def exercise(runtime, *, helper_rebuild=False):
    checks = []
    details = {'version_observations': []}
    synapse_port, element_port = free_port(), free_port()
    while synapse_port == element_port:
        element_port = free_port()
    base = f'http://127.0.0.1:{synapse_port}'
    browser = f'http://127.0.0.1:{element_port}'
    uid_env = {'UID': str(os.getuid()), 'GID': str(os.getgid())}
    compose_for = matrix.compose
    load_images = matrix.load_images
    old_run = matrix_trial.run
    phases = {}
    generation_image = None

    def versions(phase):
        return matrix.load_images() if phase == 'before' and not helper_rebuild else runtime.selected['matrix_images']

    def compose(plan):
        is_candidate = plan['images']['synapse']['image'] == runtime.selected['after']['synapse']
        if is_candidate:
            matrix.load_images = lambda: runtime.selected['matrix_images']
        try:
            spec = compose_for(plan)
        finally:
            matrix.load_images = load_images
        spec['services']['synapse']['environment'].update(uid_env)
        if helper_rebuild:
            for role, service in spec['services'].items():
                need(service['image'] == runtime.selected['after'][role], 'Matrix publisher drift')
                service['image'] = runtime.actual[phases[plan['installation_id']]][role]
        return spec

    def run(arguments, *, input_bytes=None, check=True, timeout=300):
        if arguments[:2] == ['docker', 'run'] and arguments[-1] == 'generate':
            if helper_rebuild:
                need(arguments[-2] == runtime.selected['after']['synapse'] and generation_image,
                     'Unbound Matrix generator')
                arguments[-2] = generation_image
            flags = ['--network', 'none']
            for key, value in uid_env.items():
                flags.extend(('-e', key + '=' + value))
            arguments = arguments[:2] + flags + arguments[2:]
        return runtime.run(arguments, data=input_bytes, check=check, timeout=timeout)

    matrix.compose = compose
    matrix_trial.run = run
    try:
        def plan_for(phase, label):
            selection = matrix.load_selection()
            selection.update({
                'installation_id': 'hl-matrix-' + uuid.uuid4().hex[:12],
                'target_platform': 'linux', 'architecture': 'amd64',
                'state_root': str(runtime.work / label), 'media_root': str(runtime.work / (label + '-media')),
                'server_name': matrix_trial.SERVER_NAME,
                'public_base_url': 'https://matrix-recovery.invalid/', 'element_base_url': 'https://element-recovery.invalid/',
                'ports': {'synapse': synapse_port, 'element': element_port},
            })
            plan = matrix.make_plan(selection, versions(phase))
            phases[plan['installation_id']] = phase
            pair = Path(plan['paths']['state']) / 'compose.json', plan['installation_id']
            runtime.register(*pair)
            return plan, pair

        def auth_content(plan, pair, password, expected, phase):
            rows = runtime.bind_images(pair)
            runtime.wait(pair)
            matrix_trial.wait_http(base + '/health')
            matrix_trial.wait_http(browser + '/')
            element = matrix_trial.api('GET', browser + '/config.json')
            need(element['default_server_config']['m.homeserver'] ==
                 {'base_url': base, 'server_name': matrix_trial.SERVER_NAME}
                 and element.get('disable_guests') is True, 'Element local homeserver policy changed')
            whoami = base + '/_matrix/client/v3/account/whoami'
            refused(lambda: matrix_trial.api('GET', whoami), (401, 403))
            token = matrix_trial.login(base, password)['access_token']
            who = matrix_trial.api('GET', whoami, token=token)
            need(who['user_id'] == f'@{matrix_trial.USERNAME}:{matrix_trial.SERVER_NAME}', 'Matrix account identity changed')
            content = matrix_trial.create_content(base, token) if expected is None else expected
            matrix_trial.verify_event(base, token, content['room_id'], content['event_id'])
            matrix_trial.verify_media(base, token, content['content_uri'])
            server = runtime.text(['docker', 'exec', rows['synapse']['Id'], 'python', '-c',
                                   'import synapse; print(synapse.__version__)'])
            web = runtime.text(['docker', 'exec', rows['element']['Id'], 'sed', '-n', '1p', '/app/version']).removeprefix('v')
            pg = runtime.text(['docker', 'exec', rows['database']['Id'], 'psql', '-U', 'synapse', '-d', 'synapse',
                               '-Atc', 'SHOW server_version'])
            expected_versions = versions(phase)
            need(server == expected_versions['synapse']['version'] and web == expected_versions['element']['version']
                 and re.match(r'^15\.\d+(?:\s|$)', pg) is not None, 'Matrix application or database version mismatch')
            details['version_observations'].append({'copy': Path(plan['paths']['state']).name, 'phase': phase,
                                                    'synapse': server, 'element': web, 'postgres': pg})
            if helper_rebuild:
                details['version_observations'][-1]['images'] = {k: v['Image'] for k, v in rows.items()}
            key = Path(plan['paths']['state']) / 'synapse' / (matrix_trial.SERVER_NAME + '.signing.key')
            return content, matrix_trial.key_sha256(key)

        def seed(phase, label, password):
            nonlocal generation_image
            import secrets
            plan, pair = plan_for(phase, label)
            if helper_rebuild:
                generation_image = runtime.actual[phase]['synapse']
            registration_secret = secrets.token_hex(32)
            matrix_trial.write_runtime(plan, secrets.token_hex(24), registration_secret,
                                       secrets.token_hex(32), secrets.token_hex(32))
            # Only public synthetic client URL/branding is read by nginx workers.
            (pair[0].parent / 'element' / 'config.json').chmod(0o644)
            runtime.compose(pair, 'up', '-d', '--no-build', '--pull', 'never', timeout=500)
            runtime.wait(pair)
            matrix_trial.wait_http(base + '/health')
            matrix_trial.register(base, registration_secret, password)
            content, identity = auth_content(plan, pair, password, None, phase)
            return plan, pair, content, identity

        def backup(plan, pair, label):
            target = runtime.work / label
            manifest = matrix_trial.copy_recovery_set(plan, pair[1], target)
            need(all((target / file).is_file() and hashlib.sha256((target / file).read_bytes()).hexdigest() == sha
                     for file, sha in manifest['files'].items()), 'Matrix backup bytes changed')
            return target, manifest

        def recovery(phase, label, snapshot, password, content, identity):
            plan, pair = plan_for(phase, label)
            matrix_trial.restore_files(snapshot, plan)
            (pair[0].parent / 'element' / 'config.json').chmod(0o644)
            matrix_trial.restore_database(plan, pair[1], snapshot / 'database.dump')
            runtime.compose(pair, 'up', '-d', 'synapse', 'element', timeout=500)
            need(auth_content(plan, pair, password, content, phase)[1] == identity, 'Matrix recovered signing key changed')
            return plan, pair

        import secrets
        password = 'Aa9-' + secrets.token_hex(20)
        runtime.mark('baseline-authentication-and-content')
        plan, pair, original, identity = seed('before', 'source', password)
        checks.append('baseline-authentication-and-content')
        runtime.mark('quiesced-original-backup')
        snapshot, manifest = backup(plan, pair, 'original-backup')
        stable = (snapshot / 'manifest.json').read_bytes()
        details['original_backup_manifest_sha256'] = hashlib.sha256(stable).hexdigest()
        runtime.compose(pair, 'stop', timeout=180)
        original_rows = runtime.bind_images(pair)
        reference = {role: static_container(row) for role, row in original_rows.items()}
        checks.append('quiesced-original-backup')
        runtime.mark('upgrade-original-authentication-and-content')
        candidate = runtime.candidate(pair, {role: role for role in original_rows})
        runtime.compose(candidate, 'up', '-d', '--no-build', '--pull', 'never', timeout=600)
        runtime.wait(candidate)
        runtime.bind_images(candidate, reference, original_rows)
        need(auth_content(plan, candidate, password, original, 'after')[1] == identity, 'Upgraded Matrix signing key changed')
        checks.extend(('candidate-preserves-runtime-restrictions', 'upgrade-original-authentication-and-content'))
        runtime.compose(candidate, 'stop', timeout=180)
        need(not any(row['State']['Running'] for row in runtime.rows(candidate).values()), 'Matrix controlled outage incomplete')
        runtime.compose(candidate, 'up', '-d', '--pull', 'never', '--no-build', timeout=500)
        need(auth_content(plan, candidate, password, original, 'after')[1] == identity, 'Matrix restarted signing key changed')
        runtime.down(candidate)
        checks.append('candidate-outage-and-restart-persistence')
        need((snapshot / 'manifest.json').read_bytes() == stable and all(
            hashlib.sha256((snapshot / path).read_bytes()).hexdigest() == sha
            for path, sha in manifest['files'].items()), 'Original Matrix backup changed')
        runtime.mark('independent-original-image-recovery')
        _, recovered = recovery('before', 'old-recovered', snapshot, password, original, identity)
        runtime.down(recovered)
        checks.append('independent-original-image-recovery')
        runtime.mark('candidate-fresh-install-and-backup')
        another = 'Aa9-' + secrets.token_hex(20)
        fresh, fresh_pair, content, fresh_identity = seed('after', 'fresh', another)
        candidate_backup, _ = backup(fresh, fresh_pair, 'candidate-backup')
        runtime.down(fresh_pair)
        checks.append('candidate-fresh-install-and-backup')
        runtime.mark('independent-candidate-recovery')
        current, current_pair = recovery('after', 'candidate-recovered', candidate_backup, another, content, fresh_identity)
        runtime.compose(current_pair, 'stop', timeout=180)
        runtime.compose(current_pair, 'up', '-d', '--pull', 'never', '--no-build', timeout=500)
        need(auth_content(current, current_pair, another, content, 'after')[1] == fresh_identity,
             'Matrix candidate recovery restart changed identity')
        checks.append('independent-candidate-recovery-and-restart')
        details.update({'signing_identity_preserved': True, 'authenticated_media_and_room': True,
                        'federation_tested': False, 'turn_tested': False, 'client_e2ee_tested': False})
        return checks, details
    finally:
        matrix.compose = compose_for
        matrix_trial.run = old_run
