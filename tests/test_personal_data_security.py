"""Explicit candidate permissions, database families and safe recovery intake boundaries."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from homelab.config import ConfigError
from security.personal_data import policy, functional, runtime, trial
from security.personal_data import verify as intake
from security.personal_data.browser_overlay import compatible_program


class PersonalDataSecurityTests(unittest.TestCase):
    def test_affine_cold_authentication_waits_for_a_supported_form(self):
        original=(policy.HERE.parents[1]/'modules/affine/browser/validate.mjs').read_text(encoding='utf-8')
        updated=compatible_program('affine',original)
        self.assertNotIn('email.isVisible',updated)
        self.assertIn("await email.waitFor({ state: 'visible', timeout: 60_000 })",updated)
        self.assertIn("await email.fill(EMAIL)",updated)
        self.assertIn("getByTestId('sign-in-button').click()",updated)
        self.assertIn('verifyIndependentSession(browser, workspaceId, docId)',updated)
        self.assertLess(updated.index('await page.waitForURL('), updated.index('await title.fill(TITLE)'))
        self.assertLess(updated.index('await enableCloudWorkspace(page);'), updated.index('await newPage.click();'))
        self.assertIn('workspaceId !== active', updated)
        self.assertIn('query getWorkspaces { workspaces { id } }', updated)
        self.assertIn('await workspace.engine.doc.waitForSynced(', updated)
        self.assertIn('await page.reload(', updated)
        with self.assertRaises(ConfigError):
            compatible_program('affine', original.replace('await newPage.click();', ''))
        with self.assertRaises(ConfigError):compatible_program('affine','unreviewed helper')

    def test_browser_compatibility_keeps_password_login_and_exact_controls(self):
        original=(policy.HERE.parents[1]/'modules/karakeep/browser/validate.mjs').read_text(encoding='utf-8')
        updated=compatible_program('karakeep',original)
        self.assertIn("getByLabel('Password', {exact:true}).fill(credentials.fixture_password)",updated)
        self.assertIn("{name: /^Sign in$/i}",updated)
        self.assertIn("{ name: /^New API key$/i }",updated)
        self.assertIn("{ name: /^(Create|Create API key)$/i }",updated)
        self.assertNotIn("'/signin', {waitUntil: 'domcontentloaded'",updated)
        self.assertIn('await login(page)',updated)
        self.assertIn('await reindex()',updated)
        with self.assertRaises(ConfigError):compatible_program('karakeep','unreviewed browser helper')

    def complete_unchanged_profile(self):
        from homelab.security_review import SEVERITIES
        row=policy.read_policy()['profiles']['vaultwarden']; producer='a'*40
        proof={key:False for key in intake.FALSE_FLAGS}
        proof.update(kind='homelab-personal-data-security',contract='personal-data-security-v1',profile='vaultwarden',
            controller_commit=producer,platform='linux/amd64',status='validated-candidate-with-open-security-gates',
            checks=sorted(functional.CHECKS),policy_input=row,contexts={},scans={},image_inputs={},
            effective_references={'before':row['before'],'after':row['after']},changed_published_roles=[],changed_actual_roles=[],
            unchanged_image_revalidation=True,frozen_database_files_sha256={key:{'metadata.json':'b'*64} for key in ('db','java-db')},
            details={'versions':row['versions'],'content_sha256':'c'*64,'original_backup_manifest_sha256':'d'*64,
                'version_observations':[{'phase':phase,'installation':label,'application':'1.37.5','database':None}
                    for phase,label in (('before','source'),('after','source'),('before','old-recovered'),('after','fresh-candidate'),('after','candidate-recovered'))]})
        sboms={}
        for phase in ('before','after'):
            key=phase+'-app';image='sha256:'+'e'*64;reference=row[phase]['app'];context={'sha256':policy.image_digest(reference)[7:]}
            proof['contexts'][key]=context
            proof['image_inputs'][key]={'kind':'official-runtime-image','reference':reference,'image_id':image}
            proof['scans'][key]={'built_image_id':image,'context_sha256':context['sha256'],'status':'scanned',
                'vulnerability_counts':{severity:0 for severity in SEVERITIES},'vulnerabilities':[],'package_count':1,
                'license_occurrences':{'MIT':1},'license_legal_clearance':False,'filters_or_suppressions_applied':False,
                'canonical_report_sha256':'f'*64}
            sboms[key]={'kind':'homelab-custom-image-sbom','controller_commit':producer,'module':'vaultwarden',
                'variant':key,'built_image_id':image,'context_sha256':context['sha256'],'production_data_used':False,
                'legal_clearance':False,'sbom':{'bomFormat':'CycloneDX','components':[{'name':'synthetic-package'}]}}
        return proof,sboms,producer

    def test_actual_profile_intake_refuses_missing_recovery_mixed_sources_and_fake_upgrades(self):
        proof,sboms,producer=self.complete_unchanged_profile()
        result=intake.verify(proof,sboms,'vaultwarden',producer)
        self.assertTrue(result['unchanged_image_revalidation'])
        self.assertEqual(result['checks_passed'],18)
        for field,value in (('checks',proof['checks'][:-1]),('unchanged_image_revalidation',False),('stable_production_approval',True)):
            altered=copy.deepcopy(proof);altered[field]=value
            with self.subTest(field=field),self.assertRaises(ConfigError):intake.verify(altered,sboms,'vaultwarden',producer)
        altered=copy.deepcopy(sboms);altered['after-app']['controller_commit']='f'*40
        with self.assertRaises(ConfigError):intake.verify(proof,altered,'vaultwarden',producer)

    def test_diagnostic_or_failed_profile_never_substitutes_for_security_acceptance(self):
        for kind in ('homelab-personal-data-baseline-diagnostic','homelab-personal-data-functional-diagnostic','homelab-personal-data-security-failure'):
            with self.assertRaises(ConfigError):intake.verify({'kind':kind},{},'vaultwarden','a'*40)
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

    def test_package_handoff_only_changes_the_selected_application_image(self):
        for name in ('immich', 'affine'):
            with self.subTest(profile=name):
                reviewed = policy.read_policy()['profiles'][name]
                selected = policy.package_profile(name, reviewed)
                self.assertEqual(selected['before'], selected['after'])
                patched_role = policy.TARGET_PATCHES[name]['role']
                services = functional.SERVICE_KEYS[name]
                original = {'services': {service: {'image': selected['before'][role]}
                                         for service, role in services.items()}}
                effective = {**selected['after'], patched_role: 'sha256:'+'c'*64}
                updated = functional.candidate_spec(name, original, selected['after'], effective, package_only=True)
                self.assertEqual({service: spec['image'] for service, spec in updated['services'].items()},
                                 {service: effective[role] for service, role in services.items()})
                effective['database'] = 'sha256:'+'d'*64
                with self.assertRaises(ConfigError):
                    functional.candidate_spec(name, original, selected['after'], effective, package_only=True)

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
