"""Media security trial boundaries. No engine, network or application data."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from homelab.config import ConfigError
from security.media_updates import layers, recovery, report, trial, verify


class MediaUpdates(unittest.TestCase):
    def test_recorded_comparison_recounts_only_verified_roles(self):
        path = report.ROOT/'docs/validation/media-dependency-security.json'
        record = json.loads(path.read_bytes())
        self.assertEqual(record['previous_lf_sha256'], report.PREVIOUS)
        self.assertEqual(set(record['profiles']), set(verify.TARGETS))
        self.assertFalse(record['stable_publication_allowed'])
        self.assertFalse(record['automatic_promotion_allowed'])
        for flag in verify.SCOPE:
            self.assertIs(record[flag],False)
        rows = report.baseline()
        self.assertEqual(record['previous_summary'],report.summarize(rows.values()))
        changed = set()
        for name,profile in record['profiles'].items():
            self.assertEqual(profile['targets_cleared'],sorted(verify.TARGETS[name]))
            self.assertEqual(set(profile['images']),verify.KEYS[name])
            checks = verify.CHECKS if name=='immich' else verify.MEDIA_CHECKS
            self.assertCountEqual(profile['checks'],checks)
            for variant,result in profile['comparisons'].items():
                key = tuple(result['role'])
                self.assertEqual(key,report.MEDIA['server' if variant=='candidate-server' else name])
                self.assertNotIn(key,changed)
                changed.add(key)
                self.assertEqual(result['previous_image_id'],rows[key]['image_id'])
                self.assertEqual(result['previous_counts'],rows[key]['severity_counts'])
                self.assertEqual(result['added_high_or_critical'],[])
                counts = profile['scans'][variant]['vulnerability_counts']
                issues = result['remaining_high_or_critical']
                self.assertEqual(len(issues),counts['HIGH']+counts['CRITICAL'])
                rows[key].update(severity_counts=counts,
                                 critical_occurrences=[v for v in issues if v['severity']=='CRITICAL'])
        self.assertEqual(changed,set(report.MEDIA.values()))
        self.assertEqual(record['summary'],report.summarize(rows.values()))

    def test_pins_and_rejection(self):
        self.assertEqual(layers.pins()['anyio']['version'], '4.14.2')
        with self.assertRaises(ConfigError):
            layers.donor(b'invalid')
        with self.assertRaises(ConfigError):
            layers.repack({}, {})
        compile(recovery.ML, 'cpu-smoke', 'exec')

    def test_matching_release(self):
        mapping = recovery.SERVICE_KEYS['immich']
        before = {key:key for key in mapping.values()}
        actual = {'before':before,'after':dict(before,server='new',machine_learning='new-ml')}
        config = {'services':{k:{'image':v,'mem_limit':'1g'} for k,v in mapping.items()}}
        new = recovery.upgrade(config,actual)
        self.assertEqual(new['services']['immich-server']['image'],'new')
        self.assertEqual(config['services']['immich-server']['image'],'server')
        self.assertEqual(new['services']['immich-machine-learning'],{'image':'new-ml','mem_limit':'1g'})
        for key in mapping.values():
            broken = dict(actual['after'])
            broken[key] = before[key] if key in ('server','machine_learning') else 'changed'
            with self.assertRaises(ConfigError):
                recovery.upgrade(config, dict(actual,after=broken))

    def test_no_local_build(self):
        with patch.dict('os.environ', {}, clear=True), patch.object(trial, 'media') as prepare:
            with self.assertRaises(ConfigError):
                trial.trial(None)
            prepare.assert_not_called()

    def test_preserve_previous_accounting(self):
        rows = report.baseline()
        self.assertEqual(len(rows), 40)
        self.assertTrue(set(report.MEDIA.values()) <= set(rows))
        self.assertEqual(report.summarize(rows.values())['critical_occurrences'], 81)
        with self.assertRaises(ConfigError):
            report.report({})

    def test_untrusted_archive(self):
        with TemporaryDirectory() as root:
            file = Path(root)/'bad.zip'
            file.write_bytes(b'wrong data')
            job = 'https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/1/job/2'
            with self.assertRaisesRegex(ConfigError, 'digest mismatch'):
                report.archive('lidarr',(file, 'b'*40, job, 'a'*64))

    def test_wrong_backup_snapshots(self):
        name = 'lidarr'
        old = verify.mt.policy()['components'][name]['after']
        images = {'original':old['image_id'],'candidate':'sha256:'+'9'*64}
        labels = ['original','upgraded','upgraded-restart','recovered-old','candidate-fresh',
                  'recovered-candidate','recovered-restart']
        details = {'versions':{},'runtime':{},'content':{},'snapshots':{}}
        for label in labels:
            previous = label in ('original','recovered-old')
            details['runtime'][label] = dict(image=images['original' if previous else 'candidate'],
                                             dotnet='8.0.27' if previous else '8.0.34')
            details['versions'][label] = {name:old['version']}
            details['content'][label] = {name:dict(api_key_protected=True,profile_id=1)}
        selected = {'before':{name:verify.mt.normalized(old['image'])},
                    'after':{name:verify.mt.normalized(layers.pins()[name]['ref'])}}
        record = dict(images=images,details=details,policy_input=selected)
        with self.assertRaisesRegex(ConfigError,'SQLite'):
            verify.media(name,record)
        details['snapshots'] = {k:dict(sha256=c*64,sqlite_checked=2) for k,c in
                                [('original-backup','1'),('candidate-backup','2')]}
        verify.media(name,record)
        details['content']['recovered-restart'][name]['profile_id'] = 2
        with self.assertRaisesRegex(ConfigError,'content drift'):
            verify.media(name,record)

    def test_repeated_runtime_records(self):
        bom = {'components':[{'name':'Microsoft.'+pack+'.App.Runtime.linux-musl-x64','version':'8.0.34'}
                             for pack,n in [('NETCore',8),('AspNetCore',5)] for _ in range(n)]}
        verify.packages('lidarr','candidate',bom)
        bom['components'][3]['version'] = '8.0.27'
        with self.assertRaises(ConfigError):
            verify.packages('lidarr','candidate',bom)

    def test_high_replacement_is_visible(self):
        def scan(names):
            return {'vulnerabilities':[dict(package=p,id='CVE-2026-12345',severity='HIGH') for p in names]}
        diff = verify.delta(scan(['a','a','b']),scan(['a','c','c']))
        self.assertEqual([(v['package'],v['occurrences']) for v in diff],[('a',1),('b',1)])

    def test_system_trust_bundle_checked_separately(self):
        bom = {'components':[dict(name=k,version=v) for k,v in [
            ('pip','26.3.1'),('certifi','2026.10.19'),('certifi','2026.10.23'),('anyio','4.14.2')]]}
        verify.packages('immich','candidate',bom)
        bom['components'][2]['version'] = '2026.6.17'
        with self.assertRaises(ConfigError):
            verify.packages('immich','candidate',bom)

    def test_vendored_certifi_required(self):
        bom = {'components':[dict(name='certifi',version='2026.10.23')]}
        with self.assertRaises(ConfigError):
            verify.packages('bazarr','candidate',bom)
        bom['components'][0]['properties'] = [
            dict(name='aquasecurity:trivy:FilePath',
                 value='app/bazarr/bin/libs/certifi-2026.10.23.dist-info/METADATA')]
        verify.packages('bazarr','candidate',bom)
