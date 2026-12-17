"""Offline report tests using synthetic SBOMs and scanner rows with the real verifier."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from homelab.config import ConfigError, ROOT
from homelab.security_review import SEVERITIES
from security.node_updates import report, verify


def fixture(folder, name, producer):
    def save(suffix, body):
        (folder / f'{name}-{suffix}.json').write_text(json.dumps(body), encoding='utf-8')

    def image(label):
        return 'sha256:' + hashlib.sha256((name + label).encode()).hexdigest()

    images = {phase: image(phase) for phase in verify.PHASES}
    details = {'original_backup_manifest_sha256': 'a' * 64, 'private_fixture': 'never-export-this'}
    if name == 'affine':
        selected = verify.policy.package_profile(name, verify.policy.read_policy()['profiles'][name])
        old = json.loads((ROOT / 'docs/validation/openexr-perl-security.json').read_bytes())
        os_build = old['profiles'][name]['image_sources']['before-affine']
        original = os_build['context']
        parent = verify.package_patch.context(verify.package_patch.build_args(name, '0'))
        details['version_observations'] = old['profiles'][name]['runtime_observations']
        for row in details['version_observations']:
            app = images['original' if row['phase'] == 'before' else 'candidate']
            row['service_images'].update(affine=app, migration=app)
        checks = verify.CHECKS
    else:
        selected = verify.control.read_policy()[name]
        original = {'sha256': selected['before'][name].split('@sha256:')[1]}
        files, args, sha = verify.control.kuma_context(selected['after'][name], '0')
        parent = {'files': files, 'sha256': sha}
        os_build = {'publisher_base_image_id': images['original'], 'context': parent, 'build_args': args}
        checks = verify.REQUIRED_CHECKS
    packages = verify.packages
    contexts = {'original': original, 'parent': parent,
                'candidate': packages.context(name, images['parent'], packages.expected(name))}
    scans = {}
    for phase, identity in images.items():
        components = []
        rows = packages.policy()['profiles'][name]
        if name == 'affine':
            rows.append(dict(name='tar', path='/app/node_modules/tar', before='7.5.22', version='7.5.22'))
            if phase != 'candidate':
                rows += [dict(name='tar', path='/usr/local/lib/node_modules/npm/node_modules/tar', before='7.5.11'),
                         dict(name='npm', path='/usr/local/lib/node_modules/npm', before='10.9.8')]
        for row in rows:
            version = row['version'] if phase == 'candidate' else row['before']
            components.append({'name': row['name'], 'version': version,
                               'purl': f"pkg:npm/{row['name']}@{version}",
                               'properties': [{'name': 'aquasecurity:trivy:FilePath',
                                               'value': row['path'][1:] + '/package.json'}]})
        binding = {'built_image_id': identity, 'context_sha256': contexts[phase]['sha256']}
        save(phase + '-sbom', {**binding, 'kind': 'homelab-custom-image-sbom', 'variant': phase,
                               'controller_commit': producer, 'module': name, 'legal_clearance': False,
                               'production_data_used': False, 'sbom': {'bomFormat': 'CycloneDX',
                                                                        'components': components}})
        versions = {r['name']: r['before'] for r in rows}
        findings = [{'id': cve, 'severity': 'CRITICAL', 'package': report.EXPECTED_PACKAGES[cve],
                     'installed': versions[report.EXPECTED_PACKAGES[cve]], 'fixed': ''}
                    for cve in sorted(verify.TARGETS[name]) if phase != 'candidate']
        scans[phase] = {**binding, 'status': 'scanned', 'vulnerabilities': findings,
                        'vulnerability_counts': {**dict.fromkeys(SEVERITIES, 0), 'CRITICAL': len(findings)},
                        'package_count': len(components), 'license_occurrences': {}, 'license_legal_clearance': False,
                        'canonical_report_sha256': 'b' * 64, 'filters_or_suppressions_applied': False}
    save('proof', {'kind': 'homelab-node-update-v1', 'platform': 'linux/amd64', 'controller_commit': producer,
                   'profile': name, 'images': images, 'contexts': contexts, 'lock_sha256': packages.LOCK_SHA256,
                   'policy_input': selected, 'os_build': os_build, 'checks': sorted(checks), 'details': details,
                   'scanner_version': '0.77.0', 'scan_time_utc': '2026-12-18T00:00:00+00:00',
                   'runtime_smoke': True, 'os_packages_preserved': True, 'runtime_settings_preserved': True,
                   'scans': scans, 'frozen_databases': {
                       'db': {'trivy.db': 'd' * 64, 'metadata.json': 'f' * 64},
                       'java-db': {'trivy-java.db': 'a' * 64, 'metadata.json': 'c' * 64}},
                   **dict.fromkeys(verify.SCOPE, False)})


class NodeReportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        jobs = 'https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/'
        self.affine = [self.root, 'a' * 40, jobs + '11/job/12', 'sha256:' + 'c' * 64]
        self.kuma = [self.root, 'b' * 40, jobs + '21/job/22', 'd' * 64]
        fixture(self.root, 'affine', self.affine[1])
        fixture(self.root, 'kuma', self.kuma[1])

    def test_different_producers_and_no_unreviewed_metadata(self):
        result = report.report(self.affine, self.kuma)
        self.assertEqual(result['retained_historical_roles'], 38)
        self.assertEqual(result['summary']['image_roles'], 40)
        self.assertEqual(result['summary']['critical_occurrences'], 88 - 6 - 14)
        self.assertEqual(result['summary']['high_occurrences'], 3296 - 112 - 228)
        self.assertEqual(result['total_accepted_recovery_checks'], 27)
        self.assertEqual(result['profiles']['affine']['paired_delta']['CRITICAL'], -3)
        self.assertEqual(result['profiles']['affine']['artifact_zip_sha256'], 'c' * 64)
        self.assertNotIn('never-export-this', json.dumps(result))
        for key in (*verify.SCOPE, 'stable_publication_allowed', 'automatic_promotion_allowed'):
            self.assertIs(result[key], False)
        for name in report.ROLES:
            proof = result['profiles'][name]
            self.assertEqual(len(proof['member_sha256']), 4)
            for member, digest in proof['member_sha256'].items():
                self.assertEqual(digest, hashlib.sha256((self.root / member).read_bytes()).hexdigest())

    def test_same_run_requires_matching_commit_and_distinct_jobs(self):
        self.kuma[2] = self.kuma[2].replace('21/job', '11/job')
        with self.assertRaises(ConfigError):
            report.report(self.affine, self.kuma)
        self.kuma[1] = self.affine[1]
        fixture(self.root, 'kuma', self.kuma[1])
        self.assertEqual(report.report(self.affine, self.kuma)['total_accepted_recovery_checks'], 27)
        self.kuma[2] = self.affine[2]
        with self.assertRaises(ConfigError):
            report.report(self.affine, self.kuma)

    def test_verify_archive_bytes_and_refuse_unexpected_members(self):
        path = self.root / 'kuma.zip'
        with zipfile.ZipFile(path, 'w') as z:
            for file in self.root.glob('kuma-*.json'):
                z.write(file, file.name)
        self.kuma[0] = path
        with self.assertRaisesRegex(ConfigError, 'digest mismatch'):
            report.report(self.affine, self.kuma)
        self.kuma[3] = hashlib.sha256(path.read_bytes()).hexdigest()
        result = report.report(self.affine, self.kuma)['profiles']
        self.assertIs(result['kuma']['archive_bytes_verified'], True)
        self.assertIs(result['affine']['archive_bytes_verified'], False)
        with zipfile.ZipFile(path, 'a') as z:
            z.writestr('../unexpected.json', '{}')
        self.kuma[3] = hashlib.sha256(path.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ConfigError, 'Unexpected trial archive'):
            report.report(self.affine, self.kuma)

    def test_refuse_substitutions_hidden_by_better_totals(self):
        path = self.root / 'kuma-proof.json'
        proof = json.loads(path.read_bytes())
        scans = proof['scans']
        scans['candidate']['vulnerabilities'].append(
            dict(scans['parent']['vulnerabilities'][0], id='CVE-2026-11111'))
        with self.assertRaisesRegex(ConfigError, 'New high or critical'):
            report._matched_findings('kuma', scans)
        scans['parent']['vulnerabilities'][0]['installed'] = '0.1.2'
        with self.assertRaisesRegex(ConfigError, 'Critical package or version'):
            report._matched_findings('kuma', scans)

    def test_refuse_unverified_or_mixed_evidence(self):
        for index, value in ((1, 'e' * 40), (2, self.kuma[2] + '?private'), (3, self.affine[3]), (3, 'bad')):
            bad = list(self.kuma)
            bad[index] = value
            with self.assertRaises(ConfigError):
                report.report(self.affine, bad)
        member = self.root / 'affine-candidate-sbom.json'
        data = json.loads(member.read_bytes())
        data['sbom']['components'][0]['version'] = '0.0.0'
        member.write_text(json.dumps(data), encoding='utf-8')
        with self.assertRaises(ConfigError):
            report.report(self.affine, self.kuma)


if __name__ == '__main__':
    unittest.main()
