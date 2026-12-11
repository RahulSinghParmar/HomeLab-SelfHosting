"""A documentation release cannot relabel application proof or waive scope."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from homelab.config import ConfigError
from tools import release_handoff_trial as module


class HandoffTests(unittest.TestCase):
    def test_complete_catalog_and_platform_boundaries_are_explicit(self):
        record = module.support()
        self.assertEqual(len(record['modules']), 21)
        self.assertEqual(set(record['platforms']), module.PLATFORMS)
        self.assertFalse(record['stable_publication_allowed'])

    def test_only_release_version_can_differ_in_application_inputs(self):
        old = {'homelab/__init__.py': b'__version__ = "1.0.0-alpha.4"\n',
               'modules/sample/images.json': b'original digest', 'tools/application_trial.py': b'checked'}
        new = {**old, 'homelab/__init__.py': b'__version__ = "1.0.0-rc.1"\n',
               'tools/release_handoff_trial.py': b'new evidence verifier'}
        self.assertEqual(module.require_unchanged(new, old), module.runtime_inputs(old))
        for change in ({'modules/sample/images.json': b'new digest'},
                       {'homelab/__init__.py': new['homelab/__init__.py']+b'new runtime behavior\n'},
                       {'tools/application_trial.py': b'different test'},
                       {'homelab/new_runtime.py': b'new behavior'}):
            with self.subTest(change=list(change)), self.assertRaises(ConfigError):
                module.require_unchanged({**new, **change}, old)
        with self.assertRaises(ConfigError):
            module.require_unchanged({name: value for name, value in new.items() if name != 'tools/application_trial.py'}, old)

    def test_missing_module_or_stable_claim_is_refused(self):
        record = module.support()
        catalog = (module.ROOT/'catalog/services.json').read_bytes()
        matrix = (module.ROOT/'docs/release-support.md').read_bytes()
        for mutate in ('missing', 'duplicate', 'stable', 'platform', 'exclusion'):
            with tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                changed = copy.deepcopy(record)
                if mutate == 'missing': changed['modules'].pop()
                if mutate == 'duplicate': changed['modules'][-1] = changed['modules'][0]
                if mutate == 'stable': changed['stable_publication_allowed'] = True
                if mutate == 'platform': changed['platforms'].append('unvalidated-platform')
                if mutate == 'exclusion': changed['excluded_release_tooling'].append('homelab/anything.py')
                (root/'docs').mkdir(); (root/'catalog').mkdir()
                (root/'catalog/services.json').write_bytes(catalog)
                (root/'docs/release-support.md').write_bytes(matrix)
                (root/'docs/release-support.json').write_text(json.dumps(changed), encoding='utf-8')
                for row in record['modules']:
                    for field in ('guide', 'evidence'):
                        path = root/row[field]; path.parent.mkdir(parents=True, exist_ok=True); path.touch()
                with self.subTest(mutate=mutate), self.assertRaises(ConfigError): module.support(root)

    def test_altered_or_unlocked_archive_cannot_supply_historical_proof(self):
        with self.assertRaises(ConfigError): module.inspect_archive(b'untrusted historical archive')

    def test_source_only_report_cannot_use_historical_or_incomplete_identity(self):
        for proof in ({}, {'kind': 'homelab-source-security-proof', 'controller_commit': module.BASELINE}):
            with self.assertRaises(ConfigError): module.verify_current_source(proof, 'a'*40, {})


if __name__ == '__main__':
    unittest.main()
