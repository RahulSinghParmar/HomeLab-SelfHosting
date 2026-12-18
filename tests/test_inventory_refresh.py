"""Reject stale provenance, replacements and incomplete critical comparisons."""
import io
import json
import unittest
import zipfile

from homelab.config import ConfigError
from security.refresh import inventory as inv
from security.refresh.debian import KEYS, primary_keys


class InventoryTest(unittest.TestCase):
    def test_archive_primary_fingerprints(self):
        lines = []
        for key in KEYS.values():
            lines.extend(['pub:', 'rvk:', 'fpr:::::::::' + key, 'sub:', 'fpr:::::::::other'])
        primary_keys(lines)
        for invalid in [lines[:-5], lines+lines[:5], lines[:2]+lines[3:], lines+['pub:']]:
            with self.assertRaises(ConfigError):
                primary_keys(invalid)

    def test_actual_roster_and_overlays(self):
        rows, jobs = inv.roster()
        self.assertEqual(len(jobs), 25)
        self.assertEqual(inv.summarize(rows.values())['critical_occurrences'], 57)
        self.assertEqual(rows[3, 'kuma', 'after-kuma']['sbom_artifact_member'], 'kuma-candidate-sbom.json')
        self.assertEqual(rows[2, 'immich', 'after-server']['sbom_artifact_member'],
                         'immich-candidate-server-sbom.json')
        self.assertEqual(rows[3, 'matrix', 'after-database']['sbom_artifact_member'],
                         'matrix-candidate-database-sbom.json')
        self.assertEqual(len({r['sbom_member_sha256'] for r in rows.values()}), 40)

    def test_bound_inventory(self):
        bom = dict(metadata=dict(component=dict(name='id')), components=[{}], bomFormat='CycloneDX')
        raw = json.dumps(dict(sbom=bom, production_data_used=False, legal_clearance=False,
                              built_image_id='id', controller_commit='rev')).encode()
        output = io.BytesIO()
        with zipfile.ZipFile(output, 'w') as archive:
            archive.writestr('item', raw)
        blob = output.getvalue()
        job = dict(sha256=inv.digest(blob), size=len(blob))
        row = dict(image_id='id', producer='rev', sbom_artifact_member='item', sbom_member_sha256=inv.digest(raw))
        self.assertEqual(inv.read_inventory(blob, job, row), bom)
        for field in row:
            with self.subTest(field=field), self.assertRaises(ConfigError):
                inv.read_inventory(blob, job, {**row, field:'different'})
        with self.assertRaises(ConfigError):
            inv.read_inventory(blob[:-1], job, row)

    def test_occurrences_are_not_deduplicated(self):
        a = dict(id='one', package='a', installed='1')
        b = dict(a, installed='2')
        self.assertEqual(inv.change([a, a], [a, b]),
                         dict(newly_reported=[['a','2','one']], no_longer_reported=[['a','1','one']]))
