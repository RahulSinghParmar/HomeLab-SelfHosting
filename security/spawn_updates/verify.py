"""Accept only matched package, output, application and recovery evidence."""
from collections import Counter
import re

from homelab.config import need
from security.control_images import trial as control
from security.control_images.verify import REQUIRED_CHECKS
from security.custom_images.verify import scan_binding
from security.media_images import trial as media
from security.media_images.verify import MEDIA_CHECKS
from security.media_updates.verify import delta
from security.node_updates import packages, verify as node
from security.personal_data import package_patch, policy
from security.personal_data.functional import CHECKS
from security.personal_data.verify import overlay_context
from security.spawn_updates import build

PHASES = {'original','candidate'}
HEX = r'[a-f0-9]{64}'
IID = 'sha256:'+HEX
TARGETS = {'CVE-2026-137199':'CRITICAL','CVE-2026-137197':'HIGH','CVE-2026-137198':'HIGH'}
REQUIRED = {'affine':CHECKS,'kuma':REQUIRED_CHECKS,'seerr':MEDIA_CHECKS}


def version(phase):
    return '7.0.6' if phase=='original' else '7.1.2'


def runtime(name,phase):
    v = version(phase)
    return {'version':v,'paths':build.paths(name,v)}


def inventory(name,phase,bom):
    expected = version(phase)
    paths = []
    for component in bom['components']:
        if component.get('name')!='cross-spawn':
            continue
        need(component.get('version')==expected and
             component['purl'].split('?')[0]=='pkg:npm/cross-spawn@'+expected, 'Unexpected dependency identity')
        locations = [p['value'] for p in component['properties'] if p['name']=='aquasecurity:trivy:FilePath']
        need(len(locations)==1,'Each occurrence requires its own source path')
        paths.append('/'+locations[0].lstrip('/'))
    need(sorted(paths)==sorted(d+'/package.json' for d in build.paths(name,expected)),
         'Wrong number or location of application and package manager copies')
    if name!='seerr':
        node.verify_packages(name,'candidate',bom)


def provenance(name,r):
    src = r['contexts']['original']
    selected = r['policy_input']
    if name=='seerr':
        app = media.policy()['components']['seerr']['after']
        ref = media.normalized(app['image'])
        need(selected=={p:{name:ref} for p in ('before','after')} and r['images']['original']==app['image_id']
             and src=={'sha256':ref.split('@sha256:')[1]} and r['os_build'] is None and r['perl_build'] is None,
             'Unexpected Seerr source')
    else:
        os_build = r['os_build']
        baseline = src['parent']
        need(re.fullmatch(IID,baseline) and src==packages.context(name,baseline,packages.expected(name)),
             'Prior signed dependencies changed')
        if name=='affine':
            scope = policy.read_policy()
            need(selected==policy.package_profile(name,scope['profiles'][name]),'AFFiNE policy drift')
            overlay_context(name,name,os_build,scope)
            patch = r['perl_build']
            args = package_patch.build_args(name,'0')
            spec = policy.TARGET_PATCHES[name]
            need(patch['build_args']==args and patch['context']==package_patch.context(args)
                 and patch['candidate_image_id']==baseline and re.fullmatch(IID,patch['parent_image_id'])
                 and patch['changed_packages']=={spec['package']:[spec['before'],spec['after']]},
                 'Unexpected Perl baseline')
        else:
            need(selected==control.read_policy()[name] and r['perl_build'] is None,'Kuma policy drift')
            files,args,identity = control.kuma_context(selected['after'][name],'0')
            need(os_build['context']=={'sha256':identity,'files':files} and os_build['build_args']==args
                 and re.fullmatch(IID,os_build['publisher_base_image_id']), 'Kuma source drift')
    need(r['contexts']['candidate']==build.context(name,r['images']['original']), 'Different layer or signed package')


