"""Check proof, component inventories, paired findings and independent restores."""
from collections import Counter
import re

from homelab.config import need
from security.custom_images.verify import scan_binding
from security.media_images import trial as mt
from security.media_images.verify import MEDIA_CHECKS
from security.media_updates.layers import (BAZARR_BASE, BAZARR_INSTALL, CERTIFI_SHA, HERE, LOCK,
                                           ML_INSTALL, PIP_SHA, digest, pins, sha)
from security.node_updates.verify import SCOPE
from security.personal_data.functional import CHECKS
from security.personal_data.policy import TARGET_PATCHES, package_profile, read_policy

TARGETS = {
    'lidarr': {'CVE-2026-70188','CVE-2026-88092'},
    'bazarr': {'CVE-2026-144304'},
    'immich': {'CVE-2026-63374','CVE-2026-144304'},
}
KEYS = {'lidarr':{'original','publisher','candidate'}, 'bazarr':{'original','candidate'},
        'immich':{'original','original-server','publisher','candidate','candidate-server'}}
HEX = r'[0-9a-f]{64}'


def media(name, record):
    policy = mt.policy()['components']
    images, details = record['images'], record['details']
    need(images['original']==policy[name]['after']['image_id'], 'Baseline publisher changed')
    roles = [name] if name == 'lidarr' else [name,'radarr']
    before = {role:mt.normalized(policy[role]['after']['image']) for role in roles}
    after = {**before,name:mt.normalized(pins()[name]['ref'])}
    if name == 'bazarr':
        after = dict(before)
        for phase in (before,after):
            for role,ref in phase.items():
                phase[role] = ref.replace('lscr.io/','docker.io/')
    need(record['policy_input']==dict(before=before,after=after), 'Wrong reviewed media inputs')
    labels = {'original','upgraded','upgraded-restart','recovered-old','candidate-fresh',
              'recovered-candidate','recovered-restart'}
    need(set(details['versions'])==set(details['content'])==set(details['runtime'])==labels,
         'Missing recovery stage')
    for label in labels:
        old = label in ('original','recovered-old')
        obs = details['runtime'][label]
        need(obs['image']==images['original' if old else 'candidate'], 'Runtime image changed')
        versions = {role:policy[role]['after']['version'] for role in roles}
        content = details['content'][label]
        need(versions == details['versions'][label] and set(content)==set(roles), 'Application roles changed')
        for role,row in content.items():
            if role=='bazarr':
                need(row=={'settings_persisted':True,'authenticated_status':True}
                     and obs['companion']==policy['radarr']['after']['image_id'] and obs['tls_verification'] is True
                     and obs['certifi']==('2026.06.17' if old else '2026.10.23'), 'Bazarr trust or settings drift')
            else:
                need(type(row['profile_id']) is int and row['profile_id']>0 and row['api_key_protected'] is True,
                     'Missing authenticated profile')
                if role=='lidarr':
                    need(obs['dotnet']==('8.0.27' if old else '8.0.34'),'Unexpected live runtime')
        source = 'candidate-fresh' if label.startswith(('candidate','recovered-candidate','recovered-restart')) else 'original'
        need(content==details['content'][source], 'Recovery content drift')
    snapshots = details['snapshots']
    need(set(snapshots)=={'original-backup','candidate-backup'} and all(
        re.fullmatch(HEX,s['sha256']) and s['sqlite_checked']>=len(roles) for s in snapshots.values()),
        'Incomplete SQLite snapshots')


def immich(record):
    expected = package_profile('immich',read_policy()['profiles']['immich'])
    expected['after'] = dict(expected['before'],server=pins()['server']['ref'],machine_learning=pins()['ml']['ref'])
    expected['versions']['after'] = '3.4.3'
    details = record['details']
    need(expected == record['policy_input'] and re.fullmatch(HEX,details['original_backup_manifest_sha256'])
         and re.fullmatch(HEX,details['content_sha256']),
         'Wrong Immich pair or missing backup')
    observations = details['version_observations']
    need(Counter((o['phase'],o['installation']) for o in observations) == Counter([
        ('before','source'),('after','source'),('before','old-recovered'),('after','fresh-candidate'),
        ('after','candidate-recovered')]), 'Incomplete independent installations')
    helpers = set()
    for obs in observations:
        old = obs['phase']=='before'
        key = 'original' if old else 'candidate'
        ids = obs['images']
        helpers.add((ids['database'],ids['cache']))
        need(ids['server']==record['images'][key+'-server'] and ids['machine_learning']==record['images'][key]
             and obs['openexr']==TARGET_PATCHES['immich']['after'] and obs['sharp_roundtrip'] is True
             and obs['application']==expected['versions'][obs['phase']] and obs['database']['version'].startswith('14.')
             and {'vector','vchord'} <= set(obs['database']['extensions'])
             and obs['ml']==dict(anyio='4.2.0' if old else '4.14.2',certifi='2026.10.19',inference='cpu-identity',
                                  pip='26.2.1' if old else '26.3.1',pip_certifi='2026.06.17' if old else '2026.10.23'),
             'Immich runtime, inference or content prerequisites changed')
    need(len(helpers)==1, 'Database or cache changed')


def findings(scan):
    return Counter((v['severity'],v['package'],v['id']) for v in scan['vulnerabilities']
                   if v['severity'] in ('HIGH','CRITICAL'))


def delta(left,right):
    return [dict(severity=k[0],package=k[1],id=k[2],occurrences=n)
            for k,n in sorted((findings(left)-findings(right)).items())]


