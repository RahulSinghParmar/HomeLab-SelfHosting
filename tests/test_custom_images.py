"""Hosted-only candidate boundaries and immutable build inputs."""
import copy
import json
import os
from pathlib import Path
import tempfile
import subprocess
import unittest
from types import SimpleNamespace
from unittest import mock

from homelab.config import ConfigError
from security.custom_images import builder, functional, trial
from security.custom_images import verify as evidence


class CustomImageTests(unittest.TestCase):
    def test_extension_policy_accepts_legacy_false_and_migrated_off_but_never_enabled_or_missing(self):
        for value in (False, 'off'):
            self.assertTrue(functional.extension_updates_disabled({'extensions.autoUpdate': value, 'extensions.autoCheckUpdates': False}))
        for value in (True, 'on', 'onlyEnabledExtensions', None, 0, 'false'):
            self.assertFalse(functional.extension_updates_disabled({'extensions.autoUpdate': value, 'extensions.autoCheckUpdates': False}))
        for value in (True, None, 0, 'false'):
            self.assertFalse(functional.extension_updates_disabled({'extensions.autoUpdate': 'off', 'extensions.autoCheckUpdates': value}))

    def test_candidate_unused_privileged_uid_helper_evidence_is_required(self):
        proof, sboms, producer = self.complete_evidence('code-server')
        proof['image_hygiene']['after']['unused_privileged_uid_helper_and_passwordless_sudo_configuration_absent'] = False
        with self.assertRaises(ConfigError): evidence.verify(proof, sboms, 'code-server', producer)

    def test_success_report_does_not_overwrite_already_emitted_sboms(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); fake = mock.Mock(); fake.work = root
            fake.scans = {phase: {'vulnerability_counts': {'CRITICAL': 1, 'HIGH': count}}
                          for phase, count in (('before', 2), ('after', 1))}
            fake.sboms = {phase: {'synthetic': phase} for phase in ('before', 'after')}
            fake.report.return_value = {'status': 'passed-with-remaining-findings'}
            application = mock.Mock(); application.run.return_value = (['synthetic-check'], {})
            args = SimpleNamespace(module='nextcloud', work_root=root/'work', controller_sha='a'*40,
                                   baseline_probe=False, output=root/'custom-nextcloud.json')
            def exclusive(path, value):
                with path.open('x', encoding='utf-8') as target: json.dump(value, target)
            with mock.patch.object(trial, 'Build', return_value=fake), \
                 mock.patch.object(trial, 'Functional', return_value=application), \
                 mock.patch.object(trial, 'write_private', side_effect=exclusive), mock.patch('builtins.print'):
                trial.main(args)
            self.assertTrue(json.loads(args.output.read_bytes())['security_counts_improved'])
            self.assertEqual(len(list(root.glob('*.json'))), 3)

    def complete_evidence(self, module):
        producer = 'a'*40; record = builder.policy()
        proof = {key: False for key in evidence.FALSE_FLAGS}
        proof.update(kind='homelab-custom-image-security', contract='custom-image-security-v1',
                     controller_commit=producer, module=module, status='passed-with-remaining-findings',
                     actual_output_scanned=True, platform='linux/amd64', checks=sorted(evidence.CHECKS[module]),
                     base_inputs=record[module], images={}, contexts={}, scans={},
                     details={'observed_versions': {}, 'observed_developer_tool_versions': {}},
                     frozen_database_files_sha256={key: {'metadata.json': 'b'*64} for key in ('db', 'java-db')},
                     image_hygiene={'after': {'baked_access_configuration_present': False,
                                             'unused_privileged_uid_helper_and_passwordless_sudo_configuration_absent': True}})
        sboms = {}
        for phase, digit in (('before', 'c'), ('after', 'd')):
            image = 'sha256:'+digit*64; context = evidence.expected_context(module, phase)
            proof['images'][phase] = image; proof['contexts'][phase] = context
            proof['scans'][phase] = {'built_image_id': image, 'context_sha256': context['sha256'],
                'status': 'scanned', 'vulnerability_counts': {name: 0 for name in builder.security_review.SEVERITIES},
                'vulnerabilities': [], 'package_count': 1, 'license_occurrences': {'MIT': 1},
                'license_legal_clearance': False, 'filters_or_suppressions_applied': False,
                'canonical_report_sha256': 'e'*64}
            proof['details']['observed_versions'][phase] = record[module][phase]['version'] if module == 'nextcloud' else {
                'code_server': record[module][phase]['version'], 'node': 'v'+record[module][phase]['node']['version']}
            if module == 'code-server':
                selected = record[module][phase]
                proof['details']['observed_developer_tool_versions'][phase] = selected['developer_tool_versions'] if phase == 'before' else {
                    key: selected[key]['version'] for key in ('go','github_cli')}
            sboms[phase] = {'kind': 'homelab-custom-image-sbom', 'controller_commit': producer, 'module': module,
                'variant': phase, 'built_image_id': image, 'context_sha256': context['sha256'],
                'production_data_used': False, 'legal_clearance': False,
                'sbom': {'bomFormat': 'CycloneDX', 'components': [{'name': 'synthetic-package'}]}}
        return proof, sboms, producer

    def test_complete_proof_binding_accepts_both_profiles_and_refuses_tampering(self):
        for module in evidence.CHECKS:
            proof, sboms, producer = self.complete_evidence(module)
            result = evidence.verify(proof, sboms, module, producer)
            self.assertEqual(result['checks_passed'], len(evidence.CHECKS[module]))
            for section, field, value in (('contexts', 'after', {'sha256': 'f'*64}),
                                           ('images', 'after', proof['images']['before'])):
                altered = copy.deepcopy(proof); altered[section][field] = value
                with self.subTest(module=module, field=section), self.assertRaises(ConfigError):
                    evidence.verify(altered, sboms, module, producer)
            altered = copy.deepcopy(sboms); altered['after']['controller_commit'] = 'f'*40
            with self.assertRaises(ConfigError): evidence.verify(proof, altered, module, producer)

    def test_candidate_baked_access_configuration_is_refused(self):
        proof, sboms, producer = self.complete_evidence('code-server')
        proof['image_hygiene']['after']['baked_access_configuration_present'] = True
        with self.assertRaises(ConfigError): evidence.verify(proof, sboms, 'code-server', producer)

    def test_baseline_diagnostic_never_substitutes_for_full_evidence(self):
        with self.assertRaises(ConfigError): evidence.verify({'kind': 'homelab-custom-image-baseline-diagnostic'}, {}, 'nextcloud', 'a'*40)

    def test_recovery_check_cannot_be_missing_duplicated_or_replaced(self):
        for module, expected in evidence.CHECKS.items():
            complete = sorted(expected); evidence.require_checks(module, complete)
            for altered in (complete[:-1], complete+[complete[0]], complete[:-1]+['unrelated-shallow-test']):
                with self.subTest(module=module), self.assertRaises(ConfigError): evidence.require_checks(module, altered)

    def test_base_scan_cannot_masquerade_as_custom_output_scan(self):
        context = {'sha256': 'b'*64}
        with self.assertRaises(ConfigError): evidence.scan_binding({'built_image_id': 'sha256:'+'a'*64, 'context_sha256': 'b'*64}, 'sha256:'+'c'*64, context)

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
        self.assertIn('20261211T000000Z', script)
        self.assertIn('Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg', script)
        self.assertNotIn('trusted=yes', script)
        self.assertNotIn('AllowUnauthenticated', script)
        self.assertIn('exit 64', script)


if __name__ == '__main__':
    unittest.main()
