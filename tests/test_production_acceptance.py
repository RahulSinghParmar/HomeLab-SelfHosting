"""Evidence scope and integrity refusals for the published-candidate review."""
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
import warnings
import zipfile

from homelab.config import ConfigError
from tools import production_acceptance_trial as module


class AcceptanceTests(unittest.TestCase):
    def test_only_published_scanner_gate_can_be_recognized(self):
        record = module.policy()
        self.assertEqual([row['id'] for row in record['gate_rules'] if row['status'] == 'passed-for-assessed-release'], [module.SECRET_GATE])
        self.assertEqual(len(record['gate_rules']), 10)
        self.assertFalse(record['stable_publication_allowed'])
        self.assertFalse(record['live_service_operations_allowed'])

    def test_policy_boolean_and_scope_edits_need_implemented_review(self):
        original = module.policy()
        for key in ('stable_publication_allowed', 'phase10_complete', 'live_service_operations_allowed', 'assessed_commit'):
            with tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary); (root/'docs').mkdir()
                altered = copy.deepcopy(original); altered[key] = True
                (root/'docs/acceptance-policy.json').write_text(json.dumps(altered), encoding='utf-8')
                with self.subTest(key=key), self.assertRaises(ConfigError): module.policy(root)

    def test_missing_or_altered_artifact_is_refused_before_parsing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); path = root/'proof.json'; path.write_bytes(b'{"proof":"synthetic"}')
            expected = {'proof.json': module.digest(path.read_bytes())}
            self.assertEqual(module.locked_files(root, expected)['proof.json'], path.read_bytes())
            path.write_bytes(b'{"proof":"altered"}')
            with self.assertRaises(ConfigError): module.locked_files(root, expected)
            path.unlink()
            with self.assertRaises(ConfigError): module.locked_files(root, expected)

    def test_zip_extra_traversal_and_duplicate_members_are_refused(self):
        for names, expected in ((['../escape.json'], None), (['proof.json', 'extra.json'], {'proof.json': module.digest(b'{}')}),
                                (['proof.json', 'proof.json'], None)):
            stream = io.BytesIO()
            with warnings.catch_warnings():
                warnings.simplefilter('ignore', UserWarning)
                with zipfile.ZipFile(stream, 'w') as archive:
                    for name in names: archive.writestr(name, b'{}')
            with self.subTest(names=names), self.assertRaises(ConfigError): module.zip_members(stream.getvalue(), expected)

    def test_nested_zip_checksum_cannot_be_bypassed(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w') as archive: archive.writestr('proof.json', b'{}')
        with self.assertRaises(ConfigError): module.zip_members(stream.getvalue(), {'proof.json': 'a'*64})

    @staticmethod
    def scanner_fixture():
        source = {'modules/releases/security-tools.json': b'synthetic reviewed tool policy'}
        counts = {name: 0 for name in module.SEVERITIES}
        dependency = {'status': 'scanned', 'vulnerability_counts': counts, 'vulnerabilities': [], 'package_count': 0,
                      'license_occurrences': {}, 'license_legal_clearance': False, 'canonical_report_sha256': 'a'*64,
                      'filters_or_suppressions_applied': False, 'lockfiles_expected': [], 'lockfiles_observed': []}
        scan = {'secrets_redacted': True, 'finding_count': 0, 'findings': [], 'unreviewed_finding_count': 0, 'reviewed_false_positive_count': 0}
        proof = {'kind': 'homelab-source-security-proof', 'contract': module.security_review.CONTRACT, 'controller_commit': 'a'*40,
                 'full_history': True, 'raw_reports_public': False, 'services_changed': False,
                 'tool_policy_sha256': module.digest(source['modules/releases/security-tools.json']), 'history_commits': 5,
                 'secret_scans': {name: copy.deepcopy(scan) for name in ('git-history', 'source-tree', 'release-kit')},
                 'dependencies': dependency, 'scan_time_utc': '2026-12-11T00:00:00+00:00'}
        published = {'kind': 'homelab-current-source-only-review', 'controller_commit': 'a'*40, 'history_commits': 5,
                     'scan_time_utc': proof['scan_time_utc'], 'source_dependency_vulnerability_counts': counts,
                     'source_lockfiles_checked': [], 'unreviewed_secret_findings': 0,
                     **{key: False for key in ('full_security_acceptance', 'image_review_performed', 'tls_review_performed', 'stable_publication_allowed')}}
        return proof, published, source

    def test_scanner_recognition_is_explicitly_historical_and_source_only(self):
        proof, published, source = self.scanner_fixture()
        result = module.source_review(proof, published, source, 'a'*40)
        self.assertEqual(result['assessed_commit'], 'a'*40)
        self.assertFalse(result['rerun_by_this_review'])
        self.assertNotIn('image_counts', result)

    def test_mixed_source_missing_surface_unreviewed_secret_or_full_approval_is_refused(self):
        for mutate in ('controller', 'history', 'surface', 'secret', 'redaction', 'approval', 'dependencies'):
            proof, published, source = self.scanner_fixture()
            if mutate == 'controller': proof['controller_commit'] = 'b'*40
            if mutate == 'history': proof['full_history'] = False
            if mutate == 'surface': del proof['secret_scans']['release-kit']
            if mutate == 'secret': proof['secret_scans']['source-tree']['unreviewed_finding_count'] = 1
            if mutate == 'redaction': proof['secret_scans']['source-tree']['secrets_redacted'] = False
            if mutate == 'approval': published['full_security_acceptance'] = True
            if mutate == 'dependencies': proof['dependencies']['lockfiles_observed'] = ['unscanned.json']
            with self.subTest(mutate=mutate), self.assertRaises(ConfigError): module.source_review(proof, published, source, 'a'*40)

    def test_committed_report_cannot_silently_change_a_gate(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); (root/'docs/validation').mkdir(parents=True)
            report = {'open_gate_count': 9, 'stable_publication_allowed': False}
            (root/'docs/validation/production-acceptance.json').write_text(json.dumps(report), encoding='utf-8')
            module.check_snapshot(report, root)
            with self.assertRaises(ConfigError): module.check_snapshot({**report, 'open_gate_count': 0}, root)


if __name__ == '__main__':
    unittest.main()
