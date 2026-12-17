"""Recheck the retained counts and job receipts after hosted artifacts expire."""
import hashlib
import json
import unittest

from homelab.config import ROOT
from security.node_updates.report import ROLES, JOBS
from security.node_updates.verify import CHECKS, REQUIRED_CHECKS, SCOPE, TARGETS, packages
from security.reconcile import reconcile, summarize


class NodeEvidence(unittest.TestCase):
    def test_reviewed_comparison(self):
        raw = (ROOT / 'docs/validation/node-dependency-security.json').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), 'f5bd097b1194cc4ffc05ff2cc7cde13547ce58edc094a1423b2ba9941e991503')
        data = json.loads(raw)
        history = reconcile()
        self.assertEqual(history['summary'], data['previous_summary'])
        self.assertEqual(set(data['profiles']), set(ROLES))
        self.assertEqual(data['retained_historical_roles'], 38)
        self.assertTrue(data['mixed_date_comparison'])
        for flag in (*SCOPE, 'stable_publication_allowed', 'automatic_promotion_allowed', 'live_images_scanned'):
            self.assertIs(data[flag], False)
        rows = {(r['batch'], r['profile'], r['variant']): r for r in history['roles']}
        total = 0
        for profile, key in ROLES.items():
            result = data['profiles'][profile]
            parent = rows[key]
            self.assertEqual(parent['image_id'], result['previous_image_id'])
            self.assertEqual(parent['context_sha256'], result['context_sha256']['parent'])
            self.assertEqual(result['lock_sha256'], packages.LOCK_SHA256)
            self.assertTrue(JOBS.fullmatch(result['profile_job_url']))
            self.assertIs(result['archive_bytes_verified'], True)
            self.assertEqual(len(result['member_sha256']), 4)
            self.assertEqual(len(set(result['images'].values())), 3)
            self.assertEqual(result['recovery_checks'], sorted(CHECKS if profile == 'affine' else REQUIRED_CHECKS))
            total += len(result['recovery_checks'])
            self.assertEqual(result['cleared_in_pair'], sorted(TARGETS[profile]))
            counts = result['severity_counts']['candidate']
            self.assertLess(counts['CRITICAL'], result['severity_counts']['parent']['CRITICAL'])
            for level in ('CRITICAL', 'HIGH'):
                issues = result['candidate_critical_rows' if level == 'CRITICAL' else 'candidate_high_rows']
                self.assertEqual(counts[level], len(issues))
                self.assertTrue(all(r['severity'] == level and r['id'] not in TARGETS[profile] for r in issues))
                removed = sum(r['occurrences'] for r in result['removed_in_pair'] if r['severity'] == level)
                self.assertEqual(result['severity_counts']['parent'][level] - counts[level], removed)
            parent.update(severity_counts=counts, critical_occurrences=result['candidate_critical_rows'])
        self.assertEqual(total, data['total_accepted_recovery_checks'])
        self.assertEqual(data['summary'], summarize(rows.values()))
