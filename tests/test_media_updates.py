"""Media security trial boundaries. No engine, network or application data."""
import unittest
from unittest.mock import patch

from homelab.config import ConfigError
from security.media_updates import layers, recovery, trial


class MediaUpdates(unittest.TestCase):
    def test_pins_and_rejection(self):
        self.assertEqual(layers.pins()['anyio']['version'], '4.14.2')
        with self.assertRaises(ConfigError):
            layers.donor(b'invalid')
        with self.assertRaises(ConfigError):
            layers.repack({}, {})
        compile(recovery.ML, 'cpu-smoke', 'exec')

    def test_matching_release(self):
        mapping = recovery.SERVICE_KEYS['immich']
        before = {key:key for key in mapping.values()}
        actual = {'before':before,'after':dict(before,server='new',machine_learning='new-ml')}
        config = {'services':{k:{'image':v,'mem_limit':'1g'} for k,v in mapping.items()}}
        new = recovery.upgrade(config,actual)
        self.assertEqual(new['services']['immich-server']['image'],'new')
        self.assertEqual(config['services']['immich-server']['image'],'server')
        self.assertEqual(new['services']['immich-machine-learning'],{'image':'new-ml','mem_limit':'1g'})
        for key in mapping.values():
            broken = dict(actual['after'])
            broken[key] = before[key] if key in ('server','machine_learning') else 'changed'
            with self.assertRaises(ConfigError):
                recovery.upgrade(config, dict(actual,after=broken))

    def test_no_local_build(self):
        with patch.dict('os.environ', {}, clear=True), patch.object(trial, 'media') as prepare:
            with self.assertRaises(ConfigError):
                trial.trial(None)
            prepare.assert_not_called()
