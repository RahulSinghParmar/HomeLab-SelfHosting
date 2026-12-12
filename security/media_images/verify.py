"""Independent intake of complete media/helper evidence and SBOMs."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from homelab.config import need
from homelab.io import write_private
from homelab.releases import json_bytes
from security.custom_images.verify import scan_binding
from security.media_images.helpers import browser_context
from security.media_images.fixtures import ARR
from security.media_images.trial import GROUPS, SPECIAL, policy, selected_images
from security.personal_data.policy import image_digest

MEDIA_CHECKS = {
    'baseline-application-state','stopped-pre-upgrade-backup','restrictions-preserved',
    'original-state-after-upgrade-and-restart','fresh-root-original-image-recovery',
    'fresh-candidate-consistent-backup','independent-candidate-restore-and-restart','owned-resources-cleaned',
}
SPECIAL_CHECKS = {
    'jellyfin': {'same-image-authenticated-direct-play','built-in-archive-content-verified',
                 'independent-built-in-archive-recovery','recovered-playback-after-normal-restart','owned-resources-cleaned'},
    'browser': {'before-browser-authenticated-download','after-browser-authenticated-download',
                'matching-pinned-package-and-browser-update','owned-resources-cleaned'},
}


def verify(profile, producer, proof, sboms):
    expected = SPECIAL_CHECKS.get(profile,MEDIA_CHECKS)
    need(proof['kind']=='homelab-media-image-proof' and proof['profile']==profile
         and re.fullmatch(r'[a-f0-9]{40}',producer) and proof['controller_commit']==producer
         and proof['platform']=='linux/amd64', 'Exact successful media producer required')
    need(expected == set(proof['checks']) and len(proof['checks']) == len(expected),
         'Incomplete media recovery or compatibility checks')
    need(all(proof.get(flag) is False for flag in ('live_services_changed','production_data_used','stable_production_approval')),
         'Media proof exceeds approved scope')
    data = policy()
    selected = selected_images(profile,data)
    details = proof['details']
    if profile in GROUPS:
        labels = {'original':'before','upgraded':'after','upgraded-restart':'after','recovered-old':'before',
                  'candidate-fresh':'after','recovered-candidate':'after','recovered-restart':'after'}
        need(set(details['versions'])==set(details['content'])==set(labels), 'Missing separate media installations')
        for label, phase in labels.items():
            versions = {role:data['components'][role][phase]['version'] for role in GROUPS[profile]}
            content = details['content'][label]
            need(details['versions'][label]==versions and set(content)==set(versions),
                 'Media profile contents or versions differ')
            for role, row in content.items():
                if role in ARR:
                    need(type(row.get('profile_id')) is int and row['profile_id'] > 0
                         and row.get('api_key_protected') is True, 'Persisted authenticated Servarr profile required')
                elif role == 'bazarr':
                    need(row == {'settings_persisted': True, 'authenticated_status': True},
                         'Persisted authenticated Bazarr settings required')
                elif role == 'qbittorrent':
                    need(row == {'authenticated_preferences': True, 'peer_discovery_disabled': True,
                                 'empty_task_list': True}, 'Persisted private qBittorrent settings required')
                elif role == 'seerr':
                    need(row == {'settings_persisted': True, 'external_account_integration_tested': False},
                         'Persisted Seerr settings required')
        for source, restarts in {'original':('upgraded','upgraded-restart','recovered-old'),
                                 'candidate-fresh':('recovered-candidate','recovered-restart')}.items():
            need(all(details['content'][label] == details['content'][source] for label in restarts),
                 'Application content changed after upgrade, restart or independent recovery')
        need(set(details['snapshots'])=={'original-backup','candidate-backup'} and all(
            re.fullmatch(r'[a-f0-9]{64}',snapshot['sha256']) and snapshot['sqlite_checked'] >= (0 if profile=='media-client' else 1)
            for snapshot in details['snapshots'].values()), 'Incomplete stopped database/backup evidence')
    elif profile=='jellyfin':
        need(details['publisher_image_unchanged'] is True and details['version']=='12.4'
             and all(re.fullmatch(r'[a-f0-9]{64}',details[key])
                     for key in ('built_in_archive_sha256','original_media_sha256')), 'Jellyfin direct-play recovery incomplete')
    else:
        need(details['before']['playwright']=='1.64.0'
             and details['after']['playwright']==data['helpers']['playwright']['release']['tag'].removeprefix('v')
             and details['before']['chromium']!=details['after']['chromium']
             and all(details[phase]['authenticated_download_exact'] is True
                     and details[phase]['separate_session_denied'] is True for phase in ('before','after')),
             'Matching browser binaries and authenticated synthetic content are required')
    db = proof['frozen_databases']
    need(set(db)=={'db','java-db'} and all(rows and all(re.fullmatch(r'[a-f0-9]{64}',sha) for sha in rows.values())
                                         for rows in db.values()), 'Frozen scanner input missing')
    keys = {f'{phase}-{role}' for phase in selected for role in selected[phase]}
    need(keys==set(proof['scans'])==set(proof['image_inputs'])==set(proof['contexts'])==set(sboms),
         'Complete actual image and SBOM coverage required')
    reduced = {}
    for phase in ('before','after'):
        for role, reference in selected[phase].items():
            key = f'{phase}-{role}'
            source = proof['image_inputs'][key]
            iid = source['image_id']
            need(re.fullmatch(r'sha256:[a-f0-9]{64}',iid), 'Actual runtime image ID missing')
            if profile=='browser':
                context = browser_context(phase,reference)
                need(source['kind']=='actual-browser-helper' and source['base']==reference,
                     'Publisher base does not represent the built browser helper')
            else:
                context = {'sha256':image_digest(reference)[7:]}
                need(source['kind']=='official-runtime-image' and source['reference']==reference,
                     'Publisher image substitution refused')
                if phase=='after':
                    approved = data['helpers'][role]['after'] if profile=='jellyfin' else data['components'][role]['after']
                    need(iid==approved['image_id'],'Actual image config ID differs from publisher metadata')
            need(proof['contexts'][key]==context,'Media image context differs')
            scan = scan_binding(proof['scans'][key],iid,context)
            bom = sboms[key]
            need(bom['controller_commit']==producer and bom['module']==profile and bom['variant']==key
                 and bom['built_image_id']==iid and bom['context_sha256']==context['sha256']
                 and bom['legal_clearance'] is False and bom['production_data_used'] is False
                 and bom['sbom']['bomFormat']=='CycloneDX' and isinstance(bom['sbom']['components'],list),
                 'SBOM image or producer mismatch')
            reduced[key] = {'image':source,'context':context,'counts':scan['vulnerability_counts'],
                            'packages':scan['package_count'],'licenses':scan['license_occurrences'],
                            'scan_sha256':scan['canonical_report_sha256'],
                            'sbom_sha256':hashlib.sha256(json_bytes(bom['sbom'])).hexdigest()}
            if phase=='after':
                reduced[key]['critical_and_high'] = [item for item in scan['vulnerabilities']
                                                     if item['severity'] in ('CRITICAL','HIGH')]
    return {'profile':profile,'producer_controller_commit':producer,'checks':proof['checks'],'details':details,
            'images':reduced,'frozen_databases':db,'stable_production_approval':False}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile',choices=(*GROUPS,*SPECIAL),required=True)
    parser.add_argument('--producer-sha',required=True)
    parser.add_argument('--reports',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    name=args.profile
    proof=json.loads((args.reports/f'{name}-proof.json').read_bytes())
    sboms={key:json.loads((args.reports/f'{name}-{key}-sbom.json').read_bytes()) for key in proof['image_inputs']}
    result=verify(name,args.producer_sha,proof,sboms)
    write_private(args.output,result)
    print(json.dumps({'profile':name,'checks':len(result['checks'])}))
