"""Reduced scanner evidence; unavailable scans and findings cannot become clearance."""
from __future__ import annotations
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from .config import ROOT, load_json, need
from .releases import inventory, source_files

CONTRACT = 'release-security-review-v1'
SEVERITIES = ('UNKNOWN','LOW','MEDIUM','HIGH','CRITICAL')


def policy():
    value = load_json(ROOT/'modules/releases/security-tools.json')
    need(value['contract'] == CONTRACT and value['image_platform'] == 'linux/amd64'
         and value['image_shards'] == 6 and value['raw_reports_public'] is False
         and value['automatic_image_updates'] is False, 'Security review scope changed')
    expected = {
        'gitleaks': ('8.30.1','gitleaks/gitleaks','551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb'),
        'trivy': ('0.77.0','aquasecurity/trivy','c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6'),
    }
    for name, (version, repository, digest) in expected.items():
        entry=value[name]
        need(entry['version']==version and entry['repository']==repository and entry['sha256']==digest
             and re.fullmatch('[a-f0-9]{64}',entry['checksums_sha256']), 'Review changed scanner binaries explicitly')
    return value


def images():
    _, files, _ = source_files()
    return [row['reference'] for row in inventory(files)['digest_references']]


def text(value, limit=512):
    need(isinstance(value,str) and len(value)<=limit and not any(ord(c)<32 for c in value), 'Unexpected scanner identifier')
    return value


def reduce_gitleaks(rows, root=None):
    need(isinstance(rows,list), 'Gitleaks report missing')
    result=[]
    for row in rows:
        # Neither Match, Secret, source snippets nor raw fingerprints are public.
        path=row['File'].replace('\\','/')
        prefix=str(root).replace('\\','/').rstrip('/')+'/' if root is not None else ''
        if prefix and path.startswith(prefix): path=path[len(prefix):]
        need(not path.startswith('/') and not re.match(r'^[A-Za-z]:',path),'Absolute scanner paths must remain private')
        result.append({'rule_id':text(row['RuleID']), 'path':text(path),
                       'line':int(row['StartLine']), 'commit':text(row.get('Commit','')),
                       'fingerprint_sha256':hashlib.sha256(row['Fingerprint'].encode()).hexdigest()})
    return {'findings':result,'finding_count':len(result),'secrets_redacted':True}


def reduce_trivy(report):
    need(isinstance(report,dict) and type(report.get('SchemaVersion')) is int
         and isinstance(report.get('Results',[]),list), 'Trivy report missing')
    severities=Counter(); licenses=Counter(); vulnerabilities=[]; packages=set()
    for result in report.get('Results',[]):
        for package in result.get('Packages',[]) or []:
            packages.add((result.get('Type',''),package.get('Name',''),package.get('Version','')))
        for row in result.get('Vulnerabilities',[]) or []:
            severity=row.get('Severity','UNKNOWN')
            need(severity in SEVERITIES,'Unexpected vulnerability severity')
            severities[severity]+=1
            vulnerabilities.append({'id':text(row['VulnerabilityID']), 'severity':severity,
                                    'package':text(row['PkgName']), 'installed':text(row['InstalledVersion']),
                                    'fixed':text(row.get('FixedVersion',''))})
        for row in result.get('Licenses',[]) or []:
            licenses[text(row.get('Name','UNKNOWN'))]+=1
    return {'status':'scanned','vulnerability_counts':{name:severities[name] for name in SEVERITIES},
            'vulnerabilities':vulnerabilities,'package_count':len(packages),
            'license_occurrences':dict(sorted(licenses.items())), 'license_legal_clearance':False,
            'raw_report_sha256':hashlib.sha256(json.dumps(report,sort_keys=True).encode()).hexdigest(),
            'filters_or_suppressions_applied':False}


