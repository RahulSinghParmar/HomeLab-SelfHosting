"""Negative checks for the isolated image update evidence."""
from copy import deepcopy
import io
from pathlib import Path
import tempfile
import unittest
import zipfile

from homelab.config import ConfigError
from security.trixie_updates import build, report, verify


class TrialVerification(unittest.TestCase):
    def test_django_and_headers_are_independent(self):
        def scan(name, cve, severity='CRITICAL'):
            return dict(package=name,id=cve,severity=severity)
        critical = scan('Django','CVE-2026-132092')
        high = scan('Django','CVE-2026-124827','HIGH')
        kernel = scan('linux-libc-dev','CVE-2026-145924')
        other = scan('linux-libc-dev','CVE-2026-143060')
        def check(name,original,updated):
            return verify.verify_targets(name, dict(before=dict(vulnerabilities=original),
                                                     after=dict(vulnerabilities=updated)))
        self.assertEqual(len(check('paperless',[critical,high],[])),2)
        self.assertEqual(len(check('firefly',[kernel,other],[other])),1)
        for old,new in [([critical],[]),([critical,high],[critical]),([critical,high],[high]),
                        ([critical,high],[other]),([critical,high,other],[other,other])]:
            with self.assertRaises(ConfigError):
                check('paperless',old,new)
        with self.assertRaises(ConfigError):
            check('code-server',[other],[])

    def test_no_missing_restore_or_substituted_document(self):
        results = [dict(label=label,phase=phase,django='5.2.19' if phase=='before' else '5.2.20',
                        pending=0,hits=1,inventory_sha256=('a' if index<5 else 'b')*64)
                   for index,(label,phase) in enumerate(zip(verify.LABELS,verify.SEQUENCE))]
        verify.verify_documents(results,'a'*64)
        with self.assertRaises(ConfigError):
            verify.verify_documents(results[:-1],'a'*64)
        for index,key,value in [(2,'hits',0),(3,'inventory_sha256','b'*64),(1,'django','5.2.19'),
                                 (1,'pending',1),(6,'inventory_sha256','a'*64),(4,'phase','after')]:
            bad = deepcopy(results)
            bad[index][key] = value
            with self.subTest(item=key), self.assertRaises(ConfigError):
                verify.verify_documents(bad,'a'*64)

    def test_context_does_not_allow_another_package_or_parent(self):
        rows = verify.history_rows()
        old = 'sha256:'+'a'*64
        new = 'sha256:'+'b'*64
        row = rows[build.ROLES['firefly']]
        context = build.definition('firefly',old,'www-data')[1]
        proof = dict(images=dict(before=old,after=new),
                     contexts=dict(before=dict(sha256=row['context_sha256']),after=context),
                     package_changes={build.HEADER:build.VERSIONS})
        verify.verify_context('firefly',proof,row)
        for group, key, value in [('images','after',old),('images','before','sha256:'+'c'*64),
                                  ('package_changes','openssl',['a','b'])]:
            bad = deepcopy(proof)
            bad[group][key] = value
            with self.assertRaises(ConfigError):
                verify.verify_context('firefly',bad,row)

    def test_wrong_zip_or_extra_member(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream,'w') as z:
            for name in report.FILES | {'other.json'}:
                z.writestr(name,b'{}')
        data = stream.getvalue()
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'trial.zip'
            path.write_bytes(data)
            for digest in ('0'*64,build.sha(data)):
                with self.assertRaises(ConfigError):
                    report.read(path,dict(archive=digest,size=len(data)))
