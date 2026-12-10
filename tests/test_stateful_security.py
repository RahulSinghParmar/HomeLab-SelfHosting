"""A security upgrade fixture cannot smuggle wider permissions into the handoff."""
import copy
import unittest
from homelab.config import ConfigError
from tools.stateful_security_trial import handoff, static_container


class StatefulSecurityTests(unittest.TestCase):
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
