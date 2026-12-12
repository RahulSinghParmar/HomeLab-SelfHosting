import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from homelab.config import ConfigError
from security.control_images import trial, verify


class ControlImageSecurityTests(unittest.TestCase):
    def test_publisher_and_module_manifests_are_bound(self):
        profiles = trial.read_policy()
        self.assertEqual(set(profiles), set(trial.PROFILES))
        self.assertEqual(trial.image_digest(profiles['kuma']['before']['kuma']),
                         trial.image_digest(profiles['kuma']['after']['kuma']))
        changed = copy.deepcopy(profiles)
        changed['portainer']['after']['engine'] = 'another/engine@sha256:' + 'a' * 64
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / 'policy.json').write_text(json.dumps({'profiles': changed}), encoding='utf-8')
            with patch.object(trial, 'HERE', path), self.assertRaises(ConfigError):
                trial.read_policy()

    def test_diagnostics_and_incomplete_recovery_cannot_be_accepted(self):
        producer = 'a' * 40
        proof = {key: False for key in verify.SCOPE_FLAGS}
        proof.update(kind='control-image-functional-diagnostic', controller_commit=producer,
                     profile='portainer', platform='linux/amd64',
                     policy_input=trial.read_policy()['portainer'])
        with self.assertRaisesRegex(ConfigError, 'Full exact-source profile'):
            verify.verify('portainer', producer, proof, {})
        proof.update(kind='control-image-security-proof',
                     checks=sorted(verify.REQUIRED_CHECKS - {'independent-original-image-recovery'}))
        with self.assertRaisesRegex(ConfigError, 'recovery checks are incomplete'):
            verify.verify('portainer', producer, proof, {})
