"""Negative checks for the isolated Go runtime workflow."""
import unittest
from unittest.mock import patch

from homelab.config import ConfigError
from security.go_updates import build, trial, verify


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
