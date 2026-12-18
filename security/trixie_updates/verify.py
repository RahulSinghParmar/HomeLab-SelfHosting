"""Check the provenance, scans and content recoveries before comparing five image roles."""
from collections import Counter
from itertools import groupby
import re

from homelab.config import need
from homelab.security_review import policy
from security.custom_images.builder import sha, policy as custom_policy
from security.custom_images.verify import scan_binding
from security.personal_data.policy import read_policy
from security.refresh import inventory
from security.trixie_updates import build, trial

HEX = r'[0-9a-f]{64}'
FALSE = ('services_changed','production_data_used','publication_allowed','defaults_promoted','host_kernel_updated')
PHASES = ('before','after')
LABELS = ('baseline-read','upgraded-read','upgraded-restart','old-recovered-read','old-recovered-restart',
          'candidate-fresh-read','candidate-recovered-read','candidate-recovered-restart')
SEQUENCE = ('before','after','after','before','before','after','after','after')
INSTALLS = [('before','source'),('after','source'),('before','old-recovered'),
            ('after','fresh-candidate'),('after','candidate-recovered')]
FFMPEG = ('libavcodec61','libavformat61','libavutil59','libswresample5')
MEDIA_UPDATE = ['7:7.1.5-0+deb13u1','7:7.1.6-0+deb13u1']


def history_rows():
    previous = build.history()
    roster, _ = inventory.roster()
    for item in previous['roles']:
        key = tuple(item['role'])
        row = roster[key]
        need(row['image_id'] == item['image_id'] and row['sbom_member_sha256'] == item['inventory'],
             'Prior inventory identity mismatch')
        row.update(severity_counts=item['severity_counts'], critical_occurrences=item['critical'])
    need(inventory.summarize(roster.values()) == previous['summary'], 'Earlier ledger totals changed')
    return roster


def verify_documents(items, original):
    need([t['label'] for t in items] == list(LABELS) and [t['phase'] for t in items] == list(SEQUENCE),
         'Missing document, rollback or restart observations')
    for index,t in enumerate(items):
        wanted = '5.2.19' if t['phase']=='before' else '5.2.20'
        need(t['django']==wanted and t['pending']==0 and t['hits']==1,
             'Django, pending migration or OCR lookup mismatch')
        identity = t['inventory_sha256']
        need(re.fullmatch(HEX,identity) and identity == (original if index<5 else items[5]['inventory_sha256']),
             'Document inventory changed during upgrade or recovery')


def verify_recovery(profile, proof):
    batch,name,_ = build.ROLES[profile]
    expected = trial.expected(profile)
    checks = proof['checks']
    need(len(checks)==len(expected) and set(checks)==expected,'Incomplete or duplicated lifecycle checks')
    info = proof['details']
    if profile != 'paperless':
        observations = info['headers']
        groups = [(k,len(list(g))) for k,g in groupby(t[0] for t in observations)]
        need([k for k,_ in groups] == ['before','after','before','after']
             and all(v == build.VERSIONS[PHASES.index(k)] for k,v in observations),
             'Missing header upgrade or rollback observation')
        counts = [n for _,n in groups]
        if profile=='code-server':
            need(counts==[2,3,2,4], 'Editor compile or restart observation missing')
        elif profile=='nextcloud-custom':
            # WebDAV can retry while the upgraded service becomes ready.
            need(counts[0]==1 and counts[1]>=2 and counts[2:]==[2,3], 'Missing WebDAV restart or restore')
        else:
            need([t[0] for t in observations]==list(SEQUENCE), 'Header history incomplete')
    if batch==2:
        selection = read_policy()['profiles'][name]
        versions = dict.fromkeys(PHASES,selection['versions']['after'])
        if name=='paperless':
            versions['after']='3.6.2'
            verify_documents(info['documents'],info['content_sha256'])
        observed = info['version_observations']
        need(info['versions']==versions and [(t['phase'],t['installation']) for t in observed]==INSTALLS,
             'Application installation observations missing')
        need(all(re.fullmatch(HEX,info[k]) for k in ('content_sha256','original_backup_manifest_sha256')),
             'Missing content and backup identities')
        need(info['databases']==dict.fromkeys(PHASES,observed[0]['database']) and
             all(t['application']==versions[t['phase']] and
                 t['database']['version'].startswith(selection['database_family']+'.') and
                 t['database']==observed[0]['database'] for t in observed),
             'Application or database changed unexpectedly')
        role = 'paperless' if name=='paperless' else 'app'
        helpers = proof['supporting']
        need(set(helpers)==set(selection['after'])-{role}
             and all(re.fullmatch(build.ID,v) for v in helpers.values()),'Unexpected supporting image set')
    else:
        spec = custom_policy()[name]['after']
        need(not proof['supporting'],'Unexpected profile mixing')
        version = spec['version']
        if name=='code-server':
            version = dict(code_server=version,node='v'+spec['node']['version'])
            tools = {k:spec[k]['version'] for k in ('go','github_cli')}
            need(info['observed_developer_tool_versions']==dict.fromkeys(PHASES,tools)
                 and info['compiler_output_sha256']==sha(b'42\n'),'Compiler or tools changed')
            need(info['persistent_scopes']==['config','local','secure','workspace']
                 and info['baseline_fixture_disables_extension_auto_updates'] is True
                 and info['candidate_fresh_default_disables_extension_auto_updates'] is True,
                 'Missing editor state or automatic extension changes allowed')
            browser = info['browser']
            need(browser['private_content_used'] is False and all(browser[k] is True for k in
                 ('authenticated_workbench','synthetic_source_rendered','logout_protected','anonymous_login_required',
                  'http_only_cookie','reload_passed')),'Incomplete editor browser evidence')
        else:
            need(info['smb_transfer_sha256']==sha(b'HomeLab isolated SMB transfer fixture v1\n')
                 and re.fullmatch(HEX,info['fixture_sha256']) and info['baseline_background_job_run'] is True
                 and info['backup_method']=='application-quiesced-postgres-and-authoritative-files'
                 and info['live_database_compatibility_tested'] is False
                 and info['smb_php_extension_claimed'] is False,
                 'Missing Nextcloud transfer or cron proof')
        need(info['observed_versions']==dict.fromkeys(PHASES,version), 'Wrong application versions')


