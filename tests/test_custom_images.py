"""Hosted-only candidate boundaries and immutable build inputs."""
import copy
import json
import os
from pathlib import Path
import tempfile
import subprocess
import unittest
from unittest import mock

from homelab.config import ConfigError
from security.custom_images import builder, functional


class CustomImageTests(unittest.TestCase):
    def test_diagnostic_only_repeats_exact_public_literal_messages(self):
        self.assertEqual(builder.safe_reason(ConfigError('Image drift')), 'Image drift')
        self.assertEqual(builder.safe_reason(KeyError('after')), 'missing-public-field:after')
        self.assertEqual(builder.safe_reason(RuntimeError('synthetic-private-token-do-not-publish')), 'detail-withheld')

    def test_valid_default_engine_byte_output_is_accepted(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            values = [b'default\n', json.dumps([{'Endpoints': {'docker': {'Host': 'unix:///var/run/docker.sock'}}}]).encode(), b'']
            responses = [subprocess.CompletedProcess([], 0, stdout=value, stderr=b'') for value in values]
            with mock.patch.object(builder, 'hosted_guard'), mock.patch.dict(os.environ, {'RUNNER_TEMP': str(root)}), \
                 mock.patch.object(builder.releases, 'git', return_value=b'a'*40), \
                 mock.patch.object(builder.Build, 'run', side_effect=responses):
                checked = builder.Build('nextcloud', root/'new-trial', 'a'*40)
                self.assertEqual(checked.controller, 'a'*40)

    def test_public_candidates_are_pinned_and_preserve_publishers(self):
        value = builder.policy()
        self.assertFalse(value['automatic_promotion_allowed'])
        self.assertFalse(value['production_changes_allowed'])
        for name in ('code-server', 'nextcloud'):
            self.assertNotEqual(value[name]['before']['version'], value[name]['after']['version'])
            for phase in ('before', 'after'): self.assertIn('@sha256:', value[name][phase]['base'])

    def test_missing_hosted_identity_or_remote_engine_override_is_refused(self):
        valid = {'GITHUB_ACTIONS': 'true', 'RUNNER_ENVIRONMENT': 'github-hosted', 'RUNNER_OS': 'Linux'}
        for changed in ({}, {**valid, 'RUNNER_ENVIRONMENT': 'self-hosted'}, {**valid, 'DOCKER_HOST': 'tcp://example.test:2375'},
                        {**valid, 'DOCKER_CONTEXT': 'production'}):
            with mock.patch.object(builder.sys, 'platform', 'linux'), mock.patch.dict(os.environ, changed, clear=True):
                with self.assertRaises(ConfigError): builder.hosted_guard()
        with mock.patch.object(builder.sys, 'platform', 'win32'), mock.patch.dict(os.environ, valid, clear=True):
            with self.assertRaises(ConfigError): builder.hosted_guard()

    def test_foreign_publisher_and_unpinned_candidate_are_refused(self):
        for reference in ('third-party.example/code-server:latest', 'ghcr.io/coder/code-server:latest'):
            with tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary); value = copy.deepcopy(builder.policy())
                value['code-server']['after']['base'] = reference
                (root/'policy.json').write_text(json.dumps(value), encoding='utf-8')
                with mock.patch.object(builder, 'HERE', root), self.assertRaises(ConfigError): builder.policy()

    def test_changed_original_context_is_not_silently_a_baseline(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); context = root/'modules/code-server/image'; context.mkdir(parents=True)
            for name in builder.policy()['baseline_context_sha256']:
                (context/name).write_bytes((builder.ROOT/'modules/code-server/image'/name).read_bytes())
            (context/'settings.json').write_text('{}', encoding='utf-8')
            with mock.patch.object(builder, 'ROOT', root), self.assertRaises(ConfigError): builder.policy()

    def test_candidate_handoff_preserves_resources_mounts_and_auth_config(self):
        fake = mock.Mock(); fake.module = 'code-server'; fake.work = Path(tempfile.gettempdir()); fake.images = {'before': 'sha256:'+'a'*64, 'after': 'sha256:'+'b'*64}
        fake.policy = builder.policy(); trial = functional.Functional(fake)
        before, after = trial.code_spec('before'), trial.code_spec('after')
        after['services']['code-server']['image'] = before['services']['code-server']['image']
        after['services']['code-server']['environment'] = before['services']['code-server']['environment']
        self.assertEqual(before, after)
        self.assertFalse(before['networks']['editor']['internal'])
        self.assertEqual(before['services']['code-server']['cap_drop'], ['ALL'])

    def test_cleanup_refuses_foreign_compose_path_before_docker(self):
        with tempfile.TemporaryDirectory() as temporary:
            fake = mock.Mock(); fake.module = 'code-server'; fake.work = Path(temporary)
            trial = functional.Functional(fake)
            trial.composes = [(Path(temporary).parent/'unowned.json', 'production')]
            with self.assertRaises(ConfigError): trial.cleanup()
            fake.text.assert_not_called()

    def test_pinned_snapshot_keeps_signature_checks_and_rejects_other_dates(self):
        script = (builder.HERE/'freeze-debian-sources.sh').read_text(encoding='utf-8')
        self.assertIn('20261210T000000Z', script)
        self.assertIn('Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg', script)
        self.assertNotIn('trusted=yes', script)
        self.assertNotIn('AllowUnauthenticated', script)
        self.assertIn('exit 64', script)


if __name__ == '__main__':
    unittest.main()
