"""Bind each measured image to its source, embedded runtime and recovery records."""
from collections import Counter
from datetime import datetime, timedelta
import re

from homelab.config import need
from security.control_images.trial import read_policy
from security.control_images.verify import REQUIRED_CHECKS
from security.custom_images.verify import scan_binding
from security.go_updates import build
from security.media_updates.verify import delta
from security.node_updates.verify import SCOPE
from security.spawn_updates import verify as spawn

BASE = {'kuma':{'app/extra/healthcheck':'v1.20.5','usr/bin/cloudflared':'v1.27.4'},
        'synapse':{'usr/sbin/gosu':'v1.24.4'}, 'database':{'usr/local/bin/gosu':'v1.24.6'}}
GO = 'v1.27.5'


def matrix_policy():
    p = read_policy()['matrix']
    return {**p,'before':dict(p['after'])}


def keys(role):
    return tuple(key if role=='kuma' else key+'-'+role for key in ('original','candidate'))


def phases(name):
    return {k for role in build.ROLES[name] for k in keys(role)}


def runtimes(sbom, expected):
    components = sbom['components']
    apps = [c for c in components if c['type']=='application']
    libs = {c['bom-ref']:c['version'] for c in components if c['name']=='stdlib'
            and c['purl']=='pkg:golang/stdlib@'+c['version']}
    need(Counter(c['name'] for c in apps)==Counter(expected.keys()) and
         set(libs.values())==set(expected.values()),'Go inventory changed')
    graph = {d['ref']:d.get('dependsOn',[]) for d in sbom['dependencies']}
    for app in apps:
        edges = graph[app['bom-ref']]
        # Trivy may insert the main module between a binary and stdlib.
        linked = set(edges).union(*(graph.get(k,[]) for k in edges))
        need({libs[k] for k in linked if k in libs}=={expected[app['name']]},'Go helper is unbound')


def go_findings(scan,sbom):
    modules = {c['name'] for c in sbom['components'] if c.get('purl','').startswith('pkg:golang/')}
    return [v for v in scan['vulnerabilities'] if v['package'] in modules or
            v['package']=='stdlib' or v['package'].startswith('golang.org/')]


def compare(role, original, candidate):
    targets = {'CVE-2025-68121'}
    if role=='kuma':
        targets.add('CVE-2024-24790')
    prior = [v for v in original['vulnerabilities'] if v['package']=='stdlib']
    need(Counter(v['id'] for v in prior if v['severity']=='CRITICAL')==Counter(targets)
         and set(v['installed'] for v in prior)==set(BASE[role].values()),'Wrong Go baseline')
    need(not any(v['package']=='stdlib' or v['id'] in targets for v in candidate['vulnerabilities']),
         'Residual Go finding')
    need(not delta(candidate,original),'New high or critical finding')


def provenance(name,r):
    lineage = r['lineage']
    publishers = build.lock()['publishers']
    if name=='kuma':
        spawn.provenance(name,{'os_build':lineage['os_build'],'perl_build':None,'policy_input':r['policy_input'],
                              'images':{'original':lineage['node_image']},
                              'contexts':{'original':lineage['node_context'],'candidate':r['contexts']['original']}})
        need(lineage['os_build']['publisher_base_image_id']==publishers[name],'Kuma publisher drift')
    else:
        need(not lineage and r['policy_input']==matrix_policy(),'Matrix source drift')
    binaries = set()
    for role in build.ROLES[name]:
        src,dst = keys(role)
        parent = r['images'][src]
        if role!='kuma':
            ref = r['policy_input']['after'][role]
            need(parent==publishers[role] and r['contexts'][src]=={'sha256':ref.split('@sha256:')[1]},
                 'Different publisher image')
        ctx = r['contexts'][dst]
        value = ctx['helper_sha256']
        need(re.fullmatch(spawn.HEX,value) and value not in build.lock()['originals'][role].values()
             and ctx==build.context(role,parent,value),'Wrong overlay')
        binaries.add(value)
    need(len(binaries)==1,'Inconsistent helper build')


