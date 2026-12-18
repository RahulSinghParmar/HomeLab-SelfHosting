"""Negative checks for the isolated Go runtime workflow."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from homelab.config import ConfigError
from security.go_updates import build, report, trial, verify


class GoTrials(unittest.TestCase):
    def test_hosted_guard_before_any_build(self):
        with patch.dict('os.environ',{},clear=True), patch.object(trial,'prepare') as prepare:
            with self.assertRaises(ConfigError):
                trial.trial(None)
            prepare.assert_not_called()

    def test_locked_files(self):
        spec = build.lock()
        self.assertEqual(verify.GO,'v'+spec['go']['version'][2:])
        for role,paths in verify.BASE.items():
            self.assertEqual(set(paths),{p.lstrip('/') for p in spec['originals'][role]})
            self.assertNotEqual(build.context(role,'a','b'),build.context(role,'c','b'))
        with patch.object(build,'source',return_value=b'{}'):
            with self.assertRaises(ConfigError):
                build.lock()

    def test_embedded_runtime_requires_dependency_edges(self):
        bom = {'components':[dict(name='helper',type='application'),dict(name='stdlib',version=verify.GO,
                type='library',purl='pkg:golang/stdlib@'+verify.GO)],
               'dependencies':[dict(ref='binary',dependsOn=['main']),dict(ref='main',dependsOn=['lib'])]}
        for row,ref in zip(bom['components'],('binary','lib')):
            row['bom-ref'] = ref
        verify.runtimes(bom,{'helper':verify.GO})
        bom['dependencies'].pop()
        with self.assertRaises(ConfigError):
            verify.runtimes(bom,{'helper':verify.GO})

    def test_findings_must_clear_without_new_risk(self):
        issue = dict(package='stdlib',severity='CRITICAL',id='CVE-2025-68121',installed='v1.24.4')
        old = dict(vulnerabilities=[issue])
        empty = dict(vulnerabilities=[])
        verify.compare('synapse',old,empty)
        for result in [issue,dict(issue,package='new',severity='HIGH',id='other'),dict(issue,severity='LOW',id='x')]:
            with self.assertRaises(ConfigError):
                verify.compare('synapse',old,dict(vulnerabilities=[result]))
        with self.assertRaises(ConfigError):
            verify.compare('synapse',empty,empty)

    def test_same_application_baseline(self):
        policy = verify.matrix_policy()
        self.assertEqual(policy['before'],policy['after'])
        self.assertEqual(verify.phases('matrix'),{'original-synapse','original-database',
                                                 'candidate-synapse','candidate-database'})

    def test_incomplete_or_conflicting_intake(self):
        with self.assertRaises(ConfigError):
            report.report({'kuma':None})
        self.assertEqual(len(report.baseline()),40)

    def test_pin_preserves_other_modules(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            mod, sums = folder/'go.mod', folder/'go.sum'
            mod.write_bytes(b'go 1.20\nrequire golang.org/x/sys v0.1.0\n')
            keep = b'github.com/moby/sys/user version a\ngithub.com/moby/sys/user version/go.mod b\n'
            sums.write_bytes(keep+b'golang.org/x/sys v0.1.0 old\n')
            pin = build.lock()['gosu']['sys']
            build.pin_sys(folder,pin)
            self.assertTrue(sums.read_bytes().startswith(keep))
            self.assertIn(pin['module'],sums.read_text())
            self.assertNotIn('v0.1.0',mod.read_text()+sums.read_text())
            with self.assertRaises(ConfigError):
                build.pin_sys(folder,pin)

    def test_module_finding_is_retained_even_at_low_severity(self):
        issue = {'package':'example.org/a','severity':'LOW'}
        sbom = {'components':[{'name':'example.org/a','purl':'pkg:golang/example.org/a@v1'}]}
        self.assertEqual(verify.go_findings({'vulnerabilities':[issue]},sbom),[issue])

    def test_recorded_comparison(self):
        rows = report.baseline()
        proof = json.loads((report.ROOT/'docs/validation/go-runtime-security.json').read_bytes())
        self.assertEqual(proof['previous_lf_sha256'],report.HISTORY)
        self.assertEqual(proof['previous_summary'],report.summarize(rows.values()))
        self.assertEqual(proof['total_recovery_checks'],18)
        self.assertEqual(proof['retained_historical_roles'],37)
        for flag in (*verify.SCOPE,'automatic_promotion_allowed','stable_publication_allowed','live_images_scanned'):
            self.assertIs(proof[flag],False)
        removed,modules = Counter(),Counter()
        for name,roles in build.ROLES.items():
            p = proof['profiles'][name]
            self.assertEqual(set(p['comparisons']),set(roles))
            self.assertEqual(p['lock_sha256'],build.LOCK)
            verify.provenance(name,p)
            verify.recovery(name,p)
            bad = deepcopy(p)
            if name=='matrix':
                bad['details']['version_observations'][-1]['images']['database'] = p['images']['original-database']
            else:
                bad['details']['runtime'].pop()
            with self.assertRaises(ConfigError):
                verify.recovery(name,bad)
            for role in roles:
                c = p['comparisons'][role]
                src,dst = verify.keys(role)
                self.assertEqual((c['before'],c['after']),(src,dst))
                self.assertEqual(c['original_runtimes'],verify.BASE[role])
                self.assertEqual(c['candidate_runtimes'],dict.fromkeys(verify.BASE[role],verify.GO))
                self.assertEqual(c['added'],[])
                self.assertEqual(c['candidate_go_findings'],[])
                removed.update(v['severity'] for v in c['original_stdlib_findings'])
                modules.update(v['severity'] for v in c['original_module_findings'])
                row = rows[(3,name,'after-'+role)]
                self.assertEqual(c['previous_image_id'],row['image_id'])
                counts = p['scans'][dst]['vulnerability_counts']
                high = c['remaining_high_or_critical']
                self.assertEqual(len(high),counts['CRITICAL']+counts['HIGH'])
                self.assertFalse(any(v['package']=='stdlib' for v in high))
                row.update(image_id=p['images'][dst],severity_counts=counts,
                           critical_occurrences=[v for v in high if v['severity']=='CRITICAL'])
        self.assertEqual(removed,proof['stdlib_removed_by_severity'])
        self.assertEqual(removed+modules,proof['go_removed_by_severity'])
        self.assertEqual(removed['CRITICAL'],4)
        self.assertEqual(proof['summary'],report.summarize(rows.values()))
