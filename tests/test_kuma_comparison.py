"""Recheck the checked-in single-role comparison and evidence boundaries."""
import json
import unittest
from copy import deepcopy

from homelab.config import ConfigError
from security.kuma_updates import build, report, verify


class KumaComparison(unittest.TestCase):
    def test_prior_and_current_totals(self):
        rows,history = report.baseline()
        doc = json.loads((report.ROOT/'docs/validation/kuma-dependency-security.json').read_bytes())
        self.assertEqual(doc['previous_lf_sha256'],report.HISTORY)
        self.assertEqual(doc['previous_summary'],report.summarize(rows.values()))
        for flag in (*verify.node.SCOPE,'stable_publication_allowed','automatic_promotion_allowed','live_images_scanned'):
            self.assertIs(doc[flag],False)
        self.assertEqual(doc['application_checks'],9)
        self.assertEqual(doc['mongodb_observations'],7)
        self.assertEqual(doc['retained_historical_roles'],39)
        record = doc['kuma']
        self.assertEqual(record['lock_sha256'],build.LOCK)
        self.assertEqual(record['previous_image_id'],history['images']['candidate'])
        self.assertEqual(record['added'],[])
        self.assertEqual(record['targets_removed_by_severity']['CRITICAL'],2)
        self.assertTrue(record['runtime_smoke'] and record['archive_roundtrip'])
        self.assertEqual(tuple(record['role']),report.ROLE)
        self.assertEqual(record['dependency_changes'],{k:[v['before'],v['package']['version']]
                         for k,v in build.lock()['replacements'].items()})
        verify.recovery(record)
        verify.provenance(record)
        bad = deepcopy(record)
        bad['details']['mongodb']['observations'][-1]['count'] = 1
        with self.assertRaises(ConfigError):
            verify.recovery(bad)
        bad = deepcopy(record)
        bad['contexts']['original']['helper_sha256'] = 'f'*64
        with self.assertRaises(ConfigError):
            verify.provenance(bad)
        counts = record['scans']['candidate']['vulnerability_counts']
        remaining = record['remaining_high_or_critical']
        self.assertFalse(any(v['package']=='mongodb' or v['id'] in {t[2] for t in verify.TARGETS}
                             for v in remaining))
        self.assertEqual(len(remaining),counts['HIGH']+counts['CRITICAL'])
        rows[report.ROLE].update(image_id=record['images']['candidate'],severity_counts=counts,
                                 critical_occurrences=[v for v in remaining if v['severity']=='CRITICAL'])
        self.assertEqual(doc['summary'],report.summarize(rows.values()))
