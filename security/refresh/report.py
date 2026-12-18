"""Reproduce the reviewed comparison offline from pinned, independently verified inputs."""
from collections import Counter
from datetime import datetime, timedelta
import io
import json
from pathlib import Path
import re
import sys
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from homelab import security_review
from homelab.config import need
from security.custom_images import verify as custom
from security.personal_data import verify as personal
from security.refresh import debian, inventory as inv
from security.node_updates.report import _member

INPUTS = 'efc60319afcac8fddd9c758435923818d2f34a5d8d600f025cbc1d93249ec2a2'
PROFILES = {'karakeep': 2, 'code-server': 1, 'paperless': 2}
BOUNDARIES = dict(services_changed=False, live_images_scanned=False, defaults_promoted=False,
                  stable_publication_allowed=False, vulnerabilities_suppressed=False,
                  redistribution_approved=False)


def read_archive(folder, name, meta):
    need(inv.JOBS.fullmatch(meta['job']) and re.fullmatch('[0-9a-f]{40}', meta['commit']),
         'Invalid job metadata')
    path = folder / (name + '.zip')
    need(not path.is_symlink() and path.stat().st_size == meta['size'] <= 25_000_000, 'Invalid job size')
    data = path.read_bytes()
    need(inv.digest(data) == meta['archive'], 'Job archive mismatch')
    with zipfile.ZipFile(io.BytesIO(data)) as f:
        need(len(f.namelist()) == len(set(f.namelist())) and
             all(0 < m.file_size < 50_000_000 for m in f.infolist()), 'Ambiguous evidence')
        return {m:_member(m, f.read(m), {}) for m in f.namelist() if m.endswith('.json')}


def checked_db(scan):
    end = datetime.fromisoformat(scan['finished'])
    start = datetime.fromisoformat(scan['started'])
    updated = datetime.fromisoformat(scan['database_updated'])
    need(timedelta() <= start - updated < timedelta(hours=24) and
         timedelta() <= end - start < timedelta(minutes=30), 'Stale scanner database')
    need(scan['archives'] == inv.ARCHIVES and scan['history'] == inv.HISTORY
         and scan['scanner'] == security_review.policy()['trivy']['version']
         and all(scan[k] is False for k in ('services_changed','live_images_scanned','stable_publication_allowed'))
         and re.fullmatch('[0-9a-f]{64}', scan['database']['trivy.db']), 'Invalid scan scope')


def check_distribution(d):
    need(d['fingerprints'] == debian.KEYS and d['installed'] is False
         and set(d['suites']) == set(debian.PACKAGES), 'Wrong distribution review scope')
    for suite, required in debian.PACKAGES.items():
        s = d['suites'][suite]
        need(len(s['indexes']) == 3 and set(s['packages']) == set(required)
             and all(re.fullmatch('[0-9a-f]{64}', h) for h in s['indexes'].values()),
             'Incomplete signed distribution indexes')
        for name, package in s['packages'].items():
            need(re.fullmatch('[0-9a-f]{64}', package['sha256']) and
                 package['architecture'] in ('amd64', 'all'), 'Missing binary digest')
            if name in debian.INSPECT:
                need(package['kernel_objects'] == 0 and
                     (package['headers'] > 0 if name == 'linux-libc-dev' else
                      package['libraries'] and package['selected_exports']), 'Missing package inspection')


def upstream(folder, inputs):
    info = inputs['paperless_source']
    raw = (folder / 'paperless-upstream.lock').read_bytes().replace(b'\r\n', b'\n')
    need(inv.digest(raw) == info['sha256'], 'Upstream source lock changed')
    django, = [p for p in tomllib.loads(raw.decode())['package'] if p['name'] == 'django']
    need(django['version'] == '5.2.20', 'Recheck upstream Django version')
    return dict(**info, django=django['version'], image_validated=False)


