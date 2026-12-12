"""Verify successful image, authentication and recovery evidence independently."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from homelab.config import need
from homelab import releases
from homelab.io import write_private
from security.control_images.trial import PROFILES, image_digest, kuma_context, read_policy
from security.custom_images.verify import scan_binding

REQUIRED_CHECKS = {
    'baseline-authentication-and-content', 'quiesced-original-backup',
    'candidate-preserves-runtime-restrictions', 'upgrade-original-authentication-and-content',
    'candidate-outage-and-restart-persistence', 'independent-original-image-recovery',
    'candidate-fresh-install-and-backup', 'independent-candidate-recovery-and-restart',
    'owned-containers-volumes-networks-removed',
}
SCOPE_FLAGS = ('production_data_used', 'live_services_changed', 'module_defaults_changed',
               'stable_production_approval', 'licenses_legally_cleared')


def verify(profile, producer, proof, sboms):
    selected = read_policy()[profile]
    need(re.fullmatch(r'[a-f0-9]{40}', producer) and proof['controller_commit'] == producer
         and proof['kind'] == 'control-image-security-proof' and proof['profile'] == profile
         and proof['platform'] == 'linux/amd64' and proof['policy_input'] == selected,
         'Full exact-source profile required')
    need(all(proof.get(key) is False for key in SCOPE_FLAGS), 'Proof exceeds its isolated scope')
    need(len(proof['checks']) == len(REQUIRED_CHECKS) and set(proof['checks']) == REQUIRED_CHECKS,
         'Application and independent recovery checks are incomplete')
    need(re.fullmatch(r'[a-f0-9]{64}', proof['details']['original_backup_manifest_sha256']),
         'Original backup verification missing')
    details = proof['details']
    if profile == 'portainer':
        versions = details['observed_upgrade_versions']
        need(versions['portainer_version'] == selected['candidate_version']
             and versions['engine_version'].startswith('29.'), 'Observed Portainer or nested-engine version differs')
    if profile == 'matrix':
        observations = details['version_observations']
        expected_copies = {('source', 'before'), ('source', 'after'), ('old-recovered', 'before'),
                           ('fresh', 'after'), ('candidate-recovered', 'after')}
        need(expected_copies <= {(row['copy'], row['phase']) for row in observations}
             and details['signing_identity_preserved'] is True
             and details['authenticated_media_and_room'] is True, 'Matrix identity or independent recovery missing')
        for row in observations:
            need(re.match(r'^15\.\d+(?:\s|$)', row['postgres']) and (
                row['phase'] == 'before' or (
                    row['synapse'] == selected['matrix_images']['synapse']['version']
                    and row['element'] == selected['matrix_images']['element']['version'])),
                'Observed Matrix component version differs')
    databases = proof['frozen_databases']
    need(set(databases) == {'db', 'java-db'} and all(
        values and all(re.fullmatch(r'[a-f0-9]{64}', sha) for sha in values.values())
        for values in databases.values()), 'Frozen scanner databases missing')
    keys = {f'{phase}-{role}' for phase in ('before', 'after') for role in selected[phase]}
    need(set(proof['scans']) == set(proof['image_inputs']) == set(proof['contexts']) == set(sboms) == keys,
         'Image and SBOM coverage differs from policy')
    summary = {}
    for phase in ('before', 'after'):
        for role, reference in selected[phase].items():
            key = f'{phase}-{role}'
            image = proof['image_inputs'][key]
            iid = image['image_id']
            need(re.fullmatch(r'sha256:[a-f0-9]{64}', iid), 'Actual runtime image ID missing')
            if profile == 'kuma' and phase == 'after':
                user = image['publisher_runtime_user'] or '0'
                need(re.fullmatch(r'[A-Za-z0-9_.:-]+', user), 'Unsupported runtime user')
                files, arguments, identity = kuma_context(reference, user)
                context = {'sha256': identity, 'files': files}
                need(image['kind'] == 'hardened-runtime-output' and image['base'] == reference
                     and image['build_args'] == arguments
                     and image['publisher_base_image_id'] == proof['image_inputs']['before-kuma']['image_id']
                     and iid != image['publisher_base_image_id'], 'Actual rebuilt Kuma image required')
            else:
                context = {'sha256': image_digest(reference).removeprefix('sha256:')}
                need(image['kind'] == 'official-runtime-image' and image['reference'] == reference,
                     'Publisher image identity changed')
            need(proof['contexts'][key] == context, 'Image context changed')
            scan = scan_binding(proof['scans'][key], iid, context)
            bom = sboms[key]
            need(bom['kind'] == 'homelab-custom-image-sbom' and bom['controller_commit'] == producer
                 and bom['module'] == profile and bom['variant'] == key and bom['built_image_id'] == iid
                 and bom['context_sha256'] == context['sha256'] and bom['production_data_used'] is False
                 and bom['legal_clearance'] is False and bom['sbom']['bomFormat'] == 'CycloneDX'
                 and isinstance(bom['sbom']['components'], list), 'SBOM does not describe the scanned image')
            summary[key] = {
                'image': image, 'context': context, 'counts': scan['vulnerability_counts'],
                'package_count': scan['package_count'], 'license_occurrences': scan['license_occurrences'],
                'resolved_scan_sha256': scan['canonical_report_sha256'],
                'sbom_sha256': hashlib.sha256(releases.json_bytes(bom['sbom'])).hexdigest(),
            }
            if phase == 'after':
                summary[key]['high_and_critical'] = [finding for finding in scan['vulnerabilities']
                                                     if finding['severity'] in ('HIGH', 'CRITICAL')]
    return {'profile': profile, 'producer_controller_commit': producer, 'images': summary,
            'checks': proof['checks'], 'details': proof['details'], 'frozen_databases': databases,
            'stable_production_approval': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=PROFILES, required=True)
    parser.add_argument('--producer-sha', required=True)
    parser.add_argument('--reports', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    proof = json.loads((args.reports / f'{args.profile}-proof.json').read_bytes())
    sboms = {key: json.loads((args.reports / f'{args.profile}-{key}-sbom.json').read_bytes())
             for key in proof['image_inputs']}
    result = verify(args.profile, args.producer_sha, proof, sboms)
    write_private(args.output, result)
    print(json.dumps({'profile': args.profile, 'checks': len(result['checks'])}))
