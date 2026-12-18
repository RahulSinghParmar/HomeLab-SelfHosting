"""Regression checks for guided private app forwarding and startup checks."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from homelab import karakeep, local_web, start, vaultwarden
from homelab.config import ConfigError

RUNTIME = dict(context='default', endpoint='unix:///var/run/docker.sock', engine_id='test-only')


class LocalWebTests(unittest.TestCase):
    def test_private_apps_have_one_fixed_forwarder_and_no_external_route(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        for module, port in [(vaultwarden, 80), (karakeep, 3000)]:
            with self.subTest(module=module):
                args = (root / 'host', 18060, RUNTIME)
                original = module.make_plan(*args)
                plan = module.make_plan(*args, web=True)
                module.validate_plan(original)
                module.validate_plan(plan)
                self.assertNotEqual(plan['plan_id'], original['plan_id'])
                self.assertEqual(plan['web']['target'], port)
                self.assertEqual(plan['web']['image'], module.browser_specification()['image'])
                changed = deepcopy(plan)
                changed['web']['target'] = 8081
                with self.assertRaises(ConfigError):
                    module.validate_plan(changed)
                extra = [module.new_credentials()] if module is karakeep else []
                spec = module.compose(plan, 'owner', *extra)
                self.assertTrue(spec['networks']['default']['internal'])
                self.assertFalse(spec['networks']['entry'].get('internal'))
                for role, service in spec['services'].items():
                    if role != 'web':
                        self.assertNotIn('ports', service)
                        self.assertNotIn('entry', service.get('networks', []))
                web = spec['services']['web']
                self.assertEqual(web['ports'], [dict(target=8080, published='18060',
                                                     host_ip='127.0.0.1', protocol='tcp')])
                self.assertEqual(web['cap_drop'], ['ALL'])
                self.assertTrue(web['read_only'])
                self.assertNotIn('volumes', web)
                self.assertNotIn('environment', web)
                self.assertEqual(web['user'], '65534:65534')
                self.assertIn("host: 'app', port: " + str(port), web['entrypoint'][2])

    def test_forwarder_drift_is_rejected_before_control(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        plan = vaultwarden.make_plan(root/'host', 18050, RUNTIME, web=True)
        spec = vaultwarden.compose(plan, 'user')['services']['web']
        ports = {'8080/tcp': [{'HostIp': '127.0.0.1', 'HostPort': '18050'}]}
        row = {
            'HostConfig': dict(ReadonlyRootfs=True, Privileged=False, CapDrop=['ALL'],
                               SecurityOpt=spec['security_opt'], NanoCpus=500000000, PidsLimit=32,
                               Memory=96*1024**2, RestartPolicy={'Name': 'unless-stopped'},
                               LogConfig={'Type': 'json-file', 'Config': spec['logging']['options']},
                               PortBindings=ports),
            'Config': dict(Image=spec['image'], Entrypoint=spec['entrypoint'], User=spec['user']),
            'Mounts': [], 'State': {'Running': True},
            'NetworkSettings': {'Ports': ports, 'Networks': {'trial_default': {}, 'trial_entry': {}}},
        }
        local_web.inspect(plan, 'trial', row, spec)
        for section, key, value in [
                ('Config', 'Entrypoint', ['sh']), ('Config', 'User', '0'),
                ('HostConfig', 'CapAdd', ['NET_ADMIN']), ('HostConfig', 'ExtraHosts', ['app:127.0.0.1']),
                ('NetworkSettings', 'Ports', None), ('NetworkSettings', 'Networks', {'trial_default': {}}),
                ('HostConfig', 'PortBindings', {'8080/tcp':[{'HostIp':'0.0.0.0','HostPort':'18050'}]})]:
            altered = deepcopy(row)
            altered[section][key] = value
            with self.assertRaises(ConfigError):
                local_web.inspect(plan, 'trial', altered, spec)
        with self.assertRaises(ConfigError):
            local_web.check_network(plan, 'trial', dict(Name='trial_default', Driver='bridge', Internal=False))

    def test_wait_for_service_uses_local_http_and_rejects_foreign_redirects(self):
        with patch.object(start.http.client, 'HTTPConnection') as http, patch.object(start.time, 'sleep'):
            response = http.return_value.getresponse.return_value
            response.status = 302
            response.getheader.return_value = '/login'
            start.wait_for_service('paperless-ngx', 18010)
            http.assert_called_once_with('127.0.0.1', 18010, timeout=5)
            response.getheader.return_value = '//example.invalid/'
            with patch.object(start.time,'monotonic',side_effect=[0, 0, 5]), self.assertRaises(ConfigError):
                start.wait_for_service('paperless-ngx', 18010, timeout=2)
            http.return_value.request.side_effect = ConnectionResetError()
            with patch.object(start.time,'monotonic',side_effect=[0, 0, 5]), self.assertRaisesRegex(ConfigError,'local check'):
                start.wait_for_service('glance', 18081, timeout=2)
