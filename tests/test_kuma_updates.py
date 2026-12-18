"""Regressions for the read-only intake and the disposable Kuma controller."""
import unittest
from unittest.mock import patch

from homelab.config import ConfigError
from security.kuma_updates import build, mongo, trial, verify


class KumaUpdates(unittest.TestCase):
    def test_guard_before_build(self):
        with patch.dict('os.environ',{},clear=True),patch.object(trial,'baseline') as start:
            with self.assertRaises(ConfigError):
                trial.trial(None)
            start.assert_not_called()

    def test_versions_and_archives(self):
        pins = build.lock()
        self.assertEqual(len(pins['consumers']),6)
        self.assertEqual(len(pins['replacements']),8)
        for name in ['mongodb','tar']:
            pin = pins['replacements'][name]
            self.assertTrue(pin['expected']['licenses'])
            with self.assertRaises(ConfigError):
                build.packages.verify(b'changed',pin['package'])
        with self.assertRaises(ConfigError):
            build.types(b'changed',None)
        with patch.object(build,'source',return_value=b'{}'):
            with self.assertRaises(ConfigError):
                build.lock()

    def test_no_suppression_or_added_high(self):
        old = [dict(package=n,installed=v,id=k,severity='CRITICAL') for n,v,k in verify.TARGETS]
        original = dict(vulnerabilities=old)
        clean = dict(vulnerabilities=[])
        verify.compare(original,clean)
        for row in [old[0],dict(old[0],severity='HIGH',package='other',id='other'),
                    dict(old[0],severity='MEDIUM',id='other')]:
            with self.assertRaises(ConfigError):
                verify.compare(original,dict(vulnerabilities=[row]))
        with self.assertRaises(ConfigError):
            verify.compare(clean,clean)

    def test_new_beats_and_identity_required(self):
        images = {'original':'before','candidate':'after'}
        records = [dict(stage=label,image=images[phase],id=1,first=1,count=i+1,latest=i+1)
                   for i,(label,phase) in enumerate(mongo.STEPS)]
        data = dict(fixture=build.lock()['database'],observations=records,internal_only=True,cleaned=True,
                    scheduled_count_verified=True,bad_password_rejected=True,
                    backup_sha256=dict(old='a'*64,new='b'*64))
        verify.monitor(data,images)
        for changes in (dict(latest=1),dict(id=2),dict(first=2),dict(count=1),dict(image='before')):
            bad = records[:-1]+[dict(records[-1],**changes)]
            with self.assertRaises(ConfigError):
                verify.monitor(dict(data,observations=bad),images)
