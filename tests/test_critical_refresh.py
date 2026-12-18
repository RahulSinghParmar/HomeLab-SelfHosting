"""Recount the published refresh and refuse unsupported source or scope changes."""
import json
import unittest
from copy import deepcopy

from homelab.config import ConfigError
from security.refresh import inventory as inv, report


class RefreshReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((inv.REPORTS / 'critical-image-refresh.json').read_bytes())

    def test_public_counts_and_provenance(self):
        d = self.data
        rows, archives = inv.roster()
        inputs = inv.locked(inv.HERE / 'inputs.json', report.INPUTS)
        self.assertEqual(d['jobs'], inputs['jobs'])
        self.assertEqual(d['inputs_sha256'], report.INPUTS)
        self.assertEqual(d['prior_summary'], inv.summarize(rows.values()))
        report.checked_db(d['refresh'])
        self.assertEqual(d['refresh']['controller'], d['jobs']['refresh']['commit'])
        for flag in report.BOUNDARIES:
            self.assertIs(d[flag], False)
        self.assertEqual([tuple(t['role']) for t in d['roles']], list(rows))
        for t in d['roles']:
            row = rows[tuple(t['role'])]
            self.assertEqual(row['sbom_member_sha256'], t['inventory'])
            self.assertEqual(row['image_id'], t['image_id'])
            self.assertEqual(row['source_job_url'], t['producer_job'])
            self.assertIn(t['producer_job'], archives)
            self.assertEqual(t['prior_counts'], row['severity_counts'])
            diff = inv.change(row['critical_occurrences'], t['critical'])
            self.assertEqual(diff['newly_reported'], t['newly_reported'])
            self.assertEqual(t['no_longer_reported'], diff['no_longer_reported'])
            row.update(critical_occurrences=t['critical'], severity_counts=t['severity_counts'])
            for issue in t['critical']:
                if issue['source'] == 'pypi/django':
                    self.assertEqual((issue['installed'], issue['id']), ('5.2.19', 'CVE-2026-132092'))
                    self.assertIn(d['paperless_upstream']['django'], issue['fixed'].split(', '))
                    continue
                suite, package = issue['source'].split('/')
                candidate = d['signed_package_review']['suites'][suite]['packages'][issue['package']]
                self.assertEqual(candidate['source'], package)
                decision = d['distribution_advisories'][issue['source']][issue['id']]
                self.assertEqual(decision.get('fixed_version', ''), issue['fixed'])
                if issue['fixed']:
                    self.assertEqual(issue['fixed'], candidate['version'])
        self.assertEqual(inv.summarize(rows.values()), d['summary'])
        self.assertEqual(d['summary']['critical_occurrences'], 62)
        self.assertEqual(d['summary']['critical_occurrences_with_scanner_fixed_version'], 5)
        self.assertEqual(d['summary']['distinct_critical_cve_ids'], 20)
        self.assertEqual(d['summary']['high_occurrences'], 3389)
        self.assertEqual(sum(len(t['newly_reported']) for t in d['roles']), 5)

    def test_rebuild_boundaries(self):
        d = self.data
        self.assertIs(d['paperless_upstream']['image_validated'], False)
        self.assertEqual(set(d['rebuilt_profiles']), set(report.PROFILES))
        for name, profile in d['rebuilt_profiles'].items():
            self.assertEqual(profile['database'], d['refresh']['database']['trivy.db'])
            self.assertEqual(len(profile['checks']), profile['checks_passed'])
            if name == 'code-server':
                report.custom.require_checks(name, profile['checks'])
            else:
                self.assertEqual(set(profile['checks']), report.personal.CHECKS)
            expected = {k['role'][2]:k for k in d['roles'] if k['role'][1] == name}
            self.assertEqual(set(profile['images']), set(expected))
            for variant, pair in profile['images'].items():
                self.assertEqual(pair['recorded_id'], expected[variant]['image_id'])
                self.assertEqual(pair['identical_image_id'], pair['recorded_id'] == pair['rebuilt_id'])
                self.assertIs(pair['matched_package_count_and_advisories'], True)

    def test_publisher_comparison_stays_separate(self):
        d = self.data
        comparison = d['publisher_comparison']
        self.assertIs(comparison['included_in_roster'], False)
        self.assertIs(comparison['application_trial_performed'], False)
        self.assertEqual(comparison['added_high_or_critical'], [])
        self.assertIn(['Django', 'CVE-2026-132092', 'CRITICAL'], comparison['removed_high_or_critical'])
        for phase, count in [('before', 8), ('after', 7)]:
            image = comparison['images'][phase]
            self.assertEqual(len(image['critical']), count)
            self.assertEqual(image['counts']['CRITICAL'], count)
            self.assertNotIn(image['config'], [t['image_id'] for t in d['roles']])
        self.assertEqual(comparison['images']['after']['revision'], d['paperless_upstream']['commit'])
        self.assertFalse(any(i['id'] == 'CVE-2026-132092' for i in comparison['images']['after']['critical']))

    def test_stale_or_expanded_scope(self):
        for key, value in [('database_updated','2020-01-01T00:00:00Z'), ('services_changed',True),
                           ('archives','0'*64), ('stable_publication_allowed',True)]:
            with self.subTest(key=key), self.assertRaises(ConfigError):
                report.checked_db({**self.data['refresh'],key:value})

    def test_signed_debian_coverage(self):
        good = self.data['signed_package_review']
        report.check_distribution(good)
        bad = deepcopy(good)
        bad['suites']['trixie']['packages']['linux-libc-dev']['kernel_objects'] = 1
        with self.assertRaises(ConfigError):
            report.check_distribution(bad)
        with self.assertRaises(ConfigError):
            report.check_distribution({**good, 'fingerprints':{}})
        bad = deepcopy(good)
        del bad['suites']['bookworm']['packages']['ffmpeg']
        with self.assertRaises(ConfigError):
            report.check_distribution(bad)