def validate_reduced(row):
    need(row.get('status') in ('scanned','error'), 'Missing scan status')
    if row['status']=='error':
        need(set(row)<= {'image','status','error_class'} and row.get('error_class') in
             ('scanner-failed','scanner-timeout','report-invalid','insufficient-scratch-space'), 'Unreviewed failure payload')
        return
    need(row.get('filters_or_suppressions_applied') is False and row.get('license_legal_clearance') is False,
         'Suppressions or legal clearance require explicit review')
    need(type(row.get('package_count')) is int and row['package_count']>=0
         and isinstance(row.get('vulnerabilities'),list) and isinstance(row.get('license_occurrences'),dict), 'Incomplete scanner reduction')
    counts=Counter()
    for vulnerability in row['vulnerabilities']:
        need(vulnerability.get('severity') in SEVERITIES,'Invalid vulnerability')
        for key in ('id','package','installed','fixed'): text(vulnerability[key])
        counts[vulnerability['severity']]+=1
    need(row['vulnerability_counts']=={name:counts[name] for name in SEVERITIES},'Vulnerability totals do not match evidence')


def verify(reports, controller_sha):
    specification=policy()
    need(re.fullmatch('[a-f0-9]{40}',controller_sha),'Exact security controller required')
    expected=images(); found={}; source=None; shard_ids=set()
    tool_hash=hashlib.sha256((ROOT/'modules/releases/security-tools.json').read_bytes()).hexdigest()
    for report in reports:
        need(report.get('contract')==CONTRACT and report.get('controller_commit')==controller_sha
             and report.get('tool_policy_sha256')==tool_hash and report.get('services_changed') is False,
             'Mixed scanner source, tools or service mutations')
        if report.get('kind')=='homelab-source-security-proof':
            need(source is None and report.get('full_history') is True and report.get('raw_reports_public') is False,
                 'Require one full-history source report')
            need(set(report['secret_scans'])=={'git-history','source-tree','release-kit'},'Missing secret scan surface')
            for row in report['secret_scans'].values():
                need(row.get('secrets_redacted') is True and row['finding_count']==len(row['findings']), 'Secret reduction incomplete')
                for finding in row['findings']:
                    need(set(finding)=={'rule_id','path','line','commit','fingerprint_sha256'}, 'Raw secret material is forbidden')
            validate_reduced(report['dependencies']); source=report
        elif report.get('kind')=='homelab-image-security-proof':
            shard=report['shard']
            need(type(shard) is int and 0<=shard<6 and shard not in shard_ids,'Duplicate or invalid image shard')
            shard_ids.add(shard)
            need(report['platform']==specification['image_platform'],'Unreviewed image architecture')
            need([row['image'] for row in report['images']]==expected[shard::6], 'Shard image coverage mismatch')
            for row in report['images']:
                need(row['image'] not in found,'Duplicate image observation')
                validate_reduced(row); found[row['image']]=row
        else: need(False,'Unknown security proof')
    need(source is not None and shard_ids==set(range(6)) and set(found)==set(expected),'Security coverage incomplete')
    secret_count=sum(row['finding_count'] for row in source['secret_scans'].values())
    counts=Counter(); errors=0
    for row in [source['dependencies'],*found.values()]:
        if row['status']=='error': errors+=1
        else: counts.update(row['vulnerability_counts'])
    return {'kind':'homelab-release-security-review','contract':CONTRACT,'controller_commit':controller_sha,
            'tool_policy_sha256':tool_hash,'scanner_versions':{name:specification[name]['version'] for name in ('gitleaks','trivy')},
            'secret_findings':secret_count,'full_history_and_release_secret_scan_passed':secret_count==0,
            'image_references_expected':len(expected),'image_references_scanned':sum(row['status']=='scanned' for row in found.values()),
            'operational_scan_errors':errors,'vulnerability_counts':{name:counts[name] for name in SEVERITIES},
            'images':list(found.values()),'source_dependencies':source['dependencies'],
            'secret_scans':source['secret_scans'],'status':'blocked','stable_publication_allowed':False,
            'licenses_legally_cleared':False,'custom_builds_scanned':False,'non_amd64_images_scanned':False,
            'services_changed':False,'phase10_complete':False,'raw_reports_public':False}
