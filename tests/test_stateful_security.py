"""A security upgrade fixture cannot smuggle wider permissions into the handoff."""
import copy
import unittest
from homelab.config import ConfigError
from homelab import security_upgrades
from homelab.config import ROOT, load_json
from tools.stateful_security_trial import handoff, static_container, compose_literal


class StatefulSecurityTests(unittest.TestCase):
    def test_compose_literal_dollar_is_compared_without_environment_expansion(self):
        self.assertEqual(compose_literal(['sh','-c','echo $$TOKEN $UNEXPANDED']),['sh','-c','echo $TOKEN $UNEXPANDED'])
    def test_evidence_refuses_missing_checks_wrong_source_image_and_overclaim(self):
        policy=load_json(ROOT/'modules/releases/security-upgrades.json')
        item=policy['modules']['kuma'];sha='a'*40
        proof={'kind':'homelab-stateful-security-upgrade','contract':security_upgrades.CONTRACT,
               'controller_commit':sha,'module':'kuma','status':'passed','platform':'linux/amd64',
               'candidate_version':item['version'],'before_images':item['before_services'],
               'after_images':item['services'],'baseline_source_sha256':policy['baseline']['sha256'],
               'backup_manifest_sha256':'b'*64,'checks':sorted(security_upgrades.CHECKS),
               'observed_application_versions':{'before':item['before_version'],'after':item['version'].split('-')[0],
                                                'recovered':item['before_version']},
               **{key:False for key in security_upgrades.REFUSALS}}
        self.assertEqual(security_upgrades.verify(proof,sha)['checks_passed'],13)
        changes=[{'checks':proof['checks'][:-1]},{'controller_commit':'c'*40},
                 {'kind':'homelab-application-install-probe'},
                 {'after_images':item['before_services']},{'credentials_published':True},
                 {'observed_application_versions':{**proof['observed_application_versions'],'recovered':'99.0.0'}}]
        for change in changes:
            with self.subTest(change=list(change)),self.assertRaises(ConfigError):
                security_upgrades.verify({**proof,**change},sha)

    def test_only_same_publisher_exact_image_changes(self):
        image='example/app@sha256:'+'a'*64
        original={'services':{'app':{'image':image,'read_only':True,'cap_drop':['ALL']}},
                  'networks':{'default':{'internal':True}}}
        saved=copy.deepcopy(original)
        upgraded=handoff(original,{'app':'example/app@sha256:'+'b'*64})
        self.assertEqual(original,saved)
        upgraded['services']['app']['image']=image
        self.assertEqual(upgraded,original)
        for replacements in ({'alien':image},{'app':'example/app:latest'},
                             {'app':'other/app@sha256:'+'c'*64},{}):
            with self.subTest(replacements=replacements),self.assertRaises(ConfigError):
                handoff(original,replacements)

    def test_runtime_permissions_and_mounts_are_not_dropped(self):
        row={'HostConfig':{'Privileged':False,'Memory':123,'PortBindings':{'80/tcp':[]}},
             'Mounts':[{'Type':'bind','Source':'/fixture/data','Destination':'/data','RW':True}],
             'NetworkSettings':{'Networks':{'private':{}}}}
        expected=static_container(row)
        for mutate in (lambda r:r['HostConfig'].update(Privileged=True),
                       lambda r:r['HostConfig'].update(Memory=999),
                       lambda r:r['Mounts'][0].update(Source='/production'),
                       lambda r:r['NetworkSettings']['Networks'].update(public={} )):
            actual=copy.deepcopy(row);mutate(actual)
            self.assertNotEqual(expected,static_container(actual))

    def test_binding_order_is_irrelevant_but_binding_options_are_not(self):
        row={'HostConfig':{'Binds':['b:/b:rw','a:/a:ro'],
                          'Mounts':[{'Type':'bind','Source':'/a','Target':'/a','ReadOnly':True},
                                    {'Type':'volume','Source':'b','Target':'/b'}]},
             'Mounts':[],'NetworkSettings':{'Networks':{}}}
        reordered=copy.deepcopy(row)
        reordered['HostConfig']['Binds'].reverse();reordered['HostConfig']['Mounts'].reverse()
        self.assertEqual(static_container(row),static_container(reordered))
        reordered['HostConfig']['Mounts'][1]['ReadOnly']=False
        self.assertNotEqual(static_container(row),static_container(reordered))
