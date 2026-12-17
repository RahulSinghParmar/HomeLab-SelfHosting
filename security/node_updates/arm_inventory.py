"""Read-only, registry-only review of two publisher ARM64 children on a hosted x64 runner."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from homelab import security_review
from homelab.config import need
from homelab.io import write_private
from security.custom_images.builder import Build, file_sha, hosted_guard
from security.license_review.verify import download, registry_access, sha
from security.reconcile import reconcile


SCOPE = {
    'kind': 'homelab-arm-publisher-inventory-v1', 'platform': 'linux/arm64',
    'scanner_version': '0.77.0', 'image_source': 'remote', 'publisher_only': True,
    'applications_executed': False, 'custom_outputs_scanned': False, 'recovery_verified': False,
    'production_data_used': False, 'production_services_changed': False,
    'legal_clearance': False, 'module_defaults_promoted': False,
    'stable_production_approval': False, 'stable_publication_allowed': False,
}
PINNED = {
    'affine': (
        'after-affine',
        'ghcr.io/toeverything/affine:0.27.4@sha256:b649f5ce2384ffdf13c23bccf81d759e15973d59d0b0058af65d895a84373099',
        'sha256:adb3cea3eb4a50a6116dbab7dc045252b54ede3e73828a85a58daf78da3b1f6d',
        'sha256:b8894488fc5caa2fd4c63f2b53996c55bf5926452ec56f90587a565cfd5a4ee6'),
    'kuma': (
        'after-kuma',
        'louislam/uptime-kuma:2.5.13-slim@sha256:4028be66c425621731407e992343d486f7b74e4e28956de032ce85552285beaa',
        'sha256:575876c339423071614950dc7d3d7b5b3c4da3a61ea16700264a12fb17c5cee5',
        'sha256:4cb0e504c5aa5776b47c8487dc9518271c9012f60fa6038b714f6b01382edc5d'),
}


def selection():
    records = reconcile()['roles']
    result = {}
    for name, (variant, reference, child, config) in PINNED.items():
        matches = [r['reference'] for r in records if (r['profile'], r['variant']) == (name, variant)]
        need(matches == [reference], 'Publisher reference or selected role changed')
        result[name] = {'variant': variant, 'reference': reference, 'platform_manifest': child,
                        'image_id': config, 'scan_reference': reference.split(':')[0] + '@' + child}
    return result


def check_registry(row):
    base, headers = registry_access(row['reference'])

    def get(digest, kind='manifests'):
        raw = download(base + kind + '/' + digest, headers=headers)
        need('sha256:' + sha(raw) == digest, 'Registry content digest mismatch')
        return json.loads(raw)

    index = get(row['reference'].split('@')[1])
    children = [r['digest'] for r in index['manifests'] if r.get('platform', {}).get('os') == 'linux'
                and r['platform'].get('architecture') == 'arm64']
    need(children == [row['platform_manifest']], 'Expected one pinned Linux ARM64 child')
    image = get(children[0])
    need(image['config']['digest'] == row['image_id'] and image['layers'], 'Wrong image configuration')
    cfg = get(row['image_id'], 'blobs')
    need((cfg['os'], cfg['architecture']) == ('linux', 'arm64'), 'Wrong publisher platform')


def reduce_scan(raw, row):
    metadata = raw['Metadata']
    cfg = metadata['ImageConfig']
    need(raw['ArtifactType'] == 'container_image' and metadata['ImageID'] == row['image_id']
         and (cfg['os'], cfg['architecture']) == ('linux', 'arm64'), 'Scanner image identity mismatch')
    reduced = security_review.reduce_trivy(raw)
    security_review.validate_reduced(reduced)
    return reduced


def verify(report, producer):
    need(set(report) == set(SCOPE) | {'controller_commit', 'scan_time_utc', 'frozen_database_files_sha256', 'roles'}
         and all(report[k] == v and type(report[k]) is type(v) for k, v in SCOPE.items())
         and re.fullmatch('[a-f0-9]{40}', producer) and report['controller_commit'] == producer,
         'Unexpected inventory scope, claim or source')
    need(datetime.fromisoformat(report['scan_time_utc']).tzinfo == timezone.utc, 'Expected UTC scan time')
    databases = report['frozen_database_files_sha256']
    need(set(databases) == {'db', 'java-db'}, 'Missing scanner databases')
    for key, db in databases.items():
        expected_file = 'trivy.db' if key == 'db' else 'trivy-java.db'
        need(set(db) == {expected_file, 'metadata.json'}
             and all(re.fullmatch('[a-f0-9]{64}', value) for value in db.values()), 'Missing database digest')
    expected = selection()
    need(set(report['roles']) == set(expected), 'Both publisher scans required')
    for name, row in expected.items():
        actual = report['roles'][name]
        need(actual == {**row, 'scan': actual['scan']}, 'Selected image or manifest mismatch')
        scan = actual['scan']
        security_review.validate_reduced(scan)
        need(set(scan) == {'status', 'vulnerability_counts', 'vulnerabilities', 'package_count',
                           'license_occurrences', 'license_legal_clearance', 'canonical_report_sha256',
                           'filters_or_suppressions_applied'}
             and scan['status'] == 'scanned' and scan['package_count'] > 0 and scan['license_occurrences'],
             'An empty or incomplete scan cannot be accepted')
    return report


def inventory(work, producer):
    hosted_guard()
    need(os.environ.get('RUNNER_ARCH') == 'X64' and os.environ.get('GITHUB_SHA') == producer,
         'Hosted x64 checkout required')
    # Only reuse the empty-engine guard and checksum-pinned scanner. No build or Docker pull.
    runtime = Build('nextcloud', work, producer)
    runtime.module = 'publisher-arm64'
    roles = selection()
    runtime.prepare_scanner()
    for name, row in roles.items():
        runtime.mark('check-registry-' + name)
        check_registry(row)
        destination = runtime.work / (name + '.json')
        runtime.mark('remote-scan-' + name)
        runtime.scan_run(runtime.scan_base + [
            '--image-src', 'remote', '--platform', 'linux/arm64', '--skip-db-update', '--skip-java-db-update',
            '--scanners', 'vuln,license', '--list-all-pkgs', '--format', 'json', '--output', destination,
            '--timeout', '18m', '--parallel', '2', '--exit-code', '0', row['scan_reference']], 1140)
        row['scan'] = reduce_scan(json.loads(destination.read_bytes()), row)
        for key, expected in runtime.database.items():
            folder = runtime.work / 'scanner-cache' / key
            need({p.name: file_sha(p) for p in folder.iterdir() if p.is_file()} == expected,
                 'Scanner database changed between publisher scans')
        print(json.dumps({'profile': name, 'counts': row['scan']['vulnerability_counts']}), flush=True)
    return verify({**SCOPE, 'controller_commit': producer, 'scan_time_utc': datetime.now(timezone.utc).isoformat(),
                   'frozen_database_files_sha256': runtime.database, 'roles': roles}, producer)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work-root', type=Path, required=True)
    parser.add_argument('--controller-sha', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        result = inventory(args.work_root, args.controller_sha)
        write_private(args.output, result)
        verify(json.loads(args.output.read_bytes()), args.controller_sha)
    except Exception as exc:
        print(json.dumps({'inventory_failed': type(exc).__name__}), file=sys.stderr)
        raise SystemExit(1)
