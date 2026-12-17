"""Offline refusal and provenance tests for the two application dependency trials."""
import io
import tarfile
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from homelab.config import ConfigError
from security.node_updates import packages, trial, verify


class NodeUpdates(unittest.TestCase):
    def test_lock_and_licenses(self):
        lock = packages.policy()
        self.assertEqual(set(lock['profiles']), set(verify.TARGETS))
        self.assertEqual(sum(map(len,lock['profiles'].values())), 4)
        self.assertEqual({r['name'] for r in lock['profiles']['affine']}, {'piscina', 'proxy-addr'})
        for profile,rows in lock['profiles'].items():
            for row in rows:
                self.assertEqual(row['before'].split('.')[0],row['version'].split('.')[0])
                self.assertTrue(packages.expected(profile)[row['name']]['licenses'])
                with self.assertRaises(ConfigError):
                    packages.verify(b'tampered',row)

    def test_never_start_on_workstation(self):
        with patch.dict('os.environ', {'RUNNER_ENVIRONMENT':'self-hosted'}, clear=True):
            with self.assertRaises(ConfigError):
                trial.trial(None)

    def test_reject_links_and_escaped_or_embedded_dependencies(self):
        for name,kind in [('package/../bad',tarfile.REGTYPE),('package/link',tarfile.SYMTYPE),
                          ('package/node_modules/bad',tarfile.REGTYPE),('package/hard',tarfile.LNKTYPE)]:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as d:
                stream = io.BytesIO()
                with tarfile.open(fileobj=stream,mode='w:gz') as t:
                    info=tarfile.TarInfo(name)
                    info.type=kind
                    t.addfile(info)
                with patch.object(packages,'verify'), self.assertRaises(ConfigError):
                    packages.extract(stream.getvalue(),{},Path(d)/'package')
                self.assertFalse((Path(d)/'bad').exists())

    def test_wrong_tar_copy_or_stale_version_does_not_pass(self):
        rows=packages.policy()['profiles']['affine']
        rows.append(dict(name='tar',path='/app/node_modules/tar',version='7.5.22'))
        components=[{'name':r['name'],'version':r['version'],'purl':f"pkg:npm/{r['name']}@{r['version']}",
                     'properties':[{'name':'aquasecurity:trivy:FilePath','value':r['path'][1:]+'/package.json'}]}
                    for r in rows]
        verify.verify_packages('affine','candidate',{'components':components})
        with self.assertRaises(ConfigError):
            verify.verify_packages('affine','parent',{'components':components})
        components[-1]['properties'][0]['value']='usr/local/lib/node_modules/npm/node_modules/tar/package.json'
        with self.assertRaises(ConfigError):
            verify.verify_packages('affine','candidate',{'components':components})

    def test_duplicate_recovery_evidence_is_not_complete(self):
        for profile,checks in [('affine',verify.CHECKS),('kuma',verify.REQUIRED_CHECKS)]:
            duplicate = [sorted(checks)[0]]*len(checks)
            with self.assertRaises(ConfigError):
                verify.verify_lifecycle(profile,{'checks':duplicate,'details':{}})

    def test_approval_flags_and_duplicate_scans_refused(self):
        record={'kind':'homelab-node-update-v1','controller_commit':'a'*40,
                'profile':'kuma','platform':'linux/amd64','scanner_version':'0.77.0',
                'lock_sha256':packages.LOCK_SHA256,'images':dict.fromkeys(verify.PHASES,'sha256:'+'b'*64),
                'runtime_smoke':True,'runtime_settings_preserved':True,'os_packages_preserved':True,
                'contexts':dict.fromkeys(verify.PHASES),'scans':dict.fromkeys(verify.PHASES),
                **dict.fromkeys(verify.SCOPE,False)}
        for key in verify.SCOPE:
            with self.assertRaisesRegex(ConfigError,'approval'):
                verify.verify('kuma','a'*40,{**record,key:True},{})
        with self.assertRaisesRegex(ConfigError,'Distinct app outputs'):
            verify.verify('kuma','a'*40,record,dict.fromkeys(verify.PHASES))