def packages(name,key,bom):
    versions = Counter((c['name'],c.get('version')) for c in bom['components'])
    if name=='lidarr':
        packs = {'Microsoft.NETCore.App.Runtime.linux-musl-x64':8,
                 'Microsoft.AspNetCore.App.Runtime.linux-musl-x64':5}
        expected = '8.0.34' if key=='candidate' else '8.0.27'
        need({k:v for k,v in versions.items() if k[0] in packs}==
             {(pack,expected):n for pack,n in packs.items()}, 'Runtime inventories disagree')
    if name=='bazarr':
        version = '2026.6.17' if key=='original' else '2026.10.23'
        path = 'app/bazarr/bin/libs/certifi-'+version+'.dist-info/METADATA'
        need(any(c['name']=='certifi' and c['version']==version and any(
            p['name']=='aquasecurity:trivy:FilePath' and p['value'].lstrip('/')==path
            for p in c.get('properties',[])) for c in bom['components']), 'Vendored trust store missing')
    if name=='immich' and 'server' not in key:
        final = key=='candidate'
        need({k:v for k,v in versions.items() if k[0] in ('anyio','certifi','pip')}=={
            ('anyio','4.14.2' if final else '4.2.0'):1, ('pip','26.3.1' if final else '26.2.1'):1,
            ('certifi','2026.10.19'):1,('certifi','2026.10.23' if final else '2026.6.17'):1},
            'Inconsistent ML runtime or vendored package inventory')


def inputs(name,record,public):
    sources = {k:c['inputs'] for k,c in record['contexts'].items()}
    role = 'machine_learning' if name=='immich' else name
    for phase,key in [('before','original'),('after',public)]:
        need(sources[key]=={'publisher':record['policy_input'][phase][role]}, 'Publisher source changed')
    if name=='bazarr':
        payload = CERTIFI_SHA
        recipe = ('FROM media-reviewed-bazarr:base\n'+BAZARR_INSTALL).encode()
    elif name=='lidarr':
        # All 321 payloads and nine reserialized manifests in the reviewed build.
        payload = '3bfebfc39301c21dd4cef5feaf9e87de6d9f60459673ac0e2d79f33d38875a74'
        recipe = b'FROM media-reviewed-lidarr:base\nCOPY runtime/ /app/lidarr/bin/\n'
    else:
        payload = digest({'wheel':pins()['anyio']['sha256'],'pip':PIP_SHA,
                          'installer':sha((HERE/'wheel.py').read_bytes().replace(b'\r\n',b'\n'))})
        recipe = ('FROM media-reviewed-ml:base\n'+ML_INSTALL).encode()
        need(sources['candidate-server']==dict(publisher=pins()['server']['ref'],package=sources['original-server']),
             'Unexpected server source or package build')
    need(sources['candidate']==dict(parent=record['images'][public],payload_sha256=payload,
                                    recipe_sha256=sha(recipe)), 'Runtime inputs changed')


def verify(name, producer, record, sboms):
    need(name in KEYS and re.fullmatch('[a-f0-9]{40}',producer)
         and record['kind']=='homelab-media-update-v1' and record['controller_commit']==producer
         and record['profile']==name and record['platform']=='linux/amd64'
         and record['scanner_version']=='0.77.0' and record['lock_sha256']==LOCK
         and all(record.get(k) is False for k in SCOPE), 'Mixed inputs or release scope')
    images, scans, db = record['images'], record['scans'], record['frozen_databases']
    need(set(db)=={'db','java-db'} and all(rows and all(re.fullmatch(HEX,v) for v in rows.values())
                                         for rows in db.values()), 'Missing frozen scan databases')
    need(set(db['db'])=={'metadata.json','trivy.db'} and set(db['java-db'])=={'metadata.json','trivy-java.db'},
         'Unexpected scanner files')
    need(set(images)==set(scans)==set(sboms)==set(record['contexts'])==KEYS[name]
         and len(set(images.values()))==len(images)
         and all(re.fullmatch('sha256:'+HEX,s) for s in images.values()), 'Incomplete image set')
    checks = CHECKS if name=='immich' else MEDIA_CHECKS
    need(set(record['checks'])==checks and len(record['checks'])==len(checks), 'Missing recovery checks')
    public = 'original' if name=='bazarr' else 'publisher'
    expected = BAZARR_BASE if name=='bazarr' else pins()['ml' if name=='immich' else name]['image_id']
    need(images[public]==expected, 'Publisher image changed')
    inputs(name,record,public)
    if name=='immich':
        immich(record)
    else:
        media(name,record)
    for key,iid in images.items():
        ctx = record['contexts'][key]
        need(digest(ctx['inputs'])==ctx['sha256'], 'Build inputs changed')
        scan_binding(scans[key],iid,ctx)
        envelope = sboms[key]
        bom = envelope['sbom']
        need(envelope['kind']=='homelab-custom-image-sbom' and envelope['controller_commit']==producer
             and envelope['built_image_id']==iid and envelope['variant']==key and envelope['module']==name
             and envelope['context_sha256']==ctx['sha256'] and envelope['production_data_used'] is False
             and envelope['legal_clearance'] is False and bom['bomFormat']=='CycloneDX' and bom['components'],
             'SBOM identity mismatch')
        packages(name,key,bom)
    original = {v['id'] for v in scans['original']['vulnerabilities']}
    final = {v['id'] for v in scans['candidate']['vulnerabilities']}
    need(TARGETS[name]<=original and TARGETS[name].isdisjoint(final),'Target findings missing or still present')
    if name=='immich':
        need(set(TARGET_PATCHES['immich']['advisories']).isdisjoint(
            v['id'] for v in scans['candidate-server']['vulnerabilities']), 'OpenEXR regression')
    for suffix in (['','-server'] if name=='immich' else ['']):
        need(not delta(scans['candidate'+suffix],scans['original'+suffix]),
             'New high or critical findings require a separate review')
