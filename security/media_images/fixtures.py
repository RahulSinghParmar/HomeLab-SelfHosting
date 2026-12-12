"""Real local application checks without media discovery or providers."""
import hashlib
import json
from pathlib import Path
import re
import secrets
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, ProxyHandler, HTTPRedirectHandler, build_opener
from xml.etree import ElementTree as ET

from homelab.config import need
from security.control_images.trial import eventually

TITLE = 'HomeLab isolated recovery'
ARR = {'lidarr': 'v1', 'prowlarr': 'v1', 'radarr': 'v3', 'sonarr': 'v3'}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def call(port, route, *, method='GET', body=None, form=None, key=None, cookie=None, expected=(200,)):
    base = f'http://127.0.0.1:{port}'
    headers = {'Origin': base, 'Referer': base+'/'}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers['Content-Type'] = 'application/json'
    if form is not None:
        data = urlencode(form).encode()
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    if key:
        headers['X-Api-Key'] = key
    if cookie:
        headers['Cookie'] = cookie
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        response = opener.open(Request(base+route, data=data, headers=headers, method=method), timeout=20)
    except HTTPError as error:
        response = error
    with response:
        need(response.code in expected, f'Unexpected local API status {response.code}')
        data = response.read(1_000_001)
        need(len(data) <= 1_000_000, 'Local synthetic API response too large')
        return data, response.headers.get('Set-Cookie')


def value(*args, **kwargs):
    return json.loads(call(*args, **kwargs)[0])


def prepare(plan, credentials):
    root = Path(plan['roots']['config'])
    for role in plan['selected']:
        folder = root / role
        if role in ARR:
            xml = ET.Element('Config')
            for name, setting in {'ApiKey': credentials[role], 'AuthenticationMethod': 'Forms',
                                  'AuthenticationRequired': 'Enabled', 'InstanceName': TITLE,
                                  'LogLevel': 'Info', 'LaunchBrowser': 'False', 'AnalyticsEnabled': 'False',
                                  'UpdateAutomatically': 'False'}.items():
                ET.SubElement(xml, name).text = setting
            ET.ElementTree(xml).write(folder/'config.xml', encoding='utf-8')
        elif role == 'seerr':
            (folder/'settings.json').write_text(json.dumps({'main': {'applicationTitle': TITLE}}), encoding='utf-8')
        elif role == 'bazarr':
            (folder/'config').mkdir()
            (folder/'config/config.yaml').write_text(
                f'auth:\n  apikey: {credentials[role]}\ngeneral:\n  analytics_enabled: false\n  page_size: 50\n', encoding='utf-8')


def new_credentials(roles):
    return {role: secrets.token_hex(24) for role in roles}


def arr_probe(role, version, port, key, seed):
    base = '/api/' + ARR[role]
    route = base + '/system/status'
    call(port, route, expected=(401, 403))
    status = value(port, route, key=key)
    need(status['version'] == version and status['instanceName'] == TITLE, 'Servarr version or instance name differs')
    collection = base + ('/appprofile' if role == 'prowlarr' else '/qualityprofile')
    profiles = value(port, collection, key=key)
    if seed:
        need(isinstance(profiles, list) and profiles, 'No application profile available')
        item = profiles[0]
        item['name'] = TITLE
        call(port, f"{collection}/{item['id']}", method='PUT', body=item, key=key, expected=(200, 202))
        profiles = value(port, collection, key=key)
    matches = [profile['id'] for profile in profiles if profile['name'] == TITLE]
    need(len(matches) == 1, 'Persistent application profile missing')
    if role == 'prowlarr':
        need(value(port, base + '/indexer', key=key) == [], 'Unexpected configured indexer in fixture')
    return {'profile_id': matches[0], 'api_key_protected': True, 'instance_name_preserved': True}


def qbittorrent_probe(runtime, row, port, version, key, seed):
    call(port, '/api/v2/app/preferences', expected=(401, 403))
    password = key
    if seed:
        def temporary():
            data = runtime.text(['docker', 'logs', '--tail', '50', row['Id']])
            match = re.search(r'temporary password[^\r\n]*:\s*([A-Za-z0-9]+)', data, flags=re.I)
            need(match is not None, 'Temporary local qBittorrent password unavailable')
            return match[1]
        password = eventually(temporary, 45)

    def signin(candidate):
        result, header = call(port, '/api/v2/auth/login', method='POST',
                              form={'username':'admin', 'password':candidate})
        need(result == b'Ok.' and header and header.startswith('SID='), 'qBittorrent login failed')
        return header.split(';', 1)[0]

    cookie = signin(password)
    if seed:
        prefs = {'web_ui_password': key, 'save_path': '/data/downloads/blueprint',
                 'dht': False, 'pex': False, 'lsd': False, 'upnp': False}
        call(port, '/api/v2/app/setPreferences', method='POST', form={'json':json.dumps(prefs)}, cookie=cookie)
        cookie = signin(key)
    observed = call(port, '/api/v2/app/version', cookie=cookie)[0].decode().strip().removeprefix('v')
    need(observed == version, 'qBittorrent application version differs')
    prefs = value(port, '/api/v2/app/preferences', cookie=cookie)
    need(prefs['save_path'].rstrip('/') == '/data/downloads/blueprint'
         and all(prefs[name] is False for name in ('dht','pex','lsd','upnp')), 'qBittorrent settings were lost')
    need(value(port, '/api/v2/torrents/info', cookie=cookie) == [], 'Unexpected download task in synthetic qBittorrent')
    return {'authenticated_preferences': True, 'peer_discovery_disabled': True, 'empty_task_list': True}


def probe(runtime, plan, rows, credentials, versions, *, seed=False):
    results = {}
    for role, row in sorted(rows.items()):
        runtime.mark('verify-' + role)
        port, key = plan['ports'][role], credentials[role]
        if role in ARR:
            results[role] = arr_probe(role, versions[role], port, key, seed)
        elif role == 'qbittorrent':
            results[role] = qbittorrent_probe(runtime, row, port, versions[role], key, seed)
        elif role == 'bazarr':
            result = value(port, '/api/system/status', key=key)
            need(isinstance(result.get('data'), dict), 'Bazarr status object missing')
            settings = value(port, '/api/system/settings', key=key)
            need(settings.get('general', {}).get('page_size') == 50, 'Bazarr persisted page size differs')
            results[role] = {'settings_persisted': True, 'authenticated_status': True}
        else:
            settings = value(port, '/api/v1/settings/public')
            status = value(port, '/api/v1/status')
            need(settings['applicationTitle'] == TITLE and status['version'].removeprefix('v') == versions[role],
                 'Seerr public settings or version differ')
            results[role] = {'settings_persisted': True, 'external_account_integration_tested': False}
    return results
