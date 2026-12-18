"""Offline checks for the paired image plan and the application-only handoff."""
from types import SimpleNamespace
import unittest

from homelab.config import ConfigError
from security.trixie_updates import build, functional, trial


class Plan(unittest.TestCase):
    def test_scope(self):
        prior = build.history()
        affected = {tuple(t['role']) for t in prior['roles'] if any(v['fixed'] for v in t['critical'])}
        self.assertEqual(affected,set(build.ROLES.values()))
        self.assertEqual(sum(len(trial.expected(k)) for k in build.ROLES),90)
        for name in build.ROLES:
            self.assertFalse(trial.expected(name) & functional.VERSION_CHECKS)
            if build.ROLES[name][0] == 1:
                self.assertIn(functional.PACKAGE_CHECK, trial.expected(name))

    def test_build_args(self):
        for name in build.ROLES:
            files, spec = build.definition(name,build.PUBLISHER_ID,'1000:1000')
            if name == 'paperless':
                self.assertEqual(spec['args']['BASE_IMAGE'], build.PAPERLESS)
                self.assertIn(build.SNAPSHOT.encode(),files['freeze-debian-sources.sh'])
                self.assertIn(b'apt-get upgrade',files['Dockerfile'])
            else:
                self.assertEqual(spec['args']['PATCH_VERSION'],build.VERSIONS[1])
                self.assertEqual(len(spec['signed_archive']),4)
                self.assertIn(b'Signed-By:',files['Dockerfile'])
            for bad in ('', '1000\nRUN other'):
                with self.assertRaises(ConfigError):
                    build.definition(name,build.PUBLISHER_ID,bad)
        with self.assertRaises(ConfigError):
            build.definition('unknown',build.PUBLISHER_ID,'0')

    def test_handoff(self):
        images = dict(app='a',database='b', cache='c')
        r = SimpleNamespace(selected={}, profile='nextcloud', images=dict(after='updated'),
                            actual=dict(before=images,after=dict(images,app='updated')))
        spec = dict(services={k:dict(image=images[v]) for k,v in functional.SERVICE_KEYS['nextcloud'].items()})
        app = functional.Personal(r)
        updated = app.upgrade_spec(spec)
        self.assertEqual(updated['services']['app']['image'],'updated')
        self.assertEqual(updated['services']['cron']['image'],'updated')
        self.assertEqual(spec['services']['app']['image'],'a')
        r.actual['after']['database'] = 'other'
        with self.assertRaises(ConfigError):
            app.upgrade_spec(spec)
