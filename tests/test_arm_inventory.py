"""Offline identity and refusal tests. No Docker access or network calls."""
import copy
import json
import os
import unittest
from unittest.mock import patch

from homelab.config import ConfigError
from security.node_updates import arm_inventory as arm


class ArmInventory(unittest.TestCase):
    def test_preserved_publisher_scan(self):
        raw = (arm.ROOT / 'docs/validation/arm-publisher-security.json').read_bytes()
        self.assertEqual(arm.sha(raw), '03e25846c441f70502e08c860d19efe7cdd7e927c37149c8c79f65db9bbdcca2')
        proof = arm.verify(json.loads(raw), '3789ab8d61ea38707cec0f6bf165a8c4078a71a5')
        self.assertFalse(proof['applications_executed'])
        self.assertFalse(proof['recovery_verified'])
        self.assertEqual(sum(s['scan']['vulnerability_counts']['CRITICAL']
                             for s in proof['roles'].values()), 23)

    def test_workstation_and_self_hosted_denied(self):
        with patch.dict(os.environ, {'RUNNER_ENVIRONMENT': 'self-hosted'}, clear=True), \
                patch.object(arm, 'Build') as runtime, self.assertRaises(ConfigError):
            arm.inventory(None, '0' * 40)
        runtime.assert_not_called()

    def test_requires_exact_reconciled_roles(self):
        records = arm.reconcile()
        row = next(r for r in records['roles'] if r['variant'] == 'after-affine')
        row['reference'] = 'unreviewed'
        with patch.object(arm, 'reconcile', return_value=records), self.assertRaises(ConfigError):
            arm.selection()

    def test_reject_misdirected_scan(self):
        role = arm.selection()['affine']
        for arch, image in [('amd64', role['image_id']), ('arm64', role['platform_manifest'])]:
            raw = {'ArtifactType': 'container_image', 'SchemaVersion': 2,
                   'Metadata': {'ImageConfig': {'os': 'linux', 'architecture': arch}, 'ImageID': image}}
            with self.assertRaises(ConfigError):
                arm.reduce_scan(raw, role)

    def test_validate_exact_coverage_and_claims(self):
        roles = arm.selection()
        for role in roles.values():
            raw = {'ArtifactType': 'container_image', 'SchemaVersion': 2,
                   'Results': [{'Packages': [{'Name': 'example', 'Version': '1'}],
                                'Licenses': [{'Name': 'MIT'}]}],
                   'Metadata': {'ImageConfig': {'os': 'linux', 'architecture': 'arm64'},
                                'ImageID': role['image_id']}}
            role['scan'] = arm.reduce_scan(raw, role)
        producer = 'f' * 40
        report = {**arm.SCOPE, 'controller_commit': producer, 'roles': roles,
                  'scan_time_utc': '2026-12-17T00:00:00Z',
                  'frozen_database_files_sha256': {
                      'db': {'metadata.json': 'a'*64, 'trivy.db': 'b'*64},
                      'java-db': {'metadata.json': 'c'*64, 'trivy-java.db': 'd'*64}}}
        arm.verify(report, producer)
        for change in (lambda r: r['roles'].pop('kuma'),
                       lambda r: r['roles']['affine'].update(image_id=roles['kuma']['image_id']),
                       lambda r: r['roles']['kuma'].update(scan_reference='floating:latest'),
                       lambda r: r['roles']['kuma']['scan'].update(package_count=0),
                       lambda r: r['frozen_database_files_sha256'].pop('db'),
                       lambda r: r.update(controller_commit='0' * 40),
                       lambda r: r.update(recovery_verified=True),
                       lambda r: r.update(stable_publication_allowed=True),
                       lambda r: r.update(legal_clearance=True)):
            amended = copy.deepcopy(report)
            change(amended)
            with self.assertRaises(ConfigError):
                arm.verify(amended, producer)
