"""Exercise the start menu without a real Docker daemon or application credentials."""
import argparse
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from homelab import start
from homelab.config import ConfigError, catalogs

RUNTIME = dict(context='default',endpoint='unix:///var/run/docker.sock',engine_id='test-only')


class GuidedStartTests(unittest.TestCase):
    def test_menu_and_unique_ports(self):
        self.assertTrue(set(start.APPS) <= catalogs()[0].keys())
        self.assertEqual(start.select('1,kuma,Paperless'), ['glance','uptime-kuma','paperless-ngx'])
        self.assertEqual(len(set(start.ports(list(start.APPS), []).values())), 11)
        for bad in ('', 'glance,1', 'portainer', 'unknown', 'glance,'):
            with self.assertRaises(ConfigError):
                start.select(bad)
        for bad in ('glance=13001','kuma=65536','kuma=-3','beszel=10000','1,2=9000'):
            with self.assertRaises(ConfigError):
                start.ports(['glance','uptime-kuma'], [bad])

    def setUp(self):
        parent = self.enterContext(tempfile.TemporaryDirectory())
        self.args = argparse.Namespace(root=Path(parent).resolve() / 'new setup', apps='glance',
                                       port=[], resume=False, plan_only=False)
        self.enterContext(patch.object(start.glance, 'port_free'))
        self.runtime = self.enterContext(patch.object(start.glance, 'local_runtime', return_value=RUNTIME))
        self.docker = self.enterContext(patch.object(start.glance, 'docker'))
        self.ready = self.enterContext(patch.object(start, 'wait_for_service'))
        self.up = self.enterContext(patch.object(start.glance, 'operate',
                                   return_value=dict(state='running', url='http://127.0.0.1:18081')))

    def launch(self, answer):
        return start.run(self.args, ask=answer, tell=lambda line: None)

    def test_plan_then_review(self):
        self.args.plan_only = True
        self.launch(lambda _: self.fail('unexpected question'))
        self.up.assert_not_called()
        self.assertEqual(self.docker.call_count,1)
        with self.assertRaises(ConfigError):
            self.launch(lambda _: '')
        self.args.resume, self.args.plan_only = True, False
        self.launch(lambda _: '')
        self.up.assert_not_called()
        with self.assertRaises(ConfigError):
            self.launch(lambda _: 'yes')
        self.up.assert_not_called()
        saved = start.read_private(self.args.root/'glance.json')
        self.launch(lambda _: saved['plan_id'])
        self.ready.assert_called_once_with('glance', 18081)
        self.up.assert_called_once_with(saved, 'up', saved['plan_id'])
        self.assertEqual(self.docker.call_args.args[0], ['pull','--platform','linux/amd64',saved['image']])

    def test_engine_change_stops_before_download(self):
        self.runtime.side_effect = [RUNTIME, dict(RUNTIME,engine_id='other')]
        with self.assertRaises(ConfigError):
            self.launch(lambda _: start.read_private(self.args.root/'glance.json')['plan_id'])
        self.assertEqual(self.docker.call_count,1)
        self.up.assert_not_called()

    def test_unsupported_limits_stop_before_storage_or_pulls(self):
        self.args.apps = 'glance,vaultwarden,karakeep'
        self.docker.return_value = 'true false'
        with self.assertRaisesRegex(ConfigError, 'swap limits'):
            self.launch(lambda _: self.fail('should stop before prompts'))
        self.assertFalse(self.args.root.exists())
        self.assertFalse(any(c.args[0][0] == 'pull' for c in self.docker.call_args_list))
        self.up.assert_not_called()

    def test_application_images_are_pinned(self):
        self.assertEqual(set(start.APPS), set(start.PROBES))
        for name, (key,port) in start.APPS.items():
            module = start.import_module('homelab.' + key)
            plan = module.make_plan(self.args.root.parent/name, port, RUNTIME)
            module.validate_plan(plan)
            self.assertTrue(start.images(name, module, plan))
            self.assertFalse(plan['docker_socket'])
            self.assertEqual(plan['access'],'loopback')
        with self.assertRaises(ConfigError):
            start.images('glance', start.glance, {'image':'glanceapp/glance:latest'})