def verify_context(profile, proof, row):
    ids = proof['images']
    need(set(ids)==set(PHASES) and len(set(ids.values()))==2
         and all(re.fullmatch(build.ID,v) for v in ids.values()), 'Expect two different built outputs')
    contexts = proof['contexts']
    need(set(contexts)==set(PHASES) and contexts['before']['sha256']==row['context_sha256'],
         'Historical recipe mismatch')
    user = contexts['after']['args']['RUNTIME_USER']
    need(user == {'code-server':'coder','firefly':'www-data'}.get(profile,'0'),
         'Unexpected container user')
    parent = build.PUBLISHER_ID if profile=='paperless' else ids['before']
    need(contexts['after']==build.definition(profile,parent,user)[1], 'Unreviewed build inputs')
    changes = proof['package_changes']
    if profile=='paperless':
        need(all(changes.get(name)==MEDIA_UPDATE for name in FFMPEG)
             and all(a and b and a!=b for a,b in changes.values()), 'Missing OS refresh or removed package')
    else:
        need(changes == {build.HEADER:build.VERSIONS}, 'Only the exact header update is allowed')


def verify_scan(phase, proof, metadata):
    image = proof['images'][phase]
    context = proof['contexts'][phase]
    scan = scan_binding(proof['scans'][phase],image,context)
    bom = metadata['sbom']
    name = build.ROLES[proof['profile']][1]
    need(metadata['kind']=='homelab-custom-image-sbom' and metadata['variant']==phase and
         metadata['module']==name and metadata['controller_commit']==proof['controller'] and
         metadata['production_data_used'] is False and metadata['legal_clearance'] is False and
         metadata['built_image_id']==image==bom['metadata']['component']['name'] and
         metadata['context_sha256']==context['sha256'] and bom['bomFormat']=='CycloneDX',
         'SBOM identity mismatch')
    paper = name=='paperless'
    versions = ['5.2.19','5.2.20'] if paper else build.VERSIONS
    prefix = 'pkg:pypi/django@' if paper else 'pkg:deb/debian/linux-libc-dev@'
    matches = [c for c in bom['components'] if c.get('purl','').startswith(prefix)]
    need(len(matches)==1 and matches[0]['version']==versions[PHASES.index(phase)],
         'Expected installed package not found in actual image')
    if paper:
        for name in FFMPEG:
            packages = [c['version'] for c in bom['components']
                        if c.get('purl','').startswith('pkg:deb/debian/'+name+'@')]
            need(packages == [MEDIA_UPDATE[1]], 'Paperless media library hardening lost')
    return scan


def severe(scan):
    return Counter((v['package'],v['id'],v['severity']) for v in scan['vulnerabilities']
                   if v['severity'] in ('CRITICAL','HIGH'))


def verify_targets(profile, scans):
    a,b = (severe(scans[p]) for p in PHASES)
    target = ('Django','CVE-2026-132092','CRITICAL') if profile=='paperless' else (
        'linux-libc-dev','CVE-2026-145924','CRITICAL')
    need(a[target]==1 and not b[target], 'Target advisory not demonstrated before and cleared after')
    if profile=='paperless':
        high = ('Django','CVE-2026-124827','HIGH')
        need(a[high]==1 and not b[high], 'Django high advisory not cleared')
    need(not b-a, 'New critical or high findings require review')
    return sorted((a-b).elements())


def verify(profile, producer, proof, sboms, row):
    need(proof['kind']=='trixie-paired-v1' and proof['history']==build.HISTORY and
         proof['profile']==profile and proof['platform']=='linux/amd64' and
         re.fullmatch('[0-9a-f]{40}',producer) and proof['controller']==producer and
         all(proof[k] is False for k in FALSE), 'Review scope or producer changed')
    databases = proof['database']
    need(proof['scanner']==policy()['trivy']['version'] and set(databases)=={'db','java-db'}
         and all(re.fullmatch(HEX,databases[k][f]) for k,f in [('db','trivy.db'),('java-db','trivy-java.db')])
         and set(proof['scans'])==set(sboms)==set(PHASES), 'Missing paired scans or frozen databases')
    verify_context(profile,proof,row)
    verify_recovery(profile,proof)
    scans = {phase:verify_scan(phase,proof,sboms[phase]) for phase in PHASES}
    removed = verify_targets(profile,scans)
    return scans, removed
