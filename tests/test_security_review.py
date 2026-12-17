"""Scanner errors, secret redaction and finding totals must remain explicit."""
import copy
import json
import tempfile
from pathlib import Path
import unittest
from unittest import mock
from homelab import security_review as module
from homelab.config import ConfigError


def trivy():
    return {'SchemaVersion':2,'Results':[{'Type':'npm','Packages':[{'Name':'example','Version':'1'}],
           'Vulnerabilities':[{'VulnerabilityID':'CVE-2099-0001','Severity':'HIGH','PkgName':'example',
                               'InstalledVersion':'1','FixedVersion':'2','Description':'private upstream text'}],
           'Licenses':[{'Name':'MIT'}]}]}


class SecurityReviewTests(unittest.TestCase):
    def test_secret_material_and_absolute_paths_do_not_escape_reduction(self):
        raw=[{'RuleID':'synthetic','File':'/private/source/config.py','StartLine':2,'Commit':'a'*40,
              'Fingerprint':'opaque fixture','Match':'DO NOT PUBLISH','Secret':'DO NOT PUBLISH'}]
        result=module.reduce_gitleaks(raw,Path('/private/source'))
        self.assertEqual(result['findings'][0]['path'],'config.py')
        self.assertNotIn('DO NOT PUBLISH',str(result))
        self.assertNotIn('opaque fixture',str(result))
        with self.assertRaises(ConfigError): module.reduce_gitleaks(raw)

    def test_vulnerability_counts_include_unfixed_findings_and_no_descriptions(self):
        source=trivy(); source['Results'][0]['Vulnerabilities'][0].pop('FixedVersion')
        result=module.reduce_trivy(source)
        self.assertEqual(result['vulnerability_counts']['HIGH'],1)
        self.assertEqual(result['vulnerabilities'][0]['fixed'],'')
        self.assertNotIn('private upstream text',str(result))
        self.assertFalse(result['license_legal_clearance'])
        module.validate_reduced(result)

    def test_missing_report_or_silent_error_is_refused(self):
        for value in ({},None,{'status':'error','error_class':'arbitrary raw error'}):
            with self.assertRaises((ConfigError,AttributeError)): module.validate_reduced(value or {})
        with self.assertRaises(ConfigError): module.reduce_trivy({})

    def test_totals_and_suppression_flags_cannot_be_forged(self):
        for field,value in [('vulnerability_counts',dict.fromkeys(module.SEVERITIES,0)),('filters_or_suppressions_applied',True)]:
            result=module.reduce_trivy(trivy()); result[field]=value
            with self.assertRaises(ConfigError): module.validate_reduced(result)
        result=module.reduce_trivy(trivy()); result['raw_environment']={'SYNTHETIC':'private'}
        with self.assertRaises(ConfigError): module.validate_reduced(result)

    def test_all_image_shards_and_real_source_are_required(self):
        with mock.patch.object(module,'images',return_value=['example@sha256:'+'a'*64]):
            with self.assertRaises(ConfigError): module.verify([],'a'*40)

    def test_large_realistic_shards_keep_settings_limits_and_strict_json(self):
        from homelab.config import load_json
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            paths=[]
            for index in range(7):
                folder=root/str(index); folder.mkdir()
                path=folder/'security-proof.json'; path.write_text('{}',encoding='utf-8'); paths.append(path)
            (root/'portainer-tls.json').write_text('{}',encoding='utf-8')
            value={'vulnerabilities':[{'id':'CVE-2099-0001','package':'synthetic','installed':'1','fixed':'2'}]*30_000}
            paths[0].write_text(json.dumps(value),encoding='utf-8')
            self.assertGreater(paths[0].stat().st_size,2_000_000)
            with self.assertRaises(ConfigError): load_json(paths[0])
            rows,tls=module.read_proofs(root)
            self.assertEqual(len(rows[0]['vulnerabilities']),30_000)
            for invalid in ('{"same":1,"same":2}','{"bad":NaN}', ' '*10_000_001):
                paths[0].write_text(invalid,encoding='utf-8')
                with self.assertRaises(ConfigError): module.read_proofs(root)
            paths[0].unlink()
            with self.assertRaises(ConfigError): module.read_proofs(root)

    def test_console_summary_retains_blockers_without_dumping_advisory_payloads(self):
        fields=('kind','controller_commit','status','stable_publication_allowed','image_references_expected',
                'image_references_scanned','operational_scan_errors','unreviewed_secret_findings','vulnerability_counts')
        report=dict.fromkeys(fields,False); report.update(status='blocked',images=['large advisory payload'])
        result=module.console_summary(report)
        self.assertEqual(set(result),set(fields))
        self.assertEqual(result['status'],'blocked')
        self.assertNotIn('large advisory payload',json.dumps(result))

    def test_policy_does_not_allow_raw_reports_or_automatic_updates(self):
        value=module.policy()
        self.assertFalse(value['raw_reports_public'])
        self.assertFalse(value['automatic_image_updates'])

    def test_reviewed_documentation_binding_refuses_changed_bytes(self):
        from homelab.config import ROOT
        file='docs/platform-support.md'
        blob=(ROOT/file).read_bytes()
        row={'rule_id':'generic-api-key','path':file,'line':55,'commit':'','fingerprint_sha256':'f'*64}
        scan={'finding_count':1,'secrets_redacted':True,'findings':[row]}
        result=module.classify_secret_findings(scan,{file:blob},'a'*40)
        self.assertEqual(result['reviewed_false_positive_count'],1)
        from homelab import __version__
        archived=copy.deepcopy(scan)
        archived['findings'][0]['path']=f'HomeLab-SelfHosting-{__version__}.zip!HomeLab-SelfHosting-{__version__}/'+file
        self.assertEqual(module.classify_secret_findings(archived,{file:blob},'a'*40)['reviewed_false_positive_count'],1)
        changed=module.classify_secret_findings(scan,{file:blob+b'changed bytes\n'},'a'*40)
        self.assertEqual(changed['unreviewed_finding_count'],1)

    def test_public_registry_signature_review_requires_exact_bytes(self):
        name = 'security/node_updates/lock.json'
        blob = (module.ROOT / name).read_bytes().replace(b'\r\n', b'\n')
        row = dict(path=name, line=8, commit='', rule_id='generic-api-key', fingerprint_sha256='a'*64)
        def review(finding, data=blob):
            scan = dict(findings=[finding], finding_count=1, secrets_redacted=True)
            return module.classify_secret_findings(scan, {name: data}, 'b'*40)
        prefix = f'HomeLab-SelfHosting-{module.__version__}'
        for path in (name, f'{prefix}.zip!{prefix}/' + name):
            result = review(dict(row, path=path))
            self.assertEqual(result['finding_count'], 1)
            self.assertEqual(result['findings'][0]['classification'], 'verified-npm-registry-public-key')
        for change in (dict(path=name + '.old'), dict(line=7), dict(commit='c'*40), dict(rule_id='other')):
            self.assertEqual(review({**row, **change})['unreviewed_finding_count'], 1)
        self.assertEqual(review(row, blob+b' ')['unreviewed_finding_count'], 1)
        historical = dict(row, commit='7fd281cd15e98489a281e6686ac77afdbc10c9ae')
        with mock.patch.object(module.releases, 'git', return_value=blob):
            self.assertEqual(review(historical)['unreviewed_finding_count'], 1)

    def test_generated_checksum_triage_only_accepts_actual_manifest_entries(self):
        import hashlib
        from homelab import __version__,releases
        files={'secret-feature.py':b'public synthetic source'}
        manifest={'kind':'homelab-source-release-manifest','contract':releases.CONTRACT,'version':__version__,
                  'source_commit':'a'*40,'stable_publication_allowed':False,
                  'files':{name:hashlib.sha256(data).hexdigest() for name,data in files.items()}}
        lines=releases.json_bytes(manifest).decode().splitlines()
        line=next(index+1 for index,value in enumerate(lines) if 'secret-feature.py' in value)
        row={'rule_id':'generic-api-key','path':f'HomeLab-SelfHosting-{__version__}.zip!HomeLab-SelfHosting-{__version__}/RELEASE-MANIFEST.json',
             'line':line,'commit':'','fingerprint_sha256':'f'*64}
        scan={'finding_count':1,'secrets_redacted':True,'findings':[row]}
        self.assertEqual(module.classify_secret_findings(scan,files,'a'*40)['reviewed_false_positive_count'],1)
        scan['findings'][0]['path']='ordinary-config.json'
        self.assertEqual(module.classify_secret_findings(scan,files,'a'*40)['unreviewed_finding_count'],1)


if __name__=='__main__': unittest.main()
