"""Reconcile locked published evidence without operating any application service."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from homelab import releases, security_review, security_upgrades
from homelab.config import need
from homelab.io import write_private

CONTRACT = 'production-acceptance-reconciliation-v1'
POLICY_SHA256 = '82a7f916f8f1d402352ce8774b108cc6e4f9209d579d6dd15dbc2433f785233e'
SECRET_GATE = 'maintained-secret-scanner-and-full-history-review'
SEVERITIES = ('CRITICAL', 'HIGH', 'MEDIUM', 'LOW', 'UNKNOWN')


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def policy(root=ROOT):
    payload = (root/'docs/acceptance-policy.json').read_bytes()
    need(digest(payload) == POLICY_SHA256, 'Changed acceptance intake requires implemented evidence review')
    value = json.loads(payload)
    need(value['contract'] == CONTRACT and len(value['gate_rules']) == 10
         and all(value[key] is False for key in ('stable_publication_allowed', 'phase10_complete', 'live_service_operations_allowed')),
         'Production or service-operation approval is forbidden')
    need([row['id'] for row in value['gate_rules'] if row['status'] == 'passed-for-assessed-release'] == [SECRET_GATE],
         'Only the scoped scanner gate is eligible for recognition')
    return value


def locked_files(directory, expected):
    result = {}
    need(directory.is_dir() and not directory.is_symlink(), 'Select a real public-evidence directory')
    for name, checksum in expected.items():
        need(re.fullmatch(r'[A-Za-z0-9.-]+', name), 'Unsafe evidence filename')
        path = directory/name
        need(path.is_file() and not path.is_symlink() and path.stat().st_size < 20*1024*1024,
             'Evidence missing, linked or oversized')
        payload = path.read_bytes()
        need(digest(payload) == checksum, 'Published evidence checksum mismatch')
        result[name] = payload
    return result


def zip_members(payload, expected=None):
    """Read bounded members without extracting or executing any archived file."""
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        members = archive.infolist()
        need(0 < len(members) < 2000 and len({row.filename for row in members}) == len(members)
             and sum(row.file_size for row in members) < 32*1024*1024
             and all(not row.is_dir() and row.file_size < 20*1024*1024 for row in members), 'Invalid evidence ZIP inventory')
        for row in members:
            releases.portable_name(row.filename)
        need(expected is None or set(archive.namelist()) == set(expected), 'Evidence ZIP coverage mismatch')
        files = {row.filename: archive.read(row) for row in members}
    if expected is not None:
        need(all(digest(files[name]) == checksum for name, checksum in expected.items()), 'Nested evidence checksum mismatch')
    return files


def frozen_source(payload, specification):
    version = specification['assessed_release'].removeprefix('v')
    prefix = 'HomeLab-SelfHosting-'+version+'/'
    members = zip_members(payload)
    manifest = json.loads(members[prefix+'RELEASE-MANIFEST.json'])
    need(manifest['source_commit'] == specification['assessed_commit'] and manifest['version'] == version
         and manifest['stable_publication_allowed'] is False, 'Assessed source identity changed')
    need(set(members) == {prefix+name for name in [*manifest['files'], 'RELEASE-MANIFEST.json']}, 'Unmanifested source member')
    files = {name: members[prefix+name] for name in manifest['files']}
    need(all(digest(files[name]) == checksum for name, checksum in manifest['files'].items()), 'Assessed source member changed')
    return files


def source_review(proof, published, source, assessed_commit):
    need(proof['controller_commit'] == published['controller_commit'] == assessed_commit
         and proof['kind'] == 'homelab-source-security-proof' and proof['contract'] == security_review.CONTRACT
         and published['kind'] == 'homelab-current-source-only-review'
         and proof['scan_time_utc'] == published['scan_time_utc'] and proof['full_history'] is True
         and proof['raw_reports_public'] is False and proof['services_changed'] is False
         and proof['tool_policy_sha256'] == digest(source['modules/releases/security-tools.json'])
         and proof['history_commits'] == published['history_commits'] > 0,
         'Incomplete or mixed-source scanner evidence')
    scans = proof['secret_scans']
    need(set(scans) == {'git-history', 'source-tree', 'release-kit'}, 'All three secret surfaces required')
    for row in scans.values():
        need(row['secrets_redacted'] is True and row['finding_count'] == len(row['findings'])
             and row['unreviewed_finding_count'] == 0 and row['reviewed_false_positive_count'] == row['finding_count'],
             'Secret review incomplete')
        for finding in row['findings']:
            need(set(finding) == {'rule_id', 'path', 'line', 'commit', 'fingerprint_sha256', 'classification', 'review_binding_sha256'}
                 and finding['classification'] in ('reviewed-documentation', 'verified-generated-file-checksum')
                 and all(re.fullmatch(r'[a-f0-9]{64}', finding[key]) for key in ('fingerprint_sha256', 'review_binding_sha256')),
                 'Raw or unreviewed secret observation')
    dependencies = proof['dependencies']
    security_review.validate_reduced(dependencies)
    locks = [row['source'] for row in releases.inventory(source)['package_locks']]
    need(dependencies['status'] == 'scanned' and dependencies['lockfiles_expected'] == dependencies['lockfiles_observed'] == locks
         and dependencies['vulnerability_counts'] == published['source_dependency_vulnerability_counts']
         and published['source_lockfiles_checked'] == locks and published['unreviewed_secret_findings'] == 0
         and all(published[key] is False for key in ('full_security_acceptance', 'image_review_performed', 'tls_review_performed', 'stable_publication_allowed')),
         'Source dependency coverage or partial-review boundary changed')
    return {'assessed_commit': assessed_commit, 'observation_time_utc': proof['scan_time_utc'],
            'history_commits': proof['history_commits'], 'unreviewed_secret_findings': 0,
            'reviewed_observations': sum(row['finding_count'] for row in scans.values()),
            'source_dependency_counts': dependencies['vulnerability_counts'], 'lockfiles': locks,
            'rerun_by_this_review': False, 'scope': 'locked published source, history and release kit only'}


def image_role(reference, sources, source):
    if reference == json.loads(source['modules/portainer/images.json'])['engine_image']:
        return 'nested-validation-engine'
    if reference in (json.loads(source['modules/code-server/build.json'])['code_server']['image'],
                     json.loads(source['modules/nextcloud/images.json'])['app']):
        return 'custom-build-base'
    if any('/browser/' in name or name.endswith('/browser.json') for name in sources):
        return 'browser-validation'
    if any(name.startswith('modules/beszel-windows-host/') for name in sources):
        return 'build-stage'
    return 'application-or-supporting-runtime'


def image_review(scan, inventory, source, expected_commit):
    need(scan['controller_commit'] == expected_commit and scan['status'] == 'blocked'
         and all(scan[key] is False for key in ('stable_publication_allowed', 'phase10_complete', 'custom_builds_scanned', 'non_amd64_images_scanned', 'licenses_legally_cleared', 'services_changed')),
         'Image review overstates scope or approval')
    references = {row['reference']: row for row in inventory['digest_references']}
    rows = scan['images']
    need(len(rows) == len(references) == 54 and {row['image'] for row in rows} == set(references), 'Image reference coverage changed')
    totals = {}; roles = {}; triage = []
    for row in rows:
        security_review.validate_reduced(row)
        need(row['status'] == 'scanned', 'Image scan error cannot be dropped from review')
        info = references[row['image']]; usage = info['usage']
        total = totals.setdefault(usage, {'image_references': 0, 'operational_scan_errors': 0, 'vulnerability_counts': Counter()})
        total['image_references'] += 1; total['vulnerability_counts'].update(row['vulnerability_counts'])
        if usage == 'module-or-build':
            role = image_role(row['image'], info['sources'], source)
            group = roles.setdefault(role, {'references': 0, 'critical': 0, 'high': 0})
            group['references'] += 1
            group['critical'] += row['vulnerability_counts']['CRITICAL']; group['high'] += row['vulnerability_counts']['HIGH']
            triage.append({'reference': row['image'], 'role': role, 'sources': info['sources'],
                           'critical': row['vulnerability_counts']['CRITICAL'], 'high': row['vulnerability_counts']['HIGH'],
                           'critical_package_fixes_reported': sum(item['severity'] == 'CRITICAL' and bool(item['fixed']) for item in row['vulnerabilities'])})
    for row in totals.values():
        row['vulnerability_counts'] = {name: row['vulnerability_counts'][name] for name in SEVERITIES}
    need(totals == scan['image_counts_by_reference_usage'] and scan['operational_scan_errors'] == 0
         and scan['image_references_scanned'] == len(references), 'Image counts do not match published evidence')
    return {'observation_time_utc': scan['source_scan_time_utc'], 'controller_commit': expected_commit,
            'counts_by_reference_usage': totals, 'module_build_roles': roles,
            'module_build_triage': sorted(triage, key=lambda row: (-row['critical'], -row['high'], row['reference'])),
            'custom_outputs_scanned': False, 'non_amd64_images_scanned': False, 'licenses_cleared': False,
            'live_inventory_checked': False, 'new_scan_performed': False,
            'count_scope': 'package/advisory occurrences in source-referenced images; not live exploitability or confirmed installed containers',
            'package_fix_is_publisher_image_fix': False}


def reconcile(directory, root=ROOT):
    specification = policy(root)
    assets = locked_files(directory, specification['assets'])
    source = frozen_source(assets['HomeLab-SelfHosting-1.0.0-rc.1.zip'], specification)
    parsed = {name: json.loads(payload) for name, payload in assets.items() if name.endswith('.json')}
    evidence = parsed['release-evidence.json']; base = parsed['release-readiness.json']; handoff = parsed['release-handoff.json']
    commit = specification['assessed_commit']; previous = specification['historical_application_commit']
    need(evidence['source_commit'] == base['source_commit'] == handoff['controller_commit'] == commit
         and evidence['current_source_jobs_passed'] == 14 and sum(row['successful_jobs'] for row in evidence['ci']) == 14
         and evidence['phase10_complete'] is False and evidence['stable_publication_allowed'] is False
         and evidence['production_services_changed'] is False and base['status'] == 'blocked'
         and base['stable_publication_allowed'] is False and base['phase10_complete'] is False,
         'Published candidate source or approval boundary changed')
    frozen = json.loads(source['docs/release-support.json'])['baseline']
    historical = zip_members(assets['historical-alpha4-evidence.zip'], frozen['assets'])
    scan = json.loads(historical['security-review.json'])
    inventory = parsed['dependency-inventory.json']
    observed = source_review(parsed['security-source.json'], evidence['current_source_review'], source, commit)
    images = image_review(scan, inventory, source, previous)
    need(images['counts_by_reference_usage'] == evidence['image_security_evidence']['counts_by_reference_usage']
         and evidence['image_security_evidence']['historical'] is True
         and evidence['image_security_evidence']['new_image_scan_performed'] is False,
         'Historical image results must retain their original source')
    profile_policy = json.loads(source['modules/releases/security-upgrades.json'])
    for name in ('kuma', 'firefly', 'paperless', 'vaultwarden'):
        proof = json.loads(historical[f'stateful-upgrade-{name}.json'])
        profile = profile_policy['modules'][name]
        need(proof['controller_commit'] == previous and proof['module'] == name and proof['platform'] == 'linux/amd64'
             and proof['candidate_version'] == profile['version'] and proof['after_images'] == profile['services']
             and len(proof['checks']) == 13 and set(proof['checks']) == security_upgrades.CHECKS
             and all(proof[key] is False for key in security_upgrades.REFUSALS), 'Historical application scope changed')
    first = parsed['release-first-run-summary.json']
    need(first['controller_commit'] == commit and first['targets'] == ['linux', 'macos', 'windows']
         and first['checks_per_target'] == 11 and first['source_reproducible_across_three_platforms'] is True
         and first['application_installation_tested'] is False, 'Source first-run is not a full application installation')
    need('every selected root and protected API returned **403**' in source['docs/validation/access-validation.md'].decode()
         and '## Synthetic screenshot guide' in source['docs/validation/operator-walkthrough.md'].decode(),
         'Partial access or screenshot record changed')
    ids = [row['id'] for row in specification['gate_rules']]
    need(base['blocking_gates'] == [{'id': name, 'status': 'unverified'} for name in ids]
         and evidence['blocking_gates'] == base['blocking_gates'], 'Every original gate must be preserved')
    gates = [dict(row, base_status='unverified', evidence_scope=(commit if row['id'] == SECRET_GATE else 'see scoped evidence and required acceptance'))
             for row in specification['gate_rules']]
    counts = dict(Counter(row['status'] for row in gates))
    return {'kind': 'homelab-production-acceptance-reconciliation', 'contract': CONTRACT,
            'assessed_release': specification['assessed_release'], 'assessed_release_commit': commit,
            'verifier_source_sha256': digest((root/'tools/production_acceptance_trial.py').read_bytes()),
            'policy_sha256': POLICY_SHA256, 'evidence_assets_sha256': specification['assets'],
            'status': 'blocked', 'base_report_preserved': True, 'base_gate_count': len(gates), 'gate_counts': counts,
            'open_gate_count': sum(row['status'] != 'passed-for-assessed-release' for row in gates), 'gates': gates,
            'source_scanner': observed, 'image_security': images,
            'scoped_validation': {'source_first_run_checks_per_target': 11, 'source_first_run_targets': first['targets'],
                                  'historical_application_controller': previous, 'historical_application_checks': 52,
                                  'application_tests_reexecuted': False, 'independent_human_installation_proven': False,
                                  'screenshots_reverified': False, 'external_runtime_retested': False},
            'security_work_order': specification['security_work_order'],
            'stable_publication_allowed': False, 'phase10_complete': False, 'production_services_changed': False,
            'current_workspace_security_assessed': False, 'scope': 'locked published RC1 evidence; no current server or new source security certification'}


def check_snapshot(report, root=ROOT):
    need(json.loads((root/'docs/validation/production-acceptance.json').read_bytes()) == report,
         'Committed reconciliation snapshot differs from verified evidence')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('validate', 'review'))
    parser.add_argument('--evidence-dir', type=Path)
    parser.add_argument('--controller-sha')
    parser.add_argument('--check-snapshot', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        if args.action == 'validate':
            policy(); print('PASS: locked acceptance intake; stable approval and service operations remain forbidden')
        else:
            need(args.evidence_dir is not None and args.output is not None, 'Evidence and private output paths required')
            current, _, _ = releases.source_files()
            need(current == args.controller_sha, 'Exact clean verifier controller required')
            report = reconcile(args.evidence_dir)
            if args.check_snapshot: check_snapshot(report)
            write_private(args.output, {**report, 'controller_commit': current})
            print(json.dumps({key: report[key] for key in ('status', 'gate_counts', 'open_gate_count', 'assessed_release')}))
    except Exception as error:
        print(json.dumps({'status': 'refused', 'error_class': type(error).__name__}), file=sys.stderr)
        raise SystemExit(2)
