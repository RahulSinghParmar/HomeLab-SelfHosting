"""Offline boundaries for the isolated cross-spawn candidate."""
from unittest.mock import patch
import unittest

from homelab.config import ConfigError
from security.node_updates import packages
from security.spawn_updates import build, trial


class SpawnSecurity(unittest.TestCase):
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
