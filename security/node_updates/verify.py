"""Independent intake for isolated dependency updates, never production approval."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from homelab import releases
from homelab.config import need
from security.node_updates import packages
from security.control_images import trial as control
from security.control_images.verify import REQUIRED_CHECKS
from security.custom_images.verify import scan_binding
from security.personal_data.functional import CHECKS
from security.personal_data import package_patch, policy
from security.personal_data.verify import overlay_context

SCOPE = ('live_services_changed','production_data_used','module_defaults_promoted',
         'private_configuration_uploaded','licenses_legally_cleared','stable_production_approval')
TARGETS = {'affine':{'CVE-2026-102992','CVE-2026-90711','CVE-2026-59873'},
           'kuma':{'CVE-2026-77414','CVE-2026-77415','CVE-2026-41242'}}
PHASES = {'original','parent','candidate'}


def verify_packages(name, phase, sbom):
    rows = packages.policy()['profiles'][name]
    if name == 'affine':
        rows.append(dict(name='tar', path='/app/node_modules/tar', before='7.5.22', version='7.5.22'))
        root = 'usr/local/lib/node_modules/npm'
        if phase == 'candidate':
            need(not any(p.get('name') == 'aquasecurity:trivy:FilePath' and
                         p.get('value', '').lstrip('/').startswith(root + '/')
                         for c in sbom['components'] for p in c.get('properties', [])),
                 'Unexpected standalone npm package tree in runtime image')
        else:
            rows.extend([dict(name='tar', path='/'+root+'/node_modules/tar', before='7.5.11'),
                         dict(name='npm', path='/'+root, before='10.9.8')])
    for row in rows:
        path = row['path'].lstrip('/') + '/package.json'
        match = [item for item in sbom['components'] if item.get('name') == row['name'] and
                 {'name':'aquasecurity:trivy:FilePath','value':path} in item.get('properties',[])]
        version = row['version'] if phase == 'candidate' else row['before']
        need(len(match) == 1 and match[0]['version'] == version and
             match[0]['purl'].split('?')[0] == f"pkg:npm/{row['name']}@{version}",
             'Expected npm package version and path missing from image SBOM')


def verify_lifecycle(name, record):
    expected = CHECKS if name == 'affine' else REQUIRED_CHECKS
    checks, details = record['checks'], record['details']
    need(isinstance(checks,list) and len(checks) == len(expected) and set(checks)==expected,
         'Missing upgrade or independent recovery checks')
    need(re.fullmatch('[a-f0-9]{64}', details['original_backup_manifest_sha256']),
         'Original backup not bound')
    if name == 'affine':
        observed = details['version_observations']
        need({('before','source'),('after','source'),('before','old-recovered'),
              ('after','fresh-candidate'),('after','candidate-recovered')} <=
             {(r['phase'],r['installation']) for r in observed}, 'Incomplete browser and recovery observations')
        helpers = set()
        for item in observed:
            phase = item['phase']
            images = item['service_images']
            app = record['images']['original' if phase == 'before' else 'candidate']
            need(item['application']==record['policy_input']['versions'][phase]
                 and item['package_version']==policy.TARGET_PATCHES[name][phase]
                 and item['runtime_smoke']=='perl-runtime-ok' and item['database']['version'].startswith('16.')
                 and 'vector' in item['database']['extensions']
                 and images['affine']==images['migration']==app, 'AFFiNE runtime binding changed')
            helpers.add((images['postgres'],images['redis']))
        need(len(helpers)==1, 'Supporting services changed during upgrade')


def verify(name, producer, record, sboms):
    need(name in TARGETS and re.fullmatch('[a-f0-9]{40}',producer) and
         record['kind']=='homelab-node-update-v1' and record['controller_commit']==producer
         and record['profile']==name and record['platform']=='linux/amd64'
         and record['scanner_version']=='0.77.0' and record['lock_sha256']==packages.LOCK_SHA256,
         'Mixed inputs or wrong release scope')
    need(all(record.get(k) is False for k in SCOPE) and all(record.get(k) is True for k in
         ('runtime_smoke','os_packages_preserved','runtime_settings_preserved')), 'Unexpected approval or missing checks')
    images = record['images']
    need(set(images)==set(record['scans'])==set(sboms)==set(record['contexts'])==PHASES
         and len(set(images.values()))==3 and all(re.fullmatch(r'sha256:[0-9a-f]{64}',s) for s in images.values()),
         'Distinct app outputs required for the baseline, parent and final build')
    frozen = record['frozen_databases']
    need(set(frozen)=={'db','java-db'} and all(r and all(re.fullmatch('[a-f0-9]{64}',v)
         for v in r.values()) for r in frozen.values()), 'Frozen scanner database missing')
    if name=='affine':
        scope = policy.read_policy()
        selected = policy.package_profile(name,scope['profiles'][name])
        original = overlay_context(name,name,record['os_build'],scope)
        parent = package_patch.context(package_patch.build_args(name,'0'))
    else:
        selected = control.read_policy()[name]
        original = {'sha256':selected['before'][name].split('@sha256:')[1]}
        files, args, identity = control.kuma_context(selected['after'][name],'0')
        parent = {'files':files,'sha256':identity}
        need(record['os_build']['context']==parent and record['os_build']['publisher_base_image_id']==images['original']
             and record['os_build']['build_args']==args,'Kuma publisher or build drift')
    context = packages.context(name,images['parent'],packages.expected(name))
    need(record['policy_input']==selected and record['contexts']==
         {'original':original,'parent':parent,'candidate':context},'Build source drift')
    verify_lifecycle(name,record)
    totals, issues, hashes = {}, {}, {}
    for phase in sorted(PHASES):
        image = images[phase]
        ctx = record['contexts'][phase]
        scan = scan_binding(record['scans'][phase],image,ctx)
        envelope = sboms[phase]
        bom = envelope['sbom']
        need(envelope['kind']=='homelab-custom-image-sbom' and envelope['controller_commit']==producer
             and envelope['built_image_id']==image and envelope['variant']==phase and envelope['module']==name
             and envelope['context_sha256']==ctx['sha256'] and envelope['production_data_used'] is False
             and envelope['legal_clearance'] is False and bom['bomFormat']=='CycloneDX',
             'SBOM source or output identity changed')
        verify_packages(name,phase,bom)
        totals[phase] = scan['vulnerability_counts']
        issues[phase] = {v['id'] for v in scan['vulnerabilities']}
        hashes[phase] = packages.digest(releases.json_bytes(bom))
    need(TARGETS[name] <= issues['parent'] and TARGETS[name].isdisjoint(issues['candidate']),
         'Targeted advisories were not removed in the matched scans')
    need(totals['candidate']['CRITICAL'] < totals['parent']['CRITICAL']
         and totals['candidate']['HIGH'] <= totals['parent']['HIGH'], 'Severity regression requires review')
    return {'controller':producer,'application':name,'checks_passed':len(record['checks']),
            'cleared_in_pair':sorted(TARGETS[name]),'severity_counts':totals,'images':images,
            'sbom_canonical_sha256':hashes,'lock_sha256':packages.LOCK_SHA256,
            'candidate_critical_rows':[v for v in record['scans']['candidate']['vulnerabilities']
                                       if v['severity']=='CRITICAL'], **dict.fromkeys(SCOPE,False)}


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile',choices=TARGETS,required=True)
    parser.add_argument('--producer',required=True)
    parser.add_argument('--reports',type=Path,required=True)
    args=parser.parse_args()
    def load(suffix):
        return json.loads((args.reports/(args.profile+'-'+suffix+'.json')).read_bytes())
    print(json.dumps(verify(args.profile,args.producer,load('proof'),
                            {s:load(s+'-sbom') for s in PHASES}),indent=2,sort_keys=True))