def recovery(name,r):
    details,images = r['details'],r['images']
    need(Counter(r['checks'])==Counter(REQUIRED_CHECKS)
         and re.fullmatch(spawn.HEX,details['original_backup_manifest_sha256']), 'Incomplete recovery')
    if name=='kuma':
        labels = ['source/compose.json','go-kuma/candidate.compose.json','go-kuma/candidate.compose.json',
                  'go-kuma/candidate.compose.json','old-recovered/compose.json','fresh/compose.json',
                  'candidate-recovered/compose.json','candidate-recovered/compose.json']
        expected = [dict(copy=k,health=True,**spawn.runtime(name,'candidate'),
                         image=images['original' if k in (labels[0],labels[4]) else 'candidate']) for k in labels]
        need(details['runtime']==expected,'Missing health, dependency or restore observation')
    else:
        expected = []
        for phase,label in [('before','source'),('after','source'),('after','source'),('before','old-recovered'),
                            ('after','fresh'),('after','candidate-recovered'),('after','candidate-recovered')]:
            ids = {role:images[keys(role)[int(phase=='after')]] for role in build.ROLES[name]}
            ids['element'] = build.lock()['publishers']['element']
            expected.append(dict(copy=label,phase=phase,images=ids,synapse='1.167.0',element='1.12.36',postgres='15.20'))
        need(details['version_observations']==expected and details['signing_identity_preserved'] is True
             and details['authenticated_media_and_room'] is True and all(details[k] is False for k in
             ('federation_tested','turn_tested','client_e2ee_tested')), 'Matrix content or scope drift')


def verify(name,producer,r,sboms):
    need(name in build.ROLES and r['kind']=='homelab-go-runtime-v1' and r['profile']==name
         and re.fullmatch('[a-f0-9]{40}',producer) and r['controller_commit']==producer
         and r['platform']=='linux/amd64' and r['scanner_version']=='0.77.0'
         and r['lock_sha256']==build.LOCK and r['runtime_smoke'] is True
         and datetime.fromisoformat(r['scan_time_utc']).utcoffset()==timedelta(0)
         and all(r.get(k) is False for k in SCOPE),'Producer or scope drift')
    db = r['frozen_databases']
    need(set(db)=={'db','java-db'} and set(db['db'])=={'metadata.json','trivy.db'}
         and set(db['java-db'])=={'metadata.json','trivy-java.db'}
         and all(re.fullmatch(spawn.HEX,v) for files in db.values() for v in files.values()),'Missing scanner inputs')
    need(set(r['images'])==set(r['contexts'])==set(sboms)==set(r['scans'])==phases(name)
         and len(set(r['images'].values()))==len(phases(name)),'Distinct image records required')
    provenance(name,r)
    recovery(name,r)
    for role in build.ROLES[name]:
        src,dst = keys(role)
        for key in (src,dst):
            image,ctx,env = r['images'][key],r['contexts'][key],sboms[key]
            scan_binding(r['scans'][key],image,ctx)
            need(re.fullmatch(spawn.IID,image) and env['kind']=='homelab-custom-image-sbom'
                 and env['controller_commit']==producer and env['built_image_id']==image and env['variant']==key
                 and env['module']==name and env['context_sha256']==ctx['sha256']
                 and env['production_data_used'] is False and env['legal_clearance'] is False
                 and env['sbom']['bomFormat']=='CycloneDX','Inventory not bound to output')
            sbom = env['sbom']
            runtimes(sbom,BASE[role] if key==src else dict.fromkeys(BASE[role],GO))
            if key==dst:
                need(not go_findings(r['scans'][key],sbom), 'Go dependency still flagged')
                if role!='kuma':
                    need({c['version'] for c in sbom['components'] if c['name']=='golang.org/x/sys'}
                         =={build.lock()['gosu']['sys']['version']}, 'Unreviewed system library')
            packages = {(c['name'],c.get('version')) for c in sbom['components']}
            if role=='kuma':
                spawn.inventory(name,'candidate',sbom)
                version = '2026.11.1' if key==src else build.lock()['cloudflared']['version']
                need(('cloudflared',version) in packages,'Wrong Cloudflare package')
            if role=='synapse':
                need({v for n,v in packages if n=='gosu'}=={'1.17-3+b4' if key==src else build.LOCAL},
                     'Incorrect installed gosu inventory')
        compare(role,r['scans'][src],r['scans'][dst])
