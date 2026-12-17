"""Read-only candidate accounting for the December 2026 evidence chain.

This compares recorded Linux amd64 image roles, not deployed applications.
Only the two paired scans measure patch effects. Other rows retain their own
producer and scan provenance. No raw scanner output is retrieved or executed.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from homelab.config import ROOT, need
from homelab.security_review import SEVERITIES
from security.personal_data.functional import CHECKS
from security.personal_data.policy import SERVICE_KEYS, TARGET_PATCHES


PATCH = 'openexr-perl-security.json'
LEDGER = 'candidate-security-license-triage.json'
BATCHES = ('custom-image-security.json', 'personal-data-security.json',
           'control-image-security.json', 'media-image-security.json')
# SHA256 of the Git LF blob. It binds the previous ledger and all four
# upstream reports transitively via the evidence digests they contain.
PATCH_SHA256 = '91269ffd9753c72bfed95b3bd5d8819daa93d3c6de5f19444ea4dd4856937620'
SCOPE_SHA256 = 'bc6a1be23b37f5d2f1d9fa73394ced155cbe333690c7aa7f4b182d20cffe81a4'


def _sha(payload):
    return hashlib.sha256(payload).hexdigest()


def _evidence(directory):
    hashes = {}

    def read(name, expected):
        path = directory / name
        need(not path.is_symlink() and path.is_file() and path.stat().st_size <= 2_000_000,
             'Missing, linked or oversized candidate report')
        data = path.read_bytes()
        lf = data.replace(b'\r\n', b'\n')
        crlf = lf.replace(b'\n', b'\r\n')
        # Some historical digests recorded CRLF on Windows before Git's
        # LF conversion. Accept only those two serializations of the same bytes.
        need(data in (lf, crlf) and expected in (_sha(lf), _sha(crlf)),
             'Candidate report fingerprint mismatch')
        hashes[name] = _sha(lf)
        return json.loads(lf)

    patch = read(PATCH, PATCH_SHA256)
    prior = patch['earlier_evidence_sha256']
    ledger = read(LEDGER, prior[LEDGER])
    sources = ledger['prior_evidence']
    need(set(sources) == set(BATCHES) and prior[BATCHES[1]] == sources[BATCHES[1]],
         'Candidate reports disagree on the prior evidence')
    batches = [read(name, sources[name]) for name in BATCHES]
    need(all(doc['platform'] == 'linux/amd64' and doc['stable_production_approval'] is False
             for doc in [patch, ledger, *batches]), 'Unexpected scope or approval')
    need(ledger['legal_clearance'] is patch['licenses_legally_cleared'] is False
         and patch['module_defaults_promoted'] is False and patch['production_data_used'] is False,
         'Evidence overstates license or deployment scope')
    return ledger, patch, batches, hashes


def _key(role):
    return role['batch'], role['profile'], role['variant']


def summarize(roles):
    """Arithmetic only, for already reviewed rows. Never approves new evidence.

    The unit is an occurrence in an image role. Retain repeated package rows
    from distinct locations, even when their reduced fields are identical.
    """
    roles = list(roles)
    scope = json.dumps(sorted(map(_key, roles)), separators=(',', ':')).encode()
    need(_sha(scope) == SCOPE_SHA256, 'Missing, duplicated or unexpected image role')
    counts = Counter()
    critical = []
    for row in roles:
        observed = row['severity_counts']
        issues = row['critical_occurrences']
        need(set(observed) == set(SEVERITIES) and all(type(v) is int and v >= 0 for v in observed.values()),
             'Incomplete or invalid package counts')
        need(len(issues) == observed['CRITICAL']
             and all(item['severity'] == 'CRITICAL' and re.fullmatch(r'CVE-\d{4}-\d+', item['id'])
                     and isinstance(item['fixed'], str) for item in issues),
             'Critical occurrence coverage mismatch')
        counts.update(observed)
        critical.extend(issues)
    return {'image_roles': len(roles), 'severity_counts': dict(counts),
            'critical_occurrences': counts['CRITICAL'], 'high_occurrences': counts['HIGH'],
            'distinct_critical_cve_ids': len({item['id'] for item in critical}),
            'critical_occurrences_with_scanner_fixed_version': sum(bool(item['fixed']) for item in critical)}


def _critical(findings, counts):
    need(Counter(item['severity'] for item in findings) ==
         Counter({s: counts[s] for s in ('HIGH', 'CRITICAL')}), 'Incomplete high or critical findings')
    return [item for item in findings if item['severity'] == 'CRITICAL']


def _baseline(row, batches):
    batch, name, key = _key(row)
    report = batches[batch - 1]
    table = ('modules', 'profiles', 'profiles', 'verified_profiles')[batch - 1]
    profile = report[table][name]
    if batch == 2:
        members = {item['name']: item['sha256'] for item in profile['members']}
    else:
        members = profile['artifact_members_sha256']
    if batch in (1, 2):
        counts = profile['counts'][key]
        sbom = profile['sbom_canonical_sha256'][key]
        findings = profile['candidate_high_and_critical']
        if batch == 1:
            image = profile['actual_output_image_ids'][key]
        else:
            image = profile['image_inputs'][key]['image_id']
            findings = findings[key.removeprefix('after-')]
    else:
        data = profile['images'][key]
        counts, image, sbom = data['counts'], data['image']['image_id'], data['sbom_sha256']
        findings = data['high_and_critical' if batch == 3 else 'critical_and_high']
    need(profile['producer_controller_commit'] == row['producer'] and image == row['image_id']
         and sbom == row['sbom_canonical_sha256'] and members[row['sbom_artifact_member']] == row['sbom_member_sha256']
         and counts == row['severity_counts'], 'Historical image, scan or SBOM binding mismatch')
    critical = _critical(findings, counts)
    fields = ('id', 'package', 'installed', 'fixed')

    def occurrences(items):
        return Counter(tuple(item[field] for field in fields) for item in items)

    need(occurrences(critical) == occurrences(row['critical_occurrences']), 'Historical finding mismatch')
    # Keep dated license inventories, KEV matches and dispositions in their
    # original ledger. Do not transplant those judgments onto new image IDs.
    result = {k: v for k, v in row.items() if k not in ('license_inventory', 'critical_occurrences')}
    result.update(critical_occurrences=critical, evidence=BATCHES[batch - 1])
    return result


def _delta(new, old):
    # Counter subtraction drops negatives, including remediated findings.
    return {key: new[key] - old[key] for key in SEVERITIES}


def _patched_role(name, trial, prior, roles):
    spec = TARGET_PATCHES[name]
    app = spec['role']
    before, after = 'before-' + app, 'after-' + app
    old = roles[2, name, after]
    need(trial['profile'] == name and trial['changed_actual_roles'] == [app]
         and trial['profile_job_conclusion'] == 'success'
         and trial['checks_passed'] == len(trial['recovery_checks']) == len(CHECKS)
         and set(trial['recovery_checks']) == CHECKS, 'Incomplete package recovery evidence')
    inputs = trial['image_sources']
    base, candidate = inputs[before], inputs[after]
    # AFFiNE's baseline was rebuilt. Its inputs match, its output ID differs.
    previous = prior['image_inputs'][after]
    need({**previous, 'image_id': base['image_id']} == base
         and candidate['base'] == old['reference'] and candidate['parent_image_id'] == base['image_id']
         and candidate['candidate_image_id'] == candidate['image_id'] != base['image_id']
         and candidate['changed_packages'] == {spec['package']: [spec['before'], spec['after']]},
         'Package baseline, target or image lineage changed')
    patch = trial['package_patch']
    removed = patch['scans']['before']['target_advisories_observed']
    need(patch['package'] == spec['package'] and set(removed) == set(spec['advisories'])
         and not patch['scans']['after']['target_advisories_observed'],
         'Targeted package advisories unresolved')
    observations = trial['runtime_observations']
    need(Counter((obs['phase'], obs['installation']) for obs in observations) == Counter([
        ('before', 'source'), ('after', 'source'), ('before', 'old-recovered'),
        ('after', 'fresh-candidate'), ('after', 'candidate-recovered')]),
        'Missing, extra or duplicated application recovery observation')
    for obs in observations:
        phase = obs['phase']
        expected = {**patch['companion_image_ids'],
                    **{s: inputs[phase + '-' + app]['image_id']
                       for s, role in SERVICE_KEYS[name].items() if role == app}}
        need(set(expected) == set(SERVICE_KEYS[name]) and obs['service_images'] == expected
             and obs['package_version'] == spec[phase],
             'Trial runtime differs from scanned package')
    different = {}
    for service, actual in patch['companion_image_ids'].items():
        role = 'after-' + SERVICE_KEYS[name][service]
        earlier = roles[2, name, role]['image_id']
        if earlier != actual:
            different[role] = {'retained_image_id': earlier, 'unscanned_trial_image_id': actual}
    counts = trial['counts']
    critical = _critical(trial['candidate_high_and_critical'][app], counts[after])
    need(not any(i['package'] == spec['package'] and i['id'] in removed for i in critical),
         'Claimed patch still has a targeted critical finding')
    member = f'personal-{name}-{after}-sbom.json'
    members = {item['name']: item['sha256'] for item in trial['members']}
    replacement = {
        'batch': 2, 'profile': name, 'variant': after, 'reference': candidate['base'],
        'context_sha256': candidate['context']['sha256'], 'image_id': candidate['image_id'],
        'producer': trial['producer_controller_commit'], 'source_job_url': trial['profile_job_url'],
        'evidence': PATCH, 'sbom_canonical_sha256': trial['sbom_canonical_sha256'][after],
        'sbom_artifact_member': member, 'sbom_member_sha256': members[member],
        'scan_canonical_sha256': trial['scan_canonical_sha256'][after],
        'severity_counts': counts[after], 'critical_occurrences': critical,
    }
    change = {
        'variant': after, 'previous_image_id': old['image_id'], 'baseline_image_id': base['image_id'],
        'patched_image_id': candidate['image_id'], 'baseline_rebuilt': old['image_id'] != base['image_id'],
        'previous_counts': old['severity_counts'], 'baseline_counts': counts[before], 'patched_counts': counts[after],
        'paired_delta': _delta(counts[after], counts[before]),
        'ledger_delta': _delta(counts[after], old['severity_counts']),
        'target_advisories_removed': removed, 'companion_identity_changes': different,
        'workflow_conclusion_at_collection': trial['workflow_conclusion'],
    }
    return replacement, change


def reconcile(directory: Path = ROOT / 'docs/validation'):
    """Verify the pinned reports and return a JSON-safe, mixed-date comparison."""
    ledger, patch, batches, hashes = _evidence(directory)
    original = summarize(ledger['roles'])
    need(all(ledger['summary'][k] == v for k, v in original.items() if k != 'severity_counts'),
         'Prior ledger totals differ from its role records')
    roles = {_key(r): _baseline(r, batches) for r in ledger['roles']}
    changes = {}
    need(set(patch['profiles']) == {'affine', 'immich'}, 'Unexpected package review scope')
    # Immich's job was collected before the shared workflow finished. Its
    # own job succeeded. AFFiNE records the final outcome of that same run.
    trials = patch['profiles'].values()
    need(len({(t['producer_controller_commit'], t['run_url']) for t in trials}) == 1
         and {t['workflow_conclusion'] for t in trials} == {None, 'success'},
         'Package jobs must belong to the same completed workflow')
    for name, trial in patch['profiles'].items():
        row, changes[name] = _patched_role(name, trial, batches[1]['profiles'][name], roles)
        roles[_key(row)] = row
    return {
        'kind': 'homelab-recorded-candidate-comparison-v1', 'platform': ledger['platform'],
        'ledger_date_ist': ledger['review_date_ist'], 'package_review_date_ist': patch['date_ist'],
        'input_sha256_lf': hashes, 'original_summary': original, 'summary': summarize(roles.values()),
        'changes': changes, 'roles': list(roles.values()),
        'open_optional_registry_only': ledger['open_optional_registry_only'],
        'historical_license_review_scopes': [item['scope'] for item in ledger['license_reviews']],
        'fresh_scans_performed': False, 'live_images_scanned': False, 'module_defaults_promoted': False,
        'legal_clearance': False, 'stable_production_approval': False, 'stable_publication_allowed': False,
    }
