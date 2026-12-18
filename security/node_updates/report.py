"""Combine two verified application trials without promoting the candidate images.

Job URLs and ZIP digests are supplied by the operator after checking GitHub.
An archived job can be checked without writing any extracted files to disk.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timedelta
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from homelab.config import need
from security.node_updates import verify
from security.reconcile import reconcile, summarize

JOBS = re.compile(r'https://github\.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/([1-9]\d*)/job/([1-9]\d*)')
ROLES = {'affine': (2, 'affine', 'after-affine'), 'kuma': (3, 'kuma', 'after-kuma')}
EXPECTED_PACKAGES = {
    'CVE-2026-102992': 'piscina', 'CVE-2026-90711': 'proxy-addr', 'CVE-2026-59873': 'tar',
    'CVE-2026-77414': 'jsonata', 'CVE-2026-77415': 'jsonata', 'CVE-2026-41242': 'protobufjs',
}


def _member(filename, data, digests):
    def unique(pairs):
        obj = dict(pairs)
        need(len(pairs) == len(obj), 'Duplicate JSON key in trial evidence')
        return obj

    def invalid(_):
        raise ValueError('Non-finite trial data')

    digests[filename] = hashlib.sha256(data).hexdigest()
    return json.loads(data, object_pairs_hook=unique, parse_constant=invalid)


def _read(name, path, artifact, digests, *, phases=verify.PHASES):
    filenames = {f'{name}-proof.json'} | {f'{name}-{phase}-sbom.json' for phase in phases}
    need(not path.is_symlink(), 'Refusing linked evidence source')
    if path.is_dir():
        members = {}
        for filename in sorted(filenames):
            member = path / filename
            need(member.is_file() and not member.is_symlink() and member.stat().st_size <= 50_000_000,
                 'Missing, oversized or linked trial evidence')
            members[filename] = _member(filename, member.read_bytes(), digests)
        return members
    need(path.is_file() and path.stat().st_size <= 25_000_000, 'Missing or oversized archive')
    blob = path.read_bytes()
    need(hashlib.sha256(blob).hexdigest() == artifact, 'Artifact ZIP digest mismatch')
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        need(len(archive.infolist()) == len(filenames) and set(archive.namelist()) == filenames
             and all(0 < f.file_size <= 50_000_000 and not f.flag_bits & 1
                     and (f.external_attr >> 16) & 0o170000 in (0, 0o100000)
                     for f in archive.infolist()), 'Unexpected trial archive members')
        return {key: _member(key, archive.read(key), digests) for key in sorted(filenames)}


def _change(after, before):
    return {level: count - before[level] for level, count in after.items()}


def _matched_findings(name, scans):
    """Keep repeated occurrences and catch substitutions hidden by aggregate totals."""
    versions = {r['name']: r['before'] for r in verify.packages.policy()['profiles'][name]}
    if name == 'affine':
        versions['tar'] = '7.5.11'
    expected = Counter((cve, EXPECTED_PACKAGES[cve], versions[EXPECTED_PACKAGES[cve]])
                       for cve in verify.TARGETS[name])
    actual = Counter((v['id'], v['package'], v['installed'])
                     for v in scans['parent']['vulnerabilities']
                     if v['severity'] == 'CRITICAL' and v['id'] in verify.TARGETS[name])
    need(actual == expected, 'Critical package or version differs from the selected baseline')
    def occurrences(phase):
        return Counter((v['severity'], v['package'], v['id'])
                       for v in scans[phase]['vulnerabilities'] if v['severity'] in ('CRITICAL', 'HIGH'))
    parent, candidate = occurrences('parent'), occurrences('candidate')
    need(not (candidate - parent), 'New high or critical package findings require review')
    return [dict(severity=k[0], package=k[1], id=k[2], occurrences=n)
            for k, n in sorted((parent - candidate).items())]


def _trial(name, args, prior):
    directory, producer, job_url, artifact = args
    path = Path(directory)
    artifact = artifact.removeprefix('sha256:')
    need(JOBS.fullmatch(job_url) and re.fullmatch('[0-9a-f]{64}', artifact)
         and re.fullmatch('[0-9a-f]{40}', producer), 'Invalid public job, ZIP digest or producer')
    digests = {}
    members = _read(name, path, artifact, digests)
    record = members[f'{name}-proof.json']
    sboms = {phase: members[f'{name}-{phase}-sbom.json'] for phase in verify.PHASES}
    result = verify.verify(name, producer, record, sboms)
    need(record['policy_input']['after'][name] == prior['reference']
         and record['contexts']['parent']['sha256'] == prior['context_sha256'],
         'Trial parent differs from the earlier reviewed build inputs')
    timestamp = datetime.fromisoformat(record['scan_time_utc'])
    need(timestamp.utcoffset() == timedelta(0), 'Expected UTC scan time')
    phases = result['severity_counts']
    scans = record['scans']
    frozen = record['frozen_databases']
    for db, filename in (('db', 'trivy.db'), ('java-db', 'trivy-java.db')):
        need(set(frozen[db]) == {'metadata.json', filename}, 'Unexpected scanner database files')
    return {
        **result, 'profile_job_url': job_url, 'artifact_zip_sha256': artifact,
        'archive_bytes_verified': path.is_file(), 'member_sha256': digests,
        'scan_time_utc': timestamp.isoformat(),
        'scanner_version': record['scanner_version'],
        'frozen_database_files_sha256': frozen,
        'original_backup_manifest_sha256': record['details']['original_backup_manifest_sha256'],
        'removed_in_pair': _matched_findings(name, scans),
        'candidate_high_rows': [v for v in scans['candidate']['vulnerabilities'] if v['severity'] == 'HIGH'],
        'license_occurrences': {k: v['license_occurrences'] for k, v in scans.items()},
        'context_sha256': {k: v['sha256'] for k, v in record['contexts'].items()},
        'scan_canonical_sha256': {k: v['canonical_report_sha256'] for k, v in scans.items()},
        'package_counts': {k: v['package_count'] for k, v in scans.items()},
        'recovery_checks': sorted(record['checks']),
        'previous_image_id': prior['image_id'], 'previous_counts': prior['severity_counts'],
        'reference': prior['reference'], 'variant': prior['variant'], 'batch': prior['batch'],
        'parent_rebuilt': result['images']['parent'] != prior['image_id'],
        'paired_delta': _change(phases['candidate'], phases['parent']),
        'ledger_delta': _change(phases['candidate'], prior['severity_counts']),
    }


def report(affine, kuma):
    """Each input is (archive or directory, producer SHA, job URL, artifact ZIP SHA256)."""
    history = reconcile()
    rows = {(r['batch'], r['profile'], r['variant']): r for r in history['roles']}
    profiles = {}
    for name, args in (('affine', affine), ('kuma', kuma)):
        key = ROLES[name]
        trial = profiles[name] = _trial(name, args, rows[key])
        # Replace two application roles only. Parent and original scans are
        # comparisons, not additional roles or updates to historical companions.
        rows[key] = {'batch': key[0], 'profile': name, 'variant': key[2],
                     'image_id': trial['images']['candidate'],
                     'severity_counts': trial['severity_counts']['candidate'],
                     'critical_occurrences': trial['candidate_critical_rows']}
    jobs = [JOBS.fullmatch(p['profile_job_url']) for p in profiles.values()]
    need(jobs[0][2] != jobs[1][2] and len({p['artifact_zip_sha256'] for p in profiles.values()}) == 2,
         'Each profile needs its own job and ZIP')
    need(jobs[0][1] != jobs[1][1] or len({p['controller'] for p in profiles.values()}) == 1,
         'One workflow run cannot have two producer commits')
    return {
        'kind': 'homelab-node-candidate-comparison-v1', 'platform': history['platform'],
        'profiles': profiles, 'total_accepted_recovery_checks': sum(p['checks_passed'] for p in profiles.values()),
        'ledger_date_ist': history['ledger_date_ist'], 'package_review_date_ist': history['package_review_date_ist'],
        'earlier_evidence_sha256_lf': history['input_sha256_lf'],
        'retained_historical_roles': len(rows) - len(profiles),
        'previous_summary': history['summary'], 'summary': summarize(rows.values()),
        'open_optional_registry_only': history['open_optional_registry_only'],
        'historical_license_review_scopes': history['historical_license_review_scopes'],
        'mixed_date_comparison': True, 'github_job_and_zip_metadata': 'operator-supplied',
        'live_images_scanned': False, 'stable_publication_allowed': False, 'automatic_promotion_allowed': False,
        **dict.fromkeys(verify.SCOPE, False),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ROLES:
        parser.add_argument('--' + name, nargs=4, required=True,
                            metavar=('ZIP_OR_DIRECTORY', 'PRODUCER_SHA', 'JOB_URL', 'ZIP_SHA256'))
    args = parser.parse_args()
    try:
        result = report(args.affine, args.kuma)
    except (ValueError, OSError, KeyError, TypeError, IndexError, AttributeError, zipfile.BadZipFile):
        print('Missing, inconsistent or unverified application evidence.', file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
