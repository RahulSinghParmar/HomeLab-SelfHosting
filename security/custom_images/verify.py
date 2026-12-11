"""Verify full custom-output evidence; diagnostics never grant acceptance."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from homelab import releases, security_review
from homelab.config import need
from homelab.io import write_private
from security.custom_images.builder import HERE, policy, sha

COMMON = {'application-consistent-pre-upgrade-backup', 'runtime-permissions-storage-limits-preserved',
          'upgraded-restart-persistence', 'controlled-candidate-outage', 'fresh-root-old-version-content-recovery',
          'old-recovery-restart-persistence', 'current-candidate-fresh-install', 'current-candidate-consistent-backup',
          'current-candidate-independent-content-recovery', 'current-candidate-recovered-restart-persistence',
          'unrelated-container-unchanged', 'owned-test-resources-cleaned'}
CHECKS = {
    'nextcloud': COMMON | {'baseline-nonempty-webdav-and-cron', 'baseline-smb-transfer',
                           'different-application-binary-version', 'upgraded-webdav-cron-and-smb'},
    'code-server': COMMON | {'baseline-nonempty-content-and-compiler', 'baseline-authenticated-rendered-editor',
                             'different-application-and-node-version', 'upgraded-original-content-and-compiler',
                             'upgraded-authenticated-editor', 'candidate-access-configuration-not-baked',
                             'candidate-unused-privileged-uid-helper-absent', 'upgraded-go-compiler-and-github-cli'},
}
FALSE_FLAGS = {'production_services_changed', 'production_data_used', 'deployed_image_exported',
               'private_configuration_uploaded', 'application_defaults_promoted', 'stable_production_approval',
               'schema_migration_interruption_tested', 'non_amd64_runtime_tested', 'licenses_legally_cleared',
               'extensions_transitive_content_fully_locked'}


def require_checks(module, checks):
    need(module in CHECKS and isinstance(checks, list) and len(checks) == len(CHECKS[module])
         and set(checks) == CHECKS[module], 'Full upgrade and independent recovery checks are required')


def expected_context(module, phase):
    record = policy()
    files = {}
    if module == 'code-server':
        files = {name: (ROOT/'modules/code-server/image'/name).read_bytes().replace(b'\r\n', b'\n')
                 for name in record['baseline_context_sha256']}
        if phase == 'after': files['Dockerfile'] = (HERE/'code-server.Dockerfile').read_bytes().replace(b'\r\n', b'\n')
    else:
        files['Dockerfile'] = (HERE/('nextcloud-baseline.Dockerfile' if phase == 'before' else 'nextcloud.Dockerfile')).read_bytes().replace(b'\r\n', b'\n')
    if phase == 'after': files['freeze-debian-sources.sh'] = (HERE/'freeze-debian-sources.sh').read_bytes().replace(b'\r\n', b'\n')
    hashes = {name: sha(payload) for name, payload in sorted(files.items())}
    return {'files': hashes, 'sha256': sha(releases.json_bytes(hashes))}


def scan_binding(scan, image, context):
    need(scan['built_image_id'] == image and scan['context_sha256'] == context['sha256'],
         'A base-image scan cannot substitute for the built custom output')
    reduced = {key: value for key, value in scan.items() if key not in ('built_image_id', 'context_sha256')}
    security_review.validate_reduced(reduced)
    need(reduced['status'] == 'scanned' and reduced['package_count'] > 0, 'Actual custom package scan missing')
    return reduced


def verify(proof, sboms, module, producer):
    need(module in CHECKS and re.fullmatch(r'[a-f0-9]{40}', producer)
         and proof.get('kind') == 'homelab-custom-image-security'
         and proof.get('contract') == 'custom-image-security-v1' and proof.get('controller_commit') == producer
         and proof.get('module') == module and proof.get('status') == 'passed-with-remaining-findings'
         and proof.get('actual_output_scanned') is True and proof.get('platform') == 'linux/amd64',
         'A diagnostic, failure or mixed-source report is not acceptance')
    need(all(proof.get(key) is False for key in FALSE_FLAGS), 'Custom-image proof overstates scope or approval')
    require_checks(module, proof['checks'])
    record = policy()
    if module == 'code-server':
        need(proof['image_hygiene']['after']['baked_access_configuration_present'] is False,
             'Candidate image contains baked access configuration')
        need(proof['image_hygiene']['after']['unused_privileged_uid_helper_and_passwordless_sudo_configuration_absent'] is True,
             'Candidate unused privileged UID helper remains')
    need(proof['base_inputs'] == record[module] and proof['images']['before'] != proof['images']['after'], 'Base/version inputs changed')
    need(set(proof['frozen_database_files_sha256']) == {'db', 'java-db'}
         and all(hashes and all(re.fullmatch(r'[a-f0-9]{64}', value) for value in hashes.values())
                 for hashes in proof['frozen_database_files_sha256'].values()), 'Frozen vulnerability database evidence missing')
    scans = {}; fingerprints = {}
    for phase in ('before', 'after'):
        image = proof['images'][phase]
        need(re.fullmatch(r'sha256:[a-f0-9]{64}', image), 'Actual built image ID required')
        context = expected_context(module, phase)
        need(proof['contexts'][phase] == context, 'Built source context differs from reviewed recipe')
        scans[phase] = scan_binding(proof['scans'][phase], image, context)
        bom = sboms[phase]
        need(bom.get('kind') == 'homelab-custom-image-sbom' and bom.get('controller_commit') == producer
             and bom.get('module') == module and bom.get('variant') == phase and bom.get('built_image_id') == image
             and bom.get('context_sha256') == context['sha256'] and bom.get('production_data_used') is False
             and bom.get('legal_clearance') is False and bom['sbom']['bomFormat'] == 'CycloneDX'
             and isinstance(bom['sbom']['components'], list) and len(bom['sbom']['components']) > 0,
             'SBOM source/image binding or package inventory missing')
        fingerprints[phase] = sha(releases.json_bytes(bom['sbom']))
        observed = proof['details']['observed_versions'][phase]
        if module == 'nextcloud': need(observed == record[module][phase]['version'], 'Actual Nextcloud binary mismatch')
        else: need(observed == {'code_server': record[module][phase]['version'], 'node': 'v'+record[module][phase]['node']['version']},
                   'Actual IDE/Node binaries mismatch')
        if module == 'code-server':
            selected = record[module][phase]
            tools = selected['developer_tool_versions'] if phase == 'before' else {key: selected[key]['version'] for key in ('go','github_cli')}
            need(proof['details']['observed_developer_tool_versions'][phase] == tools, 'Actual developer tool binaries mismatch')
    return {'kind': 'homelab-custom-image-security-review', 'module': module, 'producer_controller_commit': producer,
            'checks_passed': len(proof['checks']), 'status': 'validated-candidate-with-open-security-gates',
            'actual_output_image_ids': proof['images'], 'counts': {phase: scans[phase]['vulnerability_counts'] for phase in scans},
            'sbom_canonical_sha256': fingerprints,
            'remaining_candidate_critical': [row for row in scans['after']['vulnerabilities'] if row['severity'] == 'CRITICAL'],
            'critical_package_fix_reported': sum(row['severity'] == 'CRITICAL' and bool(row['fixed']) for row in scans['after']['vulnerabilities']),
            'candidate_automatically_promoted': False, 'live_images_scanned': False, 'stable_production_approval': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--module', choices=tuple(CHECKS), required=True)
    parser.add_argument('--producer-sha', required=True)
    parser.add_argument('--reports', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        source, _, _ = releases.source_files()
        proof = json.loads((args.reports/('custom-'+args.module+'.json')).read_bytes())
        sboms = {phase: json.loads((args.reports/('custom-'+args.module+'-'+phase+'-sbom.json')).read_bytes()) for phase in ('before', 'after')}
        result = verify(proof, sboms, args.module, args.producer_sha)
        write_private(args.output, {**result, 'controller_commit': source})
        print(json.dumps({key: result[key] for key in ('module', 'checks_passed', 'status', 'counts')}))
    except Exception as error:
        print(json.dumps({'status': 'refused', 'error_class': type(error).__name__}), file=sys.stderr)
        raise SystemExit(2)
