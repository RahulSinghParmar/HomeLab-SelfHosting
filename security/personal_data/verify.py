"""Read-only intake of complete actual-image, same-major and independent recovery evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from homelab import releases
from homelab.config import need
from homelab.io import write_private
from security.custom_images.verify import scan_binding, expected_context as batch1_context
from security.personal_data.policy import (
    HERE, DIRECTORIES, SERVICE_KEYS, TARGET_PATCHES, read_policy, image_digest, changed_roles, package_profile,
)
from security.personal_data.functional import CHECKS, postgres_observation

FALSE_FLAGS={'production_services_changed','production_data_used','private_configuration_uploaded','module_defaults_promoted',
 'stable_production_approval','database_major_upgrade_tested','database_migration_interruption_tested',
 'physical_storage_recovery_tested','non_amd64_runtime_tested','encrypted_off_host_recovery_tested','licenses_legally_cleared'}


def overlay_context(name,role,source,record):
    option=record['overlays'][name][role];row=record['profiles'][name]
    user=source['publisher_runtime_user'] or '0'
    need(re.fullmatch(r'[A-Za-z0-9_.:-]+',user),'Invalid publisher runtime user')
    args={'BASE_IMAGE':row['after'][role],'RUNTIME_USER':user,'DEBIAN_SNAPSHOT':'20261211T000000Z'}
    if option['recipe']=='database-refresh':
        gosu=record['gosu']
        args.update(GOSU_BUILD_IMAGE=gosu['builder'],GOSU_SOURCE_URL=gosu['source_archive'],
                    GOSU_SOURCE_SHA256=gosu['source_archive_sha256'],GOSU_VERSION=gosu['version'],
                    OS_REFRESH='1' if option['os_refresh'] else '0',ALLOW_PGDG_DISABLE='1' if option['os_refresh'] else '0',
                    EXPECTED_POSTGRES_MAJOR=option['postgres_major'])
    files={'Dockerfile':HERE/(option['recipe']+'.Dockerfile'),
           'prepare-snapshot.sh':HERE/('firefly-prepare-snapshot.sh' if option['recipe']=='firefly-os-refresh' else 'prepare-snapshot.sh'),
           'freeze-debian-sources.sh':HERE.parent/'custom_images/freeze-debian-sources.sh'}
    hashes={name:hashlib.sha256(path.read_bytes().replace(b'\r\n',b'\n')).hexdigest() for name,path in files.items()}
    identity=hashlib.sha256(json.dumps({'files':hashes,'build_args':args},sort_keys=True).encode()).hexdigest()
    need(source['build_args']==args and source['context']=={'files':hashes,'sha256':identity}
         and re.fullmatch(r'sha256:[a-f0-9]{64}',source['publisher_base_image_id']), 'Custom build source or argument substitution')
    return {'files':hashes,'sha256':identity}


def verify(proof,sboms,name,producer):
    package_only = proof.get('kind') == 'homelab-personal-data-package-security'
    expected_identity = ('homelab-personal-data-package-security','personal-data-package-security-v1') if package_only else (
        'homelab-personal-data-security','personal-data-security-v1')
    need(name in DIRECTORIES and re.fullmatch('[a-f0-9]{40}',producer)
         and (proof.get('kind'),proof.get('contract'))==expected_identity
         and proof.get('controller_commit')==producer and proof.get('profile')==name and proof.get('platform')=='linux/amd64'
         and proof.get('status')=='validated-candidate-with-open-security-gates', 'Diagnostic, failure or mixed-source evidence is not acceptance')
    need(all(proof.get(key) is False for key in FALSE_FLAGS), 'Proof overstates deployment or recovery scope')
    need(isinstance(proof.get('checks'),list) and len(proof['checks'])==len(CHECKS) and set(proof['checks'])==CHECKS,
         'Complete, nonduplicated content and recovery checks required')
    record=read_policy();row=record['profiles'][name]
    patch = None
    if package_only:
        row = package_profile(name, row)
        patch = TARGET_PATCHES[name]
    need(proof['policy_input']==row and proof['details']['versions']==row['versions'], 'Reviewed image/version inputs differ')
    roles = (patch['role'],) if patch else row['before']
    keys={phase+'-'+role for phase in ('before','after') for role in roles}
    need(set(proof['scans'])==set(proof['contexts'])==set(proof['image_inputs'])==set(sboms)==keys,
         'Missing or extra application/database image surface')
    need(set(proof['frozen_database_files_sha256'])=={'db','java-db'} and
         all(files and all(re.fullmatch('[a-f0-9]{64}',value) for value in files.values())
             for files in proof['frozen_database_files_sha256'].values()), 'Frozen vulnerability databases missing')
    reduced={};hashes={};packages={}
    for phase in ('before','after'):
        for role in roles:
            reference = row[phase][role]
            key=phase+'-'+role;source=proof['image_inputs'][key];image=source['image_id']
            need(re.fullmatch(r'sha256:[a-f0-9]{64}',image), 'Actual runtime image ID required')
            if patch and phase=='after':
                from security.personal_data.package_patch import build_args, context as package_context
                baseline = proof['image_inputs']['before-'+role]
                user = source['build_args']['RUNTIME_USER']
                if 'publisher_runtime_user' in baseline:
                    need(user == (baseline['publisher_runtime_user'] or '0'), 'Package runtime user changed')
                args = build_args(name, user)
                context = package_context(args)
                need(source['kind']=='package-only-output' and source['base']==reference
                     and source['parent_image_id']==baseline['image_id'] and image!=baseline['image_id']
                     and source['candidate_image_id']==image and proof['effective_references'][phase][role]==image
                     and source['changed_packages']=={patch['package']:[patch['before'],patch['after']]}
                     and source['build_args']==args and source['context']==context,
                     'Package-only build provenance or transaction differs')
            elif (phase=='after' or patch) and role in record['overlays'][name]:
                need(source['kind']=='hardened-runtime-output' and source['base']==reference, 'Actual hardened runtime output required')
                context=overlay_context(name,role,source,record)
                need(proof['effective_references'][phase][role]==image, 'Hardened runtime reference does not match scanned output')
            elif name=='nextcloud' and phase=='after' and role=='app':
                need(source['kind']=='batch1-custom-output' and source['base']==reference, 'A Nextcloud base scan cannot replace the rebuilt output')
                context=batch1_context('nextcloud','after')
                need(proof['effective_references'][phase][role]==image, 'Nextcloud actual output binding missing')
            else:
                need(source['kind']=='official-runtime-image' and source['reference']==reference
                     and proof['effective_references'][phase][role]==reference, 'Publisher runtime reference substitution')
                context={'sha256':image_digest(reference).removeprefix('sha256:')}
            need(proof['contexts'][key]==context, 'Runtime source context drift')
            reduced[key]=scan_binding(proof['scans'][key],image,context);packages[key]=reduced[key]['package_count']
            bom=sboms[key]
            need(bom.get('kind')=='homelab-custom-image-sbom' and bom.get('controller_commit')==producer
                 and bom.get('module')==name and bom.get('variant')==key and bom.get('built_image_id')==image
                 and bom.get('context_sha256')==context['sha256'] and bom.get('production_data_used') is False
                 and bom.get('legal_clearance') is False and bom['sbom']['bomFormat']=='CycloneDX'
                 and isinstance(bom['sbom']['components'],list) and bom['sbom']['components'], 'Actual output SBOM source/image binding missing')
            hashes[key]=hashlib.sha256(releases.json_bytes(bom['sbom'])).hexdigest()
    changed=sorted(role for role in roles if proof['image_inputs']['before-'+role]['image_id']!=proof['image_inputs']['after-'+role]['image_id'])
    need(proof['changed_published_roles']==changed_roles(row) and proof['changed_actual_roles']==changed
         and proof['unchanged_image_revalidation'] is (not changed), 'Unchanged images cannot be reported as upgrades')
    observations=proof['details']['version_observations']
    required={('before','source'),('after','source'),('before','old-recovered'),('after','fresh-candidate'),('after','candidate-recovered')}
    need(len(observations)>=5 and required<={(item['phase'],item['installation']) for item in observations},
         'Actual original, upgraded and independent-recovery versions missing')
    for item in observations:
        need(item['phase'] in row['versions'] and item['application']==row['versions'][item['phase']], 'Observed application version mismatch')
        if row['database_family']:
            db=item['database'];need(isinstance(db,dict), 'Actual database version required')
            if name=='firefly':need(db['version'].startswith('10.11.'), 'MariaDB family changed')
            else:
                postgres_observation(json.dumps(db),row['database_family'])
                if name=='immich':need({'vector','vchord'}<=set(db['extensions']), 'Immich vector compatibility not proven')
                if name=='affine':need('vector' in db['extensions'], 'AFFiNE pgvector compatibility not proven')
    need(all(re.fullmatch('[a-f0-9]{64}',proof['details'][key]) for key in ('content_sha256','original_backup_manifest_sha256')),
         'Original nonempty content/consistent backup fingerprints missing')
    if name=='karakeep':need(proof['details'].get('derived_search_rebuilt_from_authoritative_bookmarks') is True,
                              'Karakeep search migration must rebuild only the derived index')
    result = {'kind':'homelab-personal-data-security-review','profile':name,'producer_controller_commit':producer,
        'status':'validated-candidate-with-open-security-gates','checks_passed':len(CHECKS),
        'counts':{key:value['vulnerability_counts'] for key,value in reduced.items()},'package_counts':packages,
        'changed_actual_roles':changed,'unchanged_image_revalidation':not changed,'sbom_canonical_sha256':hashes,
        'candidate_high_and_critical':{role:[item for item in reduced['after-'+role]['vulnerabilities'] if item['severity'] in ('CRITICAL','HIGH')]
                                       for role in roles},
        'licenses':{key:value['license_occurrences'] for key,value in reduced.items()},
        'live_images_scanned':False,'module_defaults_promoted':False,'stable_production_approval':False}
    if patch:
        result['package_patch'] = verify_package_patch(proof, reduced, sboms, name, patch)
    return result


def verify_package_patch(proof, scans, sboms, name, patch):
    role = patch['role']
    target = patch['package']
    # Match the runtime image, package and application fixture on each of the
    # independent installations, including the AFFiNE migration container.
    support = {}
    for row in proof['details']['version_observations']:
        phase = row['phase']
        images = row['service_images']
        need(set(images)==set(SERVICE_KEYS[name]) and row['package_version']==patch[phase]
             and row['runtime_smoke']==('sharp-roundtrip-ok' if name=='immich' else 'perl-runtime-ok'),
             'Package fixture or service observation missing')
        for service, key in SERVICE_KEYS[name].items():
            image = images[service]
            need(re.fullmatch(r'sha256:[a-f0-9]{64}', image), 'Running package profile image ID missing')
            if key==role:
                need(image==proof['image_inputs'][phase+'-'+role]['image_id'], 'Running and scanned package images differ')
            else:
                need(image==support.setdefault(service,image), 'Companion service changed between installations')
                need(proof['effective_references']['before'][key]==proof['effective_references']['after'][key],
                     'Companion image reference changed between installations')

    observations = {}
    for phase in ('before','after'):
        key = phase+'-'+role
        components = sboms[key]['sbom']['components']
        versions = {component.get('version') for component in components if component.get('name') == target
                    and component.get('purl','').startswith('pkg:deb/debian/'+target+'@')}
        need(versions=={patch[phase]}, 'Scanned SBOM package version differs from runtime')
        findings = sorted({row['id'] for row in scans[key]['vulnerabilities']
                           if row['package']==target and row['id'] in patch['advisories']})
        observations[phase] = {'package_version': patch[phase], 'target_advisories_observed': findings}
    need(bool(observations['before']['target_advisories_observed']) and not observations['after']['target_advisories_observed'],
         'Fresh scanner comparison did not demonstrate removal of the targeted package advisories')
    return {'package':target, 'suite':patch['suite'], 'advisories':list(patch['advisories']),
            'scans':observations, 'companion_image_ids':support}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile',choices=tuple(DIRECTORIES),required=True)
    parser.add_argument('--producer-sha',required=True)
    parser.add_argument('--reports',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    try:
        source,_,_=releases.source_files()
        proof=json.loads((args.reports/('personal-'+args.profile+'.json')).read_bytes())
        sboms={key:json.loads((args.reports/('personal-'+args.profile+'-'+key+'-sbom.json')).read_bytes()) for key in proof['image_inputs']}
        result=verify(proof,sboms,args.profile,args.producer_sha)
        write_private(args.output,{**result,'controller_commit':source})
        print(json.dumps({key:result[key] for key in ('profile','status','checks_passed','changed_actual_roles')}))
    except Exception as error:
        print(json.dumps({'status':'refused','error_class':type(error).__name__}),file=sys.stderr);raise SystemExit(2)
