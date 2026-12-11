"""Explicit candidate permissions, database families and safe recovery intake boundaries."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from homelab.config import ConfigError
from security.personal_data import policy, functional, runtime, trial


class PersonalDataSecurityTests(unittest.TestCase):
    def test_postgres_json_metadata_preserves_family_and_extension_boundaries(self):
        value={'version':'14.20 (Debian build)','extensions':{'vector':'0.8.0','vchord':'0.4.3'}}
        self.assertEqual(functional.postgres_observation(json.dumps(value),'14'),value)
        for changed in ({**value,'version':'15.1'}, {**value,'version':'140.1'},
                        {**value,'extensions':{'vector':None}}, {'version':'14.20'}):
            with self.assertRaises(ConfigError):functional.postgres_observation(json.dumps(changed),'14')

    def test_pinned_same_publisher_profiles_preserve_module_defaults(self):
        record=policy.read_policy()
        self.assertEqual(set(record['profiles']),set(policy.DIRECTORIES))
        self.assertFalse(record['production_changes_allowed'])
        self.assertEqual(policy.changed_roles(record['profiles']['vaultwarden']),[])
        self.assertIn('database',policy.changed_roles(record['profiles']['affine']))

    def test_publisher_and_database_family_substitution_are_refused(self):
        for mutation in ('publisher','database'):
            with tempfile.TemporaryDirectory() as temporary:
                root=Path(temporary);record=copy.deepcopy(policy.read_policy())
                if mutation=='publisher':record['profiles']['immich']['after']['server']='unreviewed.example/immich@sha256:'+'a'*64
                else:record['profiles']['affine']['database_family']='17'
                (root/'policy.json').write_text(json.dumps(record),encoding='utf-8')
                with mock.patch.object(policy,'HERE',root),self.assertRaises(ConfigError):policy.read_policy()

    def test_nextcloud_cron_and_app_use_the_actual_custom_output(self):
        refs=policy.read_policy()['profiles']['nextcloud']['after']
        original={'services':{role:{'image':refs[key]} for role,key in functional.SERVICE_KEYS['nextcloud'].items()}}
        selected=functional.candidate_spec('nextcloud',original,refs,{'app':'sha256:'+'b'*64})
        self.assertEqual(selected['services']['app']['image'],selected['services']['cron']['image'])
        self.assertEqual(original['services']['app']['image'],refs['app'])
        with self.assertRaises(ConfigError):functional.candidate_spec('nextcloud',original,refs,{'app':'unreviewed:latest'})

    def test_only_exact_derived_search_mount_is_normalized(self):
        reference={'mount':{'Source':'/owned/search'},'binds':['/owned/search:/meili_data:rw'],
                   'other':'/owned/search-private','authority':'/owned/data'}
        result=functional.derived_reference(reference,'/owned/search','/owned/new-index')
        self.assertEqual(result['mount']['Source'],'/owned/new-index')
        self.assertEqual(result['binds'],['/owned/new-index:/meili_data:rw'])
        self.assertEqual(result['other'],reference['other']);self.assertEqual(result['authority'],reference['authority'])

    def test_custom_database_outputs_are_explicit_and_never_substituted_for_app_roles(self):
        record=policy.read_policy()['profiles']['immich']
        original={'services':{role:{'image':record['before'][key]} for role,key in functional.SERVICE_KEYS['immich'].items()}}
        effective={**record['after'],'database':'sha256:'+'c'*64}
        result=functional.candidate_spec('immich',original,record['after'],effective)
        self.assertEqual(result['services']['database']['image'],effective['database'])
        effective['server']='sha256:'+'d'*64
        with self.assertRaises(ConfigError):functional.candidate_spec('immich',original,record['after'],effective)

    def test_helper_archive_or_toolchain_publisher_drift_is_refused(self):
        for field,value in (('source_archive','https://unreviewed.example/source.tar.gz'),
                            ('builder','unreviewed.example/go@sha256:'+'f'*64)):
            with tempfile.TemporaryDirectory() as temporary:
                root=Path(temporary);record=copy.deepcopy(policy.read_policy());record['gosu'][field]=value
                (root/'policy.json').write_text(json.dumps(record),encoding='utf-8')
                with mock.patch.object(policy,'HERE',root),self.assertRaises(ConfigError):policy.read_policy()

    def test_foreign_project_is_rejected_before_any_docker_command(self):
        with tempfile.TemporaryDirectory() as temporary:
            checked=object.__new__(runtime.Runtime);checked.work=Path(temporary);checked.profile='affine';checked.composes=[];checked.projects=set()
            with self.assertRaises(ConfigError):checked.register(Path(temporary).parent/'production.json','production')
            with self.assertRaises(ConfigError):checked.down((Path(temporary)/'owned.json','hl-affine-unowned'))

    def test_dynamic_private_exception_details_are_never_published(self):
        self.assertEqual(trial.safe_reason(RuntimeError('private-diagnostic-token-value')),'detail-withheld')
        self.assertEqual(trial.safe_reason(ConfigError('Candidate publisher substitution refused')),'Candidate publisher substitution refused')


if __name__=='__main__':unittest.main()
