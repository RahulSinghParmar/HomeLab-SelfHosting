"""Walkthrough evidence cannot waive absent hardware, human or database checks."""
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import patch
from homelab import __version__, operator_walkthrough as module
from homelab.config import ConfigError
from tools.operator_walkthrough_trial import extract_source


class WalkthroughTests(unittest.TestCase):
    def proof(self):
        spec=module.policy()
        return {'kind':'homelab-operator-walkthrough-proof','contract':module.CONTRACT,
                'controller_commit':'a'*40,'version':__version__,'host':'linux-hosted-amd64',
                'source_archive_sha256':'b'*64,'baseline_commit':spec['baseline_commit'],
                'checks':dict.fromkeys(module.CHECKS,True),
                'images':{key:spec[key] for key in ('source_image','source_version','target_image','target_version')},
                'screenshots':dict.fromkeys(('installation.png','upgrade.png','recovery.png'),'c'*64),
                **dict.fromkeys(module.SCOPES,False)}

    def test_selected_application_proof_keeps_wider_gates_open(self):
        result=module.verify(self.proof(),'a'*40)
        self.assertEqual(result['checks_passed'],20)
        self.assertFalse(result['stable_publication_allowed'])
        self.assertFalse(result['database_migration_tested'])
        self.assertFalse(result['independent_human_tested'])

    def test_missing_checks_extra_fields_and_unearned_scope_refused(self):
        for mutate in (lambda p:p['checks'].__setitem__('health_failure_is_detected',False),
                       lambda p:p.__setitem__('production_services_changed',True),
                       lambda p:p.__setitem__('database_migration_tested',True),
                       lambda p:p.__setitem__('host','macos'),
                       lambda p:p.__setitem__('controller_commit','d'*40),
                       lambda p:p['images'].__setitem__('target_version','future'),
                       lambda p:p['screenshots'].pop('installation.png'),
                       lambda p:p.__setitem__('private_logs','unreviewed')):
            proof=self.proof(); mutate(proof)
            with self.assertRaises(ConfigError): module.verify(proof,'a'*40)

    def test_source_zip_refuses_traversal_and_symlink_before_extraction(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary).resolve()
            for index,name in enumerate(('../escape','C:/escape','source/link')):
                archive=root/f'{index}.zip'
                with zipfile.ZipFile(archive,'w') as output:
                    item=zipfile.ZipInfo(name)
                    if name=='source/link': item.external_attr=0o120777<<16
                    output.writestr(item,b'synthetic')
                destination=root/f'output-{index}'
                with self.assertRaises(ConfigError): extract_source(archive,destination)
                self.assertFalse(destination.exists())
