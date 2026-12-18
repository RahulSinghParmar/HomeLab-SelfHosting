"""Verify bounded historical application evidence for a documentation handoff.

Reads only public, SHA256-locked assets. Does not execute the old source or use Docker.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from homelab import __version__, releases, security_review, security_upgrades
from homelab.config import need
from homelab.io import write_private

BASELINE = 'c8260be3b540e925820efaf3ba56303dbdd7d722'
ARCHIVE = 'HomeLab-SelfHosting-1.0.0-alpha.4.zip'
ARCHIVE_HASH = '97c6e287d60b464195c67f8a7c45fa8a62f114a3bbcb8b4008529aea24fb90a4'
PLATFORMS = {'windows-amd64', 'linux-amd64', 'linux-arm64', 'macos-amd64', 'macos-arm64'}
# Acceptance reconciliation reads published evidence; it is not application runtime.
RELEASE_TOOLING = {'tools/release_handoff_trial.py', 'tools/production_acceptance_trial.py', 'tools/validate_repository.py',
                   *(f'tools/validate_phase{phase}.py' for phase in range(4, 11))}


def support(root=ROOT):
    record = json.loads((root/'docs/release-support.json').read_bytes())
    need(record['contract'] == 'release-handoff-v1' and record['version'] == __version__
         and (re.fullmatch(r'1\.0\.0-rc\.\d+', __version__) or
              (__version__ == releases.INSTALLER_VERSION and record.get('release_scope') == releases.INSTALLER_SCOPE)),
         'Expected a prerelease or the scoped local installer')
    need(record['stable_publication_allowed'] is False and record['phase10_complete'] is False
         and record['general_catalog_installer'] is False
         and record['module_support'] == 'experimental-with-recorded-profiles', 'Unsupported support claim')
    need(set(record['platforms']) == PLATFORMS and len(record['platforms']) == len(PLATFORMS),
         'Explicit five-platform boundary required')
    catalog = json.loads((root/'catalog/services.json').read_bytes())
    expected = {row['id']: row['kind'] for row in catalog['modules']}
    rows = record['modules']
    need(len(rows) == len(expected) and {row['id'] for row in rows} == set(expected),
         'Complete unique module coverage required')
    matrix = (root/'docs/release-support.md').read_text(encoding='utf-8')
    for row in rows:
        need(set(row) == {'id', 'delivery', 'status', 'guide', 'evidence'}
             and row['delivery'] == expected[row['id']] and row['status'] == 'experimental',
             'Module delivery or evidence boundary changed')
        for field in ('guide', 'evidence'):
            relative = row[field]
            need(re.fullmatch(r'docs/[a-z0-9/-]+\.md', relative) and (root/relative).is_file(),
                 'Missing or unsafe support reference')
        need(']('+row['guide'].removeprefix('docs/')+')' in matrix, 'Matrix missing module guide')
    need(set(record['excluded_release_tooling']) == RELEASE_TOOLING
         and len(record['excluded_release_tooling']) == len(RELEASE_TOOLING), 'Runtime exclusion drift')
    baseline = record['baseline']
    need(baseline['controller_commit'] == BASELINE and baseline['release'] == 'v1.0.0-alpha.4'
         and baseline['assets'][ARCHIVE] == ARCHIVE_HASH, 'Unreviewed evidence baseline')
    expected_assets = {ARCHIVE, 'release-evidence.json', 'release-readiness.json', 'security-review.json',
                       *(f'stateful-upgrade-{name}.json' for name in ('kuma', 'firefly', 'paperless', 'vaultwarden'))}
    need(set(baseline['assets']) == expected_assets, 'Missing historical evidence assets')
    for name, digest in baseline['assets'].items():
        need(re.fullmatch(r'[a-zA-Z0-9.-]+', name) and re.fullmatch(r'[a-f0-9]{64}', digest),
             'Unsafe evidence name or hash')
    return record


def runtime_inputs(files):
    result = {}
    for name, payload in files.items():
        if name.startswith(('homelab/', 'modules/', 'tools/')) and name not in RELEASE_TOOLING:
            if name == 'homelab/__init__.py':
                payload, count = re.subn(rb'(?m)^__version__ = "[^"\r\n]+"$', b'__version__ = "<release>"', payload)
                need(count == 1, 'Unexpected version file shape')
            result[name] = hashlib.sha256(payload).hexdigest()
    need(result and 'homelab/__init__.py' in result, 'Missing runtime source')
    return result


def require_unchanged(current, previous):
    before, after = runtime_inputs(previous), runtime_inputs(current)
    need(before == after, 'Runtime inputs changed; historical application evidence cannot be reused')
    return after


def verify_current_source(proof, controller_sha, files):
    """Partial review only: never substitute this for full image/TLS verification."""
    need(proof.get('kind') == 'homelab-source-security-proof'
         and proof.get('contract') == security_review.CONTRACT
         and proof.get('controller_commit') == controller_sha
         and proof.get('tool_policy_sha256') == hashlib.sha256((ROOT/'modules/releases/security-tools.json').read_bytes()).hexdigest()
         and proof.get('services_changed') is False and proof.get('full_history') is True
         and proof.get('raw_reports_public') is False
         and type(proof.get('history_commits')) is int and proof['history_commits'] > 0,
         'Exact current source/history scanner proof required')
    need(set(proof['secret_scans']) == {'git-history', 'source-tree', 'release-kit'}, 'Missing source scan surface')
    for row in proof['secret_scans'].values():
        need(row.get('secrets_redacted') is True and row['finding_count'] == len(row['findings']),
             'Incomplete secret reduction')
        for finding in row['findings']:
            need(set(finding) == {'rule_id', 'path', 'line', 'commit', 'fingerprint_sha256', 'classification', 'review_binding_sha256'},
                 'Raw secret material forbidden')
        need(row == security_review.classify_secret_findings(row, files, controller_sha)
             and row['unreviewed_finding_count'] == 0, 'Unreviewed or stale secret classification')
    dependency = proof['dependencies']
    security_review.validate_reduced(dependency)
    expected = [row['source'] for row in releases.inventory(files)['package_locks']]
    need(dependency['status'] == 'scanned' and dependency['lockfiles_expected'] == expected
         and dependency['lockfiles_observed'] == expected, 'Current dependency coverage incomplete')
    return {'kind': 'homelab-current-source-only-review', 'controller_commit': controller_sha,
            'scan_time_utc': proof['scan_time_utc'], 'history_commits': proof['history_commits'],
            'unreviewed_secret_findings': 0, 'source_lockfiles_checked': expected,
            'source_dependency_vulnerability_counts': dependency['vulnerability_counts'],
            'image_review_performed': False, 'tls_review_performed': False,
            'full_security_acceptance': False, 'stable_publication_allowed': False}


def inspect_archive(payload):
    need(hashlib.sha256(payload).hexdigest() == ARCHIVE_HASH, 'Published archive hash changed')
    prefix = 'HomeLab-SelfHosting-1.0.0-alpha.4/'
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        members = archive.infolist()
        need(len(members) < 2000 and len({row.filename for row in members}) == len(members)
             and sum(row.file_size for row in members) < 32*1024*1024, 'Invalid archive inventory')
        need(all(row.filename.startswith(prefix) and not row.is_dir() for row in members), 'Archive root drift')
        manifest = json.loads(archive.read(prefix+'RELEASE-MANIFEST.json'))
        need(manifest['source_commit'] == BASELINE and manifest['version'] == '1.0.0-alpha.4'
             and manifest['stable_publication_allowed'] is False, 'Historical source identity drift')
        files = {}
        for name, digest in manifest['files'].items():
            releases.portable_name(name)
            files[name] = archive.read(prefix+name)
            need(hashlib.sha256(files[name]).hexdigest() == digest, 'Historical source member changed')
        need(set(archive.namelist()) == {prefix+name for name in [*files, 'RELEASE-MANIFEST.json']},
             'Unmanifested historical member')
    return files


def verify(baseline_dir, controller_sha):
    record = support()
    current, files, _ = releases.source_files()
    need(current == controller_sha, 'Current exact clean controller required')
    locked = {}
    for name, digest in record['baseline']['assets'].items():
        path = baseline_dir/name
        need(path.is_file() and not path.is_symlink() and path.stat().st_size < 20*1024*1024,
             'Missing or oversized historical evidence')
        payload = path.read_bytes()
        need(hashlib.sha256(payload).hexdigest() == digest, 'Historical artifact checksum changed')
        locked[name] = payload
    runtime = require_unchanged(files, inspect_archive(locked[ARCHIVE]))
    evidence = json.loads(locked['release-evidence.json'])
    readiness = json.loads(locked['release-readiness.json'])
    security = json.loads(locked['security-review.json'])
    need(evidence['source_commit'] == readiness['source_commit'] == security['controller_commit'] == BASELINE
         and evidence['stateful_checks_total'] == 52 and evidence['checks_per_module'] == 13,
         'Historical controller or check coverage changed')
    need(all(row['stable_publication_allowed'] is False and row['phase10_complete'] is False
             for row in (evidence, readiness, security)) and security['status'] == 'blocked',
         'Historical stable blockers cannot be waived')
    reviews = []
    for name in ('kuma', 'firefly', 'paperless', 'vaultwarden'):
        proof = json.loads(locked[f'stateful-upgrade-{name}.json'])
        review = security_upgrades.verify(proof, BASELINE)
        need(review['module'] == name and review['checks_passed'] == 13, 'Historical application proof changed')
        reviews.append(review)
    need(reviews == sorted(evidence['stateful_reviews'], key=lambda row: ('kuma', 'firefly', 'paperless', 'vaultwarden').index(row['module'])),
         'Application reviews do not match published evidence')
    need(len(readiness['blocking_gates']) == 10 and security['image_references_scanned'] == 54
         and security['operational_scan_errors'] == 0, 'Historical readiness/security coverage changed')
    return {'kind': 'homelab-release-handoff', 'contract': record['contract'], 'version': __version__,
            'controller_commit': current, 'status': 'handoff-verified-stable-blocked',
            'modules_documented': len(record['modules']), 'platforms_documented': record['platforms'],
            'historical_application_controller': BASELINE, 'historical_application_checks': 52,
            'historical_application_reviews': reviews, 'application_tests_reexecuted': False,
            'historical_security_observation_time_utc': security['source_scan_time_utc'],
            'historical_image_counts_by_reference_usage': security['image_counts_by_reference_usage'],
            'historical_assets_sha256': record['baseline']['assets'],
            'unchanged_runtime_inputs': len(runtime),
            'runtime_input_manifest_sha256': hashlib.sha256(releases.json_bytes(runtime)).hexdigest(),
            'blocking_gates': readiness['blocking_gates'], 'base_assessment_auto_ingests_security': False,
            'stable_publication_allowed': False, 'phase10_complete': False, 'production_services_changed': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-dir', type=Path, required=True)
    parser.add_argument('--controller-sha', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        report = verify(args.baseline_dir, args.controller_sha)
        write_private(args.output, report)
        print(json.dumps({key: report[key] for key in ('status', 'modules_documented', 'unchanged_runtime_inputs')}))
    except Exception as error:
        print(json.dumps({'status': 'refused', 'error_class': type(error).__name__}), file=sys.stderr)
        raise SystemExit(2)
