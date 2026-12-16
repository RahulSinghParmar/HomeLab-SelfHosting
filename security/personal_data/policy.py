"""Closed, same-publisher candidate scope; never operates an owner's deployment."""
import hashlib
import json
import re
from pathlib import Path
from homelab.config import ROOT, need
from homelab.docker_updates import _repository
from security.custom_images.builder import policy as custom_policy

HERE = Path(__file__).resolve().parent
DIRECTORIES = {'immich': 'immich', 'nextcloud': 'nextcloud', 'paperless': 'paperless-ngx',
               'affine': 'affine', 'karakeep': 'karakeep', 'firefly': 'firefly-iii', 'vaultwarden': 'vaultwarden'}
FAMILIES = {'immich': '14', 'nextcloud': '18', 'paperless': '18', 'affine': '16',
            'firefly': '10.11', 'karakeep': None, 'vaultwarden': None}
SERVICE_KEYS = {
    'immich': {'immich-server':'server','immich-machine-learning':'machine_learning','database':'database','redis':'cache'},
    'affine': {'affine':'affine','migration':'affine','postgres':'database','redis':'cache'},
    'nextcloud': {'app':'app','cron':'app','database':'database','cache':'cache'},
}
TARGET_PATCHES = {
    'immich': {'role':'server', 'suite':'trixie', 'package':'libopenexr-3-1-30',
               'before':'3.1.13-2', 'after':'3.2.12-1~deb13u2',
               'advisories':('CVE-2026-42216', 'CVE-2026-42217')},
    'affine': {'role':'affine', 'suite':'bookworm', 'package':'perl-base',
               'before':'5.36.0-7+deb12u3', 'after':'5.36.0-7+deb12u4',
               'advisories':('CVE-2026-13221', 'CVE-2026-42496', 'CVE-2026-8376')},
}
OVERLAYS = {
    'immich': {'database': {'recipe':'database-refresh','os_refresh':True,'postgres_major':'14'}},
    'nextcloud': {'database': {'recipe':'database-refresh','os_refresh':False,'postgres_major':'18'}},
    'paperless': {'paperless': {'recipe':'os-refresh'}, 'database': {'recipe':'database-refresh','os_refresh':True,'postgres_major':'18'}},
    'affine': {'affine': {'recipe':'os-refresh'}, 'database': {'recipe':'database-refresh','os_refresh':True,'postgres_major':'16'}},
    'karakeep': {'app': {'recipe':'os-refresh'}},
    'firefly': {'app': {'recipe':'firefly-os-refresh'}, 'database': {'recipe':'database-refresh','os_refresh':False,'postgres_major':'none'}},
    'vaultwarden': {},
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def image_digest(reference):
    need(isinstance(reference, str) and re.fullmatch(r'[A-Za-z0-9./:_-]+@sha256:[a-f0-9]{64}', reference),
         'An immutable public publisher reference is required')
    return reference.rsplit('@', 1)[1]


def read_policy():
    value = json.loads((HERE/'policy.json').read_bytes())
    need(value['contract'] == 'personal-data-security-v1' and value['platform'] == 'linux/amd64'
         and value['production_changes_allowed'] is False and value['automatic_promotion_allowed'] is False
         and set(value['profiles']) == set(DIRECTORIES), 'Unsupported personal-data candidate scope')
    need(value['overlays'] == OVERLAYS, 'Unreviewed runtime overlay scope')
    gosu = value['gosu']; image_digest(gosu['builder'])
    need(gosu['builder'].startswith('docker.io/library/golang:1.27.5-bookworm@sha256:') and gosu['go_version']=='1.27.5'
         and re.fullmatch('[a-f0-9]{40}',gosu['source_commit'])
         and gosu['source_archive']=='https://codeload.github.com/tianon/gosu/tar.gz/'+gosu['source_commit']
         and re.fullmatch('[a-f0-9]{64}',gosu['source_archive_sha256']), 'Unreviewed helper source/toolchain')
    for name, row in value['profiles'].items():
        need(row['module_directory'] == DIRECTORIES[name] and row['database_family'] == FAMILIES[name]
             and row['custom_nextcloud_app'] is (name == 'nextcloud')
             and row['rebuild_derived_search'] is (name == 'karakeep'), 'Unreviewed database or derived-storage scope')
        original = (ROOT/'modules'/DIRECTORIES[name]/'images.json').read_bytes().replace(b'\r\n', b'\n')
        need(digest(original) == row['baseline_manifest_sha256'] and json.loads(original) == row['before'],
             'Baseline module image defaults changed')
        need(set(row['before']) == set(row['after']) and row['before'], 'Incomplete service image coverage')
        for role, before in row['before'].items():
            after = row['after'][role]; image_digest(before); image_digest(after)
            need(_repository(before) == _repository(after), 'Candidate publisher substitution refused')
        need(set(row['versions']) == {'before', 'after'} and all(re.fullmatch(r'\d+\.\d+\.\d+', v) for v in row['versions'].values()),
             'Expected application versions are required')
        if name == 'nextcloud':
            selected = custom_policy()['nextcloud']['after']
            need(row['after']['app'] == selected['base'] and row['versions']['after'] == selected['version'],
                 'Nextcloud custom candidate must bind the reviewed batch-1 recipe')
    return value


def changed_roles(row):
    return sorted(role for role in row['before'] if image_digest(row['before'][role]) != image_digest(row['after'][role]))


def package_profile(name, original):
    need(name in TARGET_PATCHES, 'Package-only trials support Immich and AFFiNE')
    # The follow-up starts from the earlier candidate releases on both sides.
    return {**original, 'before': dict(original['after']),
            'versions': dict.fromkeys(('before','after'), original['versions']['after'])}
