"""Recount the public, reduced paired comparison without rerunning containers."""
from copy import deepcopy
import json
import unittest

from homelab.config import ConfigError
from security.refresh import inventory
from security.trixie_updates import build, report, verify


class TrixieComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((inventory.REPORTS/'trixie-security.json').read_bytes())
        cls.profiles = cls.doc['profiles']

    def test_integrity_and_scope(self):
        d = self.doc
        self.assertEqual(d['previous_lf_sha256'],build.HISTORY)
        self.assertEqual(d['inputs_lf_sha256'],report.LOCK)
        for flag in (*verify.FALSE,'production_approved','legal_clearance','live_images_scanned',
                     'automatic_promotion_allowed','interrupted_migration_tested'):
            self.assertIs(d[flag],False)
        metadata = inventory.locked(report.HERE/'inputs.json',report.LOCK)
        rows = verify.history_rows()
        for name, role in build.ROLES.items():
            evidence = self.profiles[name]
            self.assertEqual({k:evidence[k] for k in metadata[name]}, metadata[name])
            self.assertEqual(set(evidence['member_sha256']),report.FILES)
            verify.verify_context(name,evidence,rows[role])
            verify.verify_recovery(name,evidence)
            self.assertEqual(evidence['checks_passed'],len(evidence['checks']))
            self.assertEqual(evidence['baseline_change'],dict(newly_reported=[],no_longer_reported=[]))
            self.assertEqual(evidence['added_high_or_critical'],[])
            before,after = [evidence['scans'][k]['vulnerability_counts'] for k in verify.PHASES]
            self.assertEqual(before,evidence['prior_counts'])
            self.assertEqual(before['CRITICAL']-after['CRITICAL'],1)
            self.assertEqual(before['HIGH']-after['HIGH'],
                             sum(s=='HIGH' for _,_,s in evidence['removed_high_or_critical']))
            removed = inventory.change(evidence['critical_occurrences']['before'],
                                       evidence['critical_occurrences']['after'])
            if name=='paperless':
                self.assertEqual(removed['newly_reported'],[])
                self.assertEqual(removed['no_longer_reported'],[['Django','5.2.19','CVE-2026-132092']])
            else:
                # The inventory includes the installed version. ksmbd remains
                # on the replacement package and cannot count as a fix.
                old,new = build.VERSIONS
                self.assertEqual(removed['newly_reported'],[[build.HEADER,new,'CVE-2026-143060']])
                self.assertCountEqual(removed['no_longer_reported'],[
                    [build.HEADER,old,'CVE-2026-143060'],[build.HEADER,old,'CVE-2026-145924']])

    def test_arithmetic(self):
        for k,v in report.summarize(self.profiles).items():
            self.assertEqual(v,self.doc[k])
        self.assertEqual(self.doc['summary']['critical_occurrences'],57)
        self.assertEqual(self.doc['summary']['high_occurrences'],3234)
        self.assertEqual(self.doc['summary']['distinct_critical_cve_ids'],18)
        self.assertIs(self.doc['same_cve_database_as_refresh'],True)
        self.assertEqual(self.doc['summary']['critical_occurrences_with_scanner_fixed_version'],0)
        self.assertEqual(self.doc['retained_inventory_roles'],35)
        self.assertEqual(self.doc['application_checks'],90)

    def test_no_omission_or_role_substitution(self):
        bad = dict(self.profiles)
        del bad['nextcloud-data']
        with self.assertRaises(ConfigError):
            report.summarize(bad)
        bad['nextcloud-data'] = bad['nextcloud-custom']
        with self.assertRaises(ConfigError):
            report.summarize(bad)

    def test_recovery_evidence_is_mandatory(self):
        for name in build.ROLES:
            bad = deepcopy(self.profiles[name])
            bad['checks'].pop()
            with self.subTest(profile=name), self.assertRaises(ConfigError):
                verify.verify_recovery(name,bad)
        bad = deepcopy(self.profiles['paperless'])
        bad['details']['documents'][-1]['inventory_sha256'] = '0'*64
        with self.assertRaises(ConfigError):
            verify.verify_recovery('paperless',bad)
        bad = deepcopy(self.profiles['code-server'])
        bad['details']['headers'][5][1] = build.VERSIONS[1]
        with self.assertRaises(ConfigError):
            verify.verify_recovery('code-server',bad)

    def test_reject_mismatched_database_or_persistence_claims(self):
        for name in ('firefly','nextcloud-data','paperless'):
            bad = deepcopy(self.profiles[name])
            bad['details']['databases']['after']['version'] = '0.0'
            with self.subTest(profile=name), self.assertRaises(ConfigError):
                verify.verify_recovery(name,bad)
        for name,key,value in (
            ('nextcloud-custom','live_database_compatibility_tested',True),
            ('nextcloud-custom','backup_method','copy-during-writes'),
            ('code-server','persistent_scopes',['workspace']),
            ('code-server','candidate_fresh_default_disables_extension_auto_updates',False),
        ):
            bad = deepcopy(self.profiles[name])
            bad['details'][key] = value
            with self.subTest(profile=name,key=key), self.assertRaises(ConfigError):
                verify.verify_recovery(name,bad)