def recovery(name,r):
    details = r['details']
    images = r['images']
    need(Counter(r['checks'])==Counter(REQUIRED[name]), 'Incomplete or duplicate application checks')
    if name!='seerr':
        need(re.fullmatch(HEX,details['original_backup_manifest_sha256']), 'Original backup missing')
    if name=='affine':
        observations = details['version_observations']
        need(re.fullmatch(HEX,details['content_sha256']) and
             Counter((v['phase'],v['installation']) for v in observations)==Counter([
                 ('before','source'),('after','source'),('before','old-recovered'),
                 ('after','fresh-candidate'),('after','candidate-recovered')]),'Missing document or installation')
        helpers = set()
        for obs in observations:
            selected = 'original' if obs['phase']=='before' else 'candidate'
            ids = obs['service_images']
            need(ids['affine']==ids['migration']==images[selected] and obs['dependency']==runtime(name,selected)
                 and obs['application']==r['policy_input']['versions'][obs['phase']]
                 and obs['package_version']==policy.TARGET_PATCHES[name]['after']
                 and obs['database']['version'].startswith('16.') and 'vector' in obs['database']['extensions'],
                 'AFFiNE service drift')
            helpers.add((ids['postgres'],ids['redis']))
        need(len(helpers)==1,'Database or cache image changed')
        return
    if name=='kuma':
        expected = {'source/compose.json':'original','old-recovered/compose.json':'original',
                    'fresh/compose.json':'candidate','candidate-recovered/compose.json':'candidate'}
        upgrades = set(details['runtime'])-set(expected)
        need(len(upgrades)==1 and next(iter(upgrades)).endswith('/candidate.compose.json'),
             'Missing in-place Kuma upgrade')
        expected[next(iter(upgrades))]='candidate'
    else:
        expected = {stage:'original' if stage in ('original','recovered-old') else 'candidate' for stage in
                    ('original','upgraded','upgraded-restart','recovered-old','candidate-fresh',
                     'recovered-candidate','recovered-restart')}
        need(set(details['snapshots'])=={'original-backup','candidate-backup'} and all(
             re.fullmatch(HEX,v['sha256']) and v['sqlite_checked']>=1 for v in details['snapshots'].values()),
             'Missing quiesced database check')
        need(details['versions']==dict.fromkeys(expected,{'seerr':'3.5.2'}) and
             details['content']==dict.fromkeys(expected,{'seerr':{'settings_persisted':True,
                                                                  'external_account_integration_tested':False}}),
             'Missing Seerr settings or unsupported account claim')
        need(details['next_runtime']=={k:'7.1.2' for k,v in expected.items() if v=='candidate'},
             'Incomplete Next.js coverage')
    need(details['runtime']=={k:dict(image=images[v],**runtime(name,v)) for k,v in expected.items()},
         'Runtime package paths or recovery images changed')


def compare(name,scans):
    original = scans['original']
    current = scans['candidate']
    count = len(build.paths(name,version('original')))
    expected = Counter({(cve,level,'7.0.6'):count for cve,level in TARGETS.items()})
    observed = Counter((v['id'],v['severity'],v['installed']) for v in original['vulnerabilities']
                       if v['package']=='cross-spawn' and v['id'] in TARGETS)
    need(expected==observed,'Missing original cross-spawn findings')
    need(not any(v['package']=='cross-spawn' or v['id'] in TARGETS for v in current['vulnerabilities']),
         'Unresolved cross-spawn finding')
    need(not delta(current,original), 'New high or critical finding')


def verify(name,producer,r,sboms):
    need(name in build.PROFILES and r['kind']=='homelab-cross-spawn-v1' and r['profile']==name
         and r['controller_commit']==producer and re.fullmatch('[a-f0-9]{40}',producer)
         and r['platform']=='linux/amd64' and r['scanner_version']=='0.77.0'
         and r['lock_sha256']==build.LOCK and r['runtime_smoke'] is True and
         all(r.get(k) is False for k in node.SCOPE),'Invalid scope or producer')
    db = r['frozen_databases']
    need(set(db)=={'db','java-db'} and set(db['db'])=={'metadata.json','trivy.db'}
         and set(db['java-db'])=={'metadata.json','trivy-java.db'}
         and all(re.fullmatch(HEX,v) for files in db.values() for v in files.values()), 'Missing frozen scanner inputs')
    need(set(r['images'])==set(r['contexts'])==set(sboms)==set(r['scans'])==PHASES
         and len(set(r['images'].values()))==2,'Separate results for both images required')
    provenance(name,r)
    recovery(name,r)
    for key,image in r['images'].items():
        ctx = r['contexts'][key]
        scan_binding(r['scans'][key],image,ctx)
        env = sboms[key]
        need(re.fullmatch(IID,image) and env['kind']=='homelab-custom-image-sbom'
             and env['controller_commit']==producer and env['built_image_id']==image and env['variant']==key
             and env['module']==name and env['context_sha256']==ctx['sha256']
             and env['production_data_used'] is False and env['legal_clearance'] is False
             and env['sbom']['bomFormat']=='CycloneDX', 'Unbound package inventory')
        inventory(name,key,env['sbom'])
    compare(name,r['scans'])
