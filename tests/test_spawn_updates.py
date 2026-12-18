"""Offline boundaries for the isolated cross-spawn candidate."""
import json
from unittest.mock import patch
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from homelab.config import ConfigError
from security.node_updates import packages
from security.spawn_updates import build, report, trial, verify


class SpawnSecurity(unittest.TestCase):
    def test_recount_three_verified_candidates(self):
        file = report.ROOT/'docs/validation/cross-spawn-security.json'
        evidence = json.loads(file.read_bytes())
        rows = report.baseline()
        self.assertEqual(evidence['previous_lf_sha256'],report.HISTORY)
        self.assertEqual(evidence['previous_summary'],report.summarize(rows.values()))
        self.assertEqual(set(evidence['profiles']),set(build.PROFILES))
        self.assertEqual(evidence['total_recovery_checks'],35)
        self.assertEqual(evidence['verified_copies'],5)
        for flag in (*verify.node.SCOPE,'automatic_promotion_allowed','stable_publication_allowed','live_images_scanned'):
            self.assertIs(evidence[flag],False)
        for name,p in evidence['profiles'].items():
            self.assertEqual(tuple(p['role']),report.ROLES[name])
            self.assertEqual(p['added'],[])
            self.assertEqual(p['lock_sha256'],build.LOCK)
            verify.provenance(name,p)
            verify.recovery(name,p)
            row = rows[report.ROLES[name]]
            self.assertEqual(row['severity_counts'],p['prior_counts'])
            self.assertEqual(row['image_id'],p['prior_image_id'])
            counts = p['scans']['candidate']['vulnerability_counts']
            issues = p['remaining_high_or_critical']
            self.assertTrue(all(v['package']!='cross-spawn' for v in issues))
            self.assertEqual(len(issues),counts['HIGH']+counts['CRITICAL'])
            removed = {v['id']:v['occurrences'] for v in p['removed'] if v['package']=='cross-spawn'}
            for advisory in verify.TARGETS:
                self.assertEqual(removed[advisory],len(build.paths(name,'7.0.6')))
            row.update(severity_counts=counts,critical_occurrences=[v for v in issues if v['severity']=='CRITICAL'])
        self.assertEqual(evidence['summary'],report.summarize(rows.values()))

    def test_signed_release(self):
        release = build.lock()
        self.assertEqual(release['package']['version'],'7.1.2')
        self.assertIn('LICENSE',release['expected']['licenses'])
        with self.assertRaises(ConfigError):
            packages.verify(b'changed',release['package'])

    def test_installed_paths(self):
        self.assertEqual(build.paths('affine','7.1.2'),['/app/node_modules/cross-spawn'])
        self.assertEqual(build.paths('kuma','7.1.2')[1],build.NPM)
        self.assertIn('.pnpm/cross-spawn@7.1.2/',build.paths('seerr','7.1.2')[0])
        with self.assertRaises(ConfigError):
            build.paths('seerr','latest')

    def test_no_workstation_execution(self):
        with patch.dict('os.environ',{},clear=True),patch.object(trial,'baseline') as start:
            with self.assertRaises(ConfigError):
                trial.trial(None)
            start.assert_not_called()

    def test_inventory_matches_every_path(self):
        def component(path):
            return {'name':'cross-spawn','version':'7.1.2','purl':'pkg:npm/cross-spawn@7.1.2',
                    'properties':[dict(name='aquasecurity:trivy:FilePath',value=path+'/package.json')]}
        rows = [component(p) for p in build.paths('seerr','7.1.2')]
        verify.inventory('seerr','candidate',{'components':rows})
        for bad in [rows[:1], [rows[0],rows[0]], rows+[rows[1]],
                    [dict(rows[0],version='7.0.6'),rows[1]],
                    [component('/app/node_modules/cross-spawn'),rows[1]]]:
            with self.assertRaises(ConfigError):
                verify.inventory('seerr','candidate',{'components':bad})

    def test_reject_advisory_substitution_and_partial_clearance(self):
        original = [dict(id=k,package='cross-spawn',installed='7.0.6',severity=v)
                    for k,v in verify.TARGETS.items()]*2
        scans = {'original':{'vulnerabilities':original},'candidate':{'vulnerabilities':[]}}
        verify.compare('kuma',scans)
        for remaining in [original[:1],[dict(original[0],id='CVE-2026-12345',package='different')]]:
            with self.assertRaises(ConfigError):
                verify.compare('kuma',dict(scans,candidate={'vulnerabilities':remaining}))
        with self.assertRaises(ConfigError):
            verify.compare('kuma',dict(scans,original={'vulnerabilities':original[:-1]}))

    def test_each_restore_must_use_the_right_dependency_and_image(self):
        images = {'original':'first','candidate':'second'}
        stages = {'source/compose.json':'original','old-recovered/compose.json':'original',
                  'fresh/compose.json':'candidate','candidate-recovered/compose.json':'candidate',
                  'spawn-kuma/candidate.compose.json':'candidate'}
        runtime = {k:dict(image=images[v],**verify.runtime('kuma',v)) for k,v in stages.items()}
        evidence = dict(images=images,checks=list(verify.REQUIRED['kuma']),
                        details=dict(original_backup_manifest_sha256='a'*64,runtime=runtime))
        verify.recovery('kuma',evidence)
        runtime['candidate-recovered/compose.json']['image']='first'
        with self.assertRaises(ConfigError):
            verify.recovery('kuma',evidence)
        with self.assertRaises(ConfigError):
            verify.recovery('kuma',dict(evidence,checks=evidence['checks'][:-1]))

    def test_old_recovery_retains_baseline_scope(self):
        rows = report.baseline()
        self.assertEqual(report.summarize(rows.values())['critical_occurrences'],68)
        self.assertEqual(len(rows),40)
        with self.assertRaises(ConfigError):
            report.report({})

    def test_digest_before_parsing_archive(self):
        with TemporaryDirectory() as tmp:
            file = Path(tmp)/'report.zip'
            file.write_bytes(b'invalid')
            url = 'https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/1/job/2'
            with self.assertRaisesRegex(ConfigError,'digest mismatch'):
                report.review('seerr',(file,'a'*40,url,'0'*64),{})
