"""Scanner errors, secret redaction and finding totals must remain explicit."""
import copy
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

    def test_all_image_shards_and_real_source_are_required(self):
        with mock.patch.object(module,'images',return_value=['example@sha256:'+'a'*64]):
            with self.assertRaises(ConfigError): module.verify([],'a'*40)

    def test_policy_does_not_allow_raw_reports_or_automatic_updates(self):
        value=module.policy()
        self.assertFalse(value['raw_reports_public'])
        self.assertFalse(value['automatic_image_updates'])


if __name__=='__main__': unittest.main()