def classify(components, issue, suites, tracker, decisions):
    package, cve, installed = (issue[k] for k in ('package', 'id', 'installed'))
    comp, = [c for c in components if (c['name'], c.get('version')) == (package, installed)]
    if comp['purl'] == 'pkg:pypi/django@5.2.19':
        need(cve == 'CVE-2026-132092' and '5.2.20' in issue['fixed'].split(', '), 'Review upstream change')
        return 'pypi/django'
    need(comp['purl'].startswith('pkg:deb/debian/'), 'Review new package ecosystem')
    suite, = [s for s,n in [('bookworm',12),('trixie',13)] if f'distro=debian-{n}.' in comp['purl']]
    source, = [x['value'] for x in comp['properties'] if x['name'] == 'aquasecurity:trivy:SrcName']
    pkg = suites[suite]['packages'][package]
    need(source == pkg['source'], 'Debian source package drift')
    release = tracker[source][cve]['releases'][suite]
    need(pkg['version'] in release['repositories'].values() or
         (source == 'lmdb' and pkg['version'] == '0.9.31-1+b2' and
          '0.9.31-1' in release['repositories'].values()), 'Unexpected repository version')
    if release['status'] == 'resolved':
        need(release['fixed_version'] == issue['fixed'] == pkg['version'] and installed != pkg['version'],
             'Recheck available fix and package version ordering')
    else:
        need(release['status'] == 'open' and not issue['fixed'] and
             (installed == pkg['version'] or installed in release['repositories'].values() or
              (source, installed) == ('linux', '6.12.121-1')),
             'Vendor and scanner differ. Review manually')
    key = suite + '/' + source
    selected = {k:release[k] for k in ('status','fixed_version','nodsa_reason') if k in release}
    decisions.setdefault(key, {})[cve] = selected
    return key


def validate_scan(row, data):
    need(row['image_id'] == data['image_id'] and row['sbom_member_sha256'] == data['member'],
         'Inventory substitution')
    scan = data['scan']
    security_review.validate_reduced(scan)
    need(scan['status'] == 'scanned' and scan['package_count'] > 0, 'Empty or unsuccessful scan')
    return [v for v in scan['vulnerabilities'] if v['severity'] == 'CRITICAL']


def rescan(folder, rows, archives, scan, suites, tracker):
    checked_db(scan)
    need([tuple(t['role']) for t in scan['roles']] == list(rows), 'Missing or duplicated role')
    decisions, results = {}, {}
    for t in scan['roles']:
        role = tuple(t['role'])
        row = rows[role]
        critical = validate_scan(row, t)
        a = archives[row['source_job_url']]
        blob = (folder / 'inputs' / a['sha256']).read_bytes()
        bom = inv.read_inventory(blob, a, row)
        with zipfile.ZipFile(io.BytesIO(blob)) as f:
            proof, = [k for k in f.namelist() if k.endswith('.json') and not k.endswith('-sbom.json')]
            variant = json.loads(f.read(row['sbom_artifact_member']))['variant']
            original = json.loads(f.read(proof))['scans'][variant]
        need(original['built_image_id'] == row['image_id'] and original['vulnerability_counts'] == row['severity_counts']
             and inv.fingerprint(v for v in original['vulnerabilities'] if v['severity'] == 'CRITICAL') ==
             inv.fingerprint(row['critical_occurrences']), 'Original scan disagrees with ledger')
        issues = [dict(v, source=classify(bom['components'], v, suites, tracker, decisions)) for v in critical]
        result = dict(role=list(role), image_id=row['image_id'], inventory=row['sbom_member_sha256'],
                      producer_job=row['source_job_url'], inventory_member=row['sbom_artifact_member'],
                      prior_packages=original['package_count'], packages=t['scan']['package_count'],
                      prior_counts=row['severity_counts'], severity_counts=t['scan']['vulnerability_counts'],
                      critical=issues, **inv.change(row['critical_occurrences'], critical))
        results[role] = result
        row.update(severity_counts=result['severity_counts'], critical_occurrences=issues)
    return results, decisions


def compare_image(profile, parts, meta, refreshed, scan):
    batch = PROFILES[profile]
    prefix, validator = ('custom', custom) if batch == 1 else ('personal', personal)
    name = f'{prefix}-{profile}'
    proof = parts.pop(name+'.json')
    boms = {k:parts[name+'-'+k+'-sbom.json'] for k in proof['scans']}
    need(len(parts) == len(boms), 'Unexpected report set')
    checked = validator.verify(proof, boms, profile, meta['commit'])
    db = proof['frozen_database_files_sha256']['db']['trivy.db']
    need(db == scan['database']['trivy.db'] and proof['scanner_version'] == scan['scanner'],
         'Different database snapshot. Compare these jobs independently')
    images = {}
    for variant, s in proof['scans'].items():
        if not variant.startswith('after'):
            continue
        role = (batch, profile, variant)
        old = refreshed[role]
        current = next(t['scan'] for t in scan['roles'] if tuple(t['role']) == role)
        need(s['package_count'] == current['package_count'] and
             s['vulnerability_counts'] == current['vulnerability_counts'] and
             Counter(tuple(sorted(x.items())) for x in s['vulnerabilities']) ==
             Counter(tuple(sorted(x.items())) for x in current['vulnerabilities']),
             'Rebuild differs from inventory. Review before accepting')
        images[variant] = dict(rebuilt_id=s['built_image_id'], recorded_id=old['image_id'],
                               identical_image_id=s['built_image_id'] == old['image_id'],
                               matched_package_count_and_advisories=True,
                               report_sha256=s['canonical_report_sha256'])
    need(set(images) == {v for b,p,v in refreshed if (b,p) == (batch,profile)}, 'Incomplete rebuild')
    return dict(images=images, checks=proof['checks'], checks_passed=checked['checks_passed'],
                scanned=proof['scan_time_utc'], database=db)


