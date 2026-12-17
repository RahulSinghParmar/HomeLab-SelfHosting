"""Offline checks for the versioned, historical candidate comparison."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from homelab.config import ROOT, ConfigError
from security import reconcile as review


REPORTS = ROOT / 'docs/validation'


class CandidateComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = review.reconcile()

    def test_paired_deltas_are_separate_from_mixed_date_inventory(self):
        old = self.report['original_summary']
        current = self.report['summary']
        self.assertEqual((old['critical_occurrences'], old['high_occurrences']), (93, 3295))
        self.assertEqual(current, {
            'image_roles': 40, 'critical_occurrences': 88, 'high_occurrences': 3296,
            'distinct_critical_cve_ids': 32, 'critical_occurrences_with_scanner_fixed_version': 31,
            'severity_counts': {'CRITICAL': 88, 'HIGH': 3296, 'MEDIUM': 9419, 'LOW': 7341, 'UNKNOWN': 1110},
        })
        changes = self.report['changes'].values()
        self.assertEqual(sum(change['paired_delta']['CRITICAL'] for change in changes), -5)
        self.assertEqual(sum(change['paired_delta']['HIGH'] for change in changes), -18)
        self.assertEqual(sum(change['ledger_delta']['HIGH'] for change in changes), 1)
        self.assertEqual(sum(len(change['target_advisories_removed']) for change in changes), 5)

    def test_role_replacements_preserve_provenance_and_companion_boundaries(self):
        before = json.loads((REPORTS / review.LEDGER).read_bytes())['roles']
        original = {(r['batch'], r['profile'], r['variant']): r for r in before}
        updated = {(r['batch'], r['profile'], r['variant']): r for r in self.report['roles']}
        self.assertEqual(original.keys(), updated.keys())
        changed = {key for key in original if original[key]['image_id'] != updated[key]['image_id']}
        self.assertEqual(changed, {(2, 'affine', 'after-affine'), (2, 'immich', 'after-server')})
        self.assertTrue(self.report['changes']['affine']['baseline_rebuilt'])
        self.assertFalse(self.report['changes']['immich']['baseline_rebuilt'])
        for key in changed:
            change = self.report['changes'][key[1]]
            self.assertEqual(change['patched_image_id'], updated[key]['image_id'])
            self.assertNotEqual(original[key]['producer'], updated[key]['producer'])
            self.assertNotEqual(original[key]['sbom_canonical_sha256'], updated[key]['sbom_canonical_sha256'])
            self.assertEqual(updated[key]['evidence'], review.PATCH)
            companions = change['companion_identity_changes']
            self.assertEqual(set(companions), {'after-database'})
            db = updated[2, key[1], 'after-database']['image_id']
            self.assertEqual(companions['after-database']['retained_image_id'], db)
            self.assertNotEqual(companions['after-database']['unscanned_trial_image_id'], db)
        affine = updated[2, 'affine', 'after-affine']
        self.assertEqual(sum(row['package'] == 'cross-spawn' for row in affine['critical_occurrences']), 2)

    def test_blockers_remain_outside_candidate_counts(self):
        self.assertEqual(self.report['open_optional_registry_only']['flaresolverr']['CRITICAL'], 43)
        self.assertEqual(len(self.report['historical_license_review_scopes']), 7)
        for key in ('live_images_scanned', 'fresh_scans_performed', 'module_defaults_promoted',
                    'legal_clearance', 'stable_production_approval', 'stable_publication_allowed'):
            self.assertIs(self.report[key], False)
        self.assertEqual(json.loads(json.dumps(self.report)), self.report)

    def test_no_duplicates_partial_surfaces_or_silently_inconsistent_rows(self):
        rows = self.report['roles']
        self.assertEqual(review.summarize(reversed(rows)), self.report['summary'])
        for invalid in (rows[:-1], rows + [rows[0]], rows[:-1] + [rows[0]]):
            with self.assertRaises(ConfigError):
                review.summarize(invalid)
        for field, bad in (('HIGH', -1), ('HIGH', True), ('CRITICAL', 0)):
            changed = deepcopy(rows[0])
            changed['severity_counts'][field] = bad
            with self.assertRaises(ConfigError):
                review.summarize([changed, *rows[1:]])

    def test_digests_are_portable_and_every_input_is_bound(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            for name, fingerprint in self.report['input_sha256_lf'].items():
                raw = (REPORTS / name).read_bytes().replace(b'\r\n', b'\n')
                self.assertEqual(hashlib.sha256(raw).hexdigest(), fingerprint)
                (path / name).write_bytes(raw)
            self.assertEqual(review.reconcile(path), self.report)
            for name in self.report['input_sha256_lf']:
                target = path / name
                raw = target.read_bytes()
                for tampered in (raw + b' ', raw.replace(b'\n', b'\r\n', 1)):
                    target.write_bytes(tampered)
                    with self.assertRaises(ConfigError):
                        review.reconcile(path)
                target.write_bytes(raw.replace(b'\n', b'\r\n'))
            self.assertEqual(review.reconcile(path), self.report)
            (path / review.PATCH).unlink()
            with self.assertRaises(ConfigError):
                review.reconcile(path)

    def test_a_different_runtime_or_incomplete_recovery_cannot_replace_a_role(self):
        def replace_image(trial):
            trial['runtime_observations'][1]['service_images']['migration'] = 'sha256:' + 'a' * 64

        def drift_baseline(trial):
            trial['image_sources']['before-affine']['build_args']['DEBIAN_SNAPSHOT'] = 'other'

        evidence = review._evidence(REPORTS)
        for mutate in (replace_image, drift_baseline, lambda trial: trial['recovery_checks'].pop(),
                       lambda trial: trial['runtime_observations'].pop(),
                       lambda trial: trial['candidate_high_and_critical']['affine'].pop(),
                       lambda trial: trial.update(profile_job_conclusion='failure')):
            altered = deepcopy(evidence)
            mutate(altered[1]['profiles']['affine'])
            with patch.object(review, '_evidence', return_value=altered), self.assertRaises(ConfigError):
                review.reconcile()


if __name__ == '__main__':
    unittest.main()
