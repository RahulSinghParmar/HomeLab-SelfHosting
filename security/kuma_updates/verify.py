"""Reconcile archived runtime, monitor and package observations."""
from collections import Counter
from datetime import datetime, timedelta
import re
from urllib.parse import unquote

from homelab.config import need
from security.control_images.verify import REQUIRED_CHECKS
from security.custom_images.verify import scan_binding
from security.go_updates import verify as go
from security.kuma_updates import build, mongo
from security.media_updates.verify import delta
from security.node_updates import verify as node

PHASES = {'original','candidate'}
TARGETS = {('mongodb','4.17.2','CVE-2026-126837'),('tar','6.2.1','CVE-2026-59873')}
NPM = 'usr/local/lib/node_modules/npm/'
HEX = go.spawn.HEX
VERSIONS = {'original':['4.17.2','6.2.1','7.1.2'],'candidate':['7.10.1','8.1.9','7.1.2']}


def inventory(phase,bom):
    go.runtimes(bom,dict.fromkeys(go.BASE['kuma'],go.GO))
    node.verify_packages('kuma','candidate',bom)
    paths = {}
    selected = []
    for item in bom['components']:
        purl = unquote(item.get('purl','').split('?')[0])
        if not purl.startswith('pkg:npm/'):
            continue
        for prop in item.get('properties',[]):
            if prop['name']!='aquasecurity:trivy:FilePath':
                continue
            key = prop['value'].lstrip('/')
            need(key not in paths,'Repeated package path')
            paths[key]=purl
            if item['name'] in ('tar','mongodb','cross-spawn'):
                selected.append(key)
    expected = {}
    for name,v in zip(('mongodb','tar','cross-spawn'),VERSIONS[phase]):
        expected['app/node_modules/'+name+'/package.json']='pkg:npm/'+name+'@'+v
    if phase=='original':
        for name,v in [('tar','7.5.22'),('cross-spawn','7.1.2')]:
            expected[NPM+'node_modules/'+name+'/package.json']='pkg:npm/'+name+'@'+v
    else:
        need(not any(k.startswith(NPM) for k in paths),'Unexpected standalone npm')
    need(sorted(selected)==sorted(expected) and all(paths[k]==v for k,v in expected.items()),
         'Unexpected MongoDB, tar or cross-spawn inventory')
    for name,row in build.lock()['replacements'].items():
        version = row['before'] if phase=='original' else row['package']['version']
        path = 'app/'+row['path']+'/package.json'
        need(paths.get(path)==('pkg:npm/'+name+'@'+version if version else None),'Companion version changed')
    need(any(c['name']=='cloudflared' and c.get('version')=='2026.12.2' for c in bom['components']),
         'Previous tunnel dependency changed')


def compare(old,new):
    found = Counter((v['package'],v['installed'],v['id']) for v in old['vulnerabilities']
                    if v['package'] in ('mongodb','tar') and v['severity']=='CRITICAL')
    need(found==Counter(TARGETS),'Prior critical findings not reproduced')
    need(not any(v['package']=='mongodb' or (v['package']=='tar' and not v['installed'].startswith('1.34+dfsg'))
                 or v['id'] in {t[2] for t in TARGETS} for v in new['vulnerabilities']),
         'Remaining npm tar or MongoDB finding')
    need(not delta(new,old),'New high or critical finding')


def paired(scans,sboms):
    for key in PHASES:
        bom = sboms[key]['sbom']
        inventory(key,bom)
        need(not go.go_findings(scans[key],bom),'Go regression')
    compare(scans['original'],scans['candidate'])


def monitor(db,images):
    need(db['fixture']==build.lock()['database'] and all(db[f] is True for f in
         ('internal_only','bad_password_rejected','scheduled_count_verified','cleaned')),'Fixture scope drift')
    backups = db['backup_sha256']
    need(set(backups)=={'old','new'} and len(set(backups.values()))==2
         and all(re.fullmatch(HEX,h) for h in backups.values()),'Missing independent MongoDB monitor snapshots')
    observations = db['observations']
    need(len(observations)==len(mongo.STEPS),'Missing scheduled monitor observations')
    previous = [None,0,1,0,None,4,5]
    for row,(label,phase),index in zip(observations,mongo.STEPS,previous):
        need(row['stage']==label and row['image']==images[phase] and
             all(type(row[k]) is int and row[k]>0 for k in ('first','latest','id','count'))
             and row['latest']>=row['first'],'Wrong MongoDB check')
        if index is not None:
            ref = observations[index]
            need(row['id']==ref['id'] and row['first']==ref['first'] and row['count']>ref['count']
                 and row['latest']>ref['latest'],'Stale heartbeat or lost history')


def recovery(r):
    d = r['details']
    need(Counter(r['checks'])==Counter(REQUIRED_CHECKS) and re.fullmatch(HEX,d['original_backup_manifest_sha256']),
         'HTTP monitor checks incomplete')
    upgrade = 'kuma-deps/candidate.compose.json'
    labels = ['source/compose.json',upgrade,upgrade,upgrade,'old-recovered/compose.json','fresh/compose.json',
              'candidate-recovered/compose.json','candidate-recovered/compose.json']
    expected = []
    for i,label in enumerate(labels):
        phase = 'original' if i in (0,4) else 'candidate'
        expected.append(dict(copy=label,image=r['images'][phase],versions=VERSIONS[phase],health=True))
    need(d['runtime']==expected,'Runtime or restore mismatch')
    monitor(d['mongodb'],r['images'])


def provenance(r):
    line = r['lineage']
    parent = r['images']['original']
    go.provenance('kuma',dict(lineage=line,policy_input=r['policy_input'],
                              images=dict(original=line['js_image'],candidate=parent),
                              contexts=dict(original=line['js_context'],candidate=r['contexts']['original'])))
    need(r['contexts']['candidate']==build.context(parent),'Candidate recipe changed')


def verify(producer,r,sboms):
    need(r['kind']=='homelab-kuma-dependencies-v1' and r['controller_commit']==producer
         and re.fullmatch('[a-f0-9]{40}',producer) and r['profile']=='kuma' and r['platform']=='linux/amd64'
         and r['scanner_version']=='0.77.0' and r['lock_sha256']==build.LOCK
         and datetime.fromisoformat(r['scan_time_utc']).utcoffset()==timedelta(0)
         and r['runtime_smoke'] is True and r['archive_roundtrip'] is True
         and all(r.get(k) is False for k in node.SCOPE),'Producer or scope drift')
    db = r['frozen_databases']
    need(set(db)=={'db','java-db'} and set(db['db'])=={'metadata.json','trivy.db'}
         and set(db['java-db'])=={'metadata.json','trivy-java.db'}
         and all(re.fullmatch(HEX,v) for files in db.values() for v in files.values()),'Missing scanner inputs')
    need(set(r['images'])==set(r['contexts'])==set(sboms)==set(r['scans'])==PHASES
         and len(set(r['images'].values()))==2,'Separate original and candidate required')
    provenance(r)
    recovery(r)
    for key in PHASES:
        image,ctx,env = r['images'][key],r['contexts'][key],sboms[key]
        scan_binding(r['scans'][key],image,ctx)
        need(re.fullmatch(go.spawn.IID,image) and env['kind']=='homelab-custom-image-sbom'
             and env['controller_commit']==producer and env['built_image_id']==image and env['variant']==key
             and env['module']=='kuma' and env['context_sha256']==ctx['sha256']
             and env['production_data_used'] is False and env['legal_clearance'] is False
             and env['sbom']['bomFormat']=='CycloneDX','Unbound inventory')
    paired(r['scans'],sboms)