def publisher(parts, meta, inputs):
    """Treat the two untouched upstream digests as a separate population."""
    comparison = parts['candidate-comparison.json']
    pairs = inputs['publisher_request']['pairs']
    planned, = pairs
    result, = comparison['pairs']
    need(comparison['controller_commit'] == meta['commit'] and comparison['shard'] == 0
         and comparison['platform'] == 'linux/amd64' and comparison['production_services_changed'] is False
         and comparison['candidate_promotion_allowed'] is False and
         inv.digest(json.dumps(pairs, sort_keys=True).encode()) == comparison['plan_sha256']
         and result['id'] == planned['id'] == 'paperless-django', 'Publisher plan mismatch')
    observed = {}
    for k in ('before', 'after'):
        s = result[k]
        security_review.validate_reduced(s)
        manifest = inputs['paperless_manifests'][k]
        need(s['image'] == planned[k] and s['status'] == 'scanned' and
             s['image'].startswith('ghcr.io/paperless-ngx/paperless-ngx:'+manifest['version']+'@sha256:'),
             'Incomplete publisher scan')
        observed[k] = dict(image=s['image'], **manifest, counts=s['vulnerability_counts'],
                           critical=[v for v in s['vulnerabilities'] if v['severity'] == 'CRITICAL'],
                           report_sha256=s['canonical_report_sha256'])
    need(observed['after']['revision'] == inputs['paperless_source']['commit'] and
         any(v['id'] == 'CVE-2026-132092' and v['package'] == 'Django' for v in observed['before']['critical']),
         'Django baseline or revision changed')
    def high(k):
        return Counter((v['package'], v['id'], v['severity']) for v in result[k]['vulnerabilities']
                       if v['severity'] in ('HIGH','CRITICAL'))
    return dict(images=observed, database_metadata_sha256=comparison['database_metadata_sha256'],
                scanner=comparison['scanner_version'], scanned=comparison['scan_time_utc'],
                added_high_or_critical=sorted((high('after') - high('before')).elements()),
                removed_high_or_critical=sorted((high('before') - high('after')).elements()),
                included_in_roster=False, application_trial_performed=False)


def review(folder):
    inputs = inv.locked(inv.HERE / 'inputs.json', INPUTS)
    jobs = inputs['jobs']
    parts = {k:read_archive(folder, k, meta) for k, meta in jobs.items()}
    scan = parts['refresh']['refresh.json']
    distro = parts['debian']['packages.json']
    need(scan['controller'] == jobs['refresh']['commit'] and
         distro['controller'] == jobs['debian']['commit'], 'Wrong producer commit')
    check_distribution(distro)
    tracker = inv.locked(folder / 'debian.json', inputs['tracker_sha256'])
    rows, archives = inv.roster()
    prior = inv.summarize(rows.values())
    results, decisions = rescan(folder, rows, archives, scan, distro['suites'], tracker)
    rebuilt = {key:compare_image(key, parts[key], jobs[key], results, scan) for key in PROFILES}
    return dict(kind='candidate-inventory-review-v1', platform='linux/amd64', inputs_sha256=INPUTS,
                prior_summary=prior, summary=inv.summarize(rows.values()), jobs=jobs,
                signed_package_review=distro, distribution_advisories=decisions,
                paperless_upstream=upstream(folder, inputs),
                publisher_comparison=publisher(parts['publisher'], jobs['publisher'], inputs),
                refresh={k:v for k,v in scan.items() if k != 'roles'},
                rebuilt_profiles=rebuilt, roles=list(results.values()),
                **BOUNDARIES)


if __name__ == '__main__':
    print(json.dumps(review(Path(sys.argv[1])), sort_keys=True, indent=2, allow_nan=False))
