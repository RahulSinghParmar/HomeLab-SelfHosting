"""Reduced scanner evidence; unavailable scans and findings cannot become clearance."""
from __future__ import annotations
from collections import Counter
import base64
import hashlib
import json
from pathlib import Path
import re

from .config import ROOT, load_json, need
from . import __version__
from . import releases
from .releases import inventory, source_files

CONTRACT = 'release-security-review-v1'
SEVERITIES = ('UNKNOWN','LOW','MEDIUM','HIGH','CRITICAL')


def read_proofs(root):
    paths=sorted(root.rglob('security-proof.json'))
    tls=list(root.rglob('portainer-tls.json'))
    need(len(paths)==7 and len(tls)==1,'Select seven bounded scanner proofs and one scoped TLS proof')
    # Real image shards exceed the ordinary 2 MB settings ceiling. Keep the
    # exception local to scanner evidence, retaining strict JSON parsing.
    return [load_json(path,max_bytes=10_000_000) for path in paths],load_json(tls[0])


def console_summary(report):
    return {name:report[name] for name in ('kind','controller_commit','status','stable_publication_allowed',
            'image_references_expected','image_references_scanned','operational_scan_errors',
            'unreviewed_secret_findings','vulnerability_counts')}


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
            'canonical_report_sha256':hashlib.sha256(json.dumps(report,sort_keys=True).encode()).hexdigest(),
            'filters_or_suppressions_applied':False}


def reviewed_registry_signature(item, path, files):
    """Recognize one public P-256 SPKI verified against the npm registry on 2026-12-18."""
    reviewed = {
        '': '35b69a6d2ad7e5361dee8df5da08a6ad6f1ca972ee6607df2c0e3f9197facbac',
        '7fd281cd15e98489a281e6686ac77afdbc10c9ae':
            '513b0b1189cac3b75a17511371117e544ede52180e7077da2a9653feb00a4612',
    }
    commit = item['commit']
    if (item['rule_id'] != 'generic-api-key' or path != 'security/node_updates/lock.json'
            or item['line'] != 8 or commit not in reviewed):
        return ''
    blob = releases.git(ROOT, 'show', commit + ':' + path) if commit else files.get(path, b'')
    if hashlib.sha256(blob).hexdigest() != reviewed[commit]:
        return ''
    line = hashlib.sha256(blob.splitlines()[7]).hexdigest()
    if line != '13081043eb3c0384e7f58d0f2d118df18383dff37f076b199e3dc80340740cc1':
        return ''
    public_der = base64.b64decode(json.loads(blob)['key']['key'], validate=True)
    if hashlib.sha256(public_der).hexdigest() != 'fb190a462123443500cbcdb6519623e7179e9f38d84ad4e9362b72d2b68b62c1':
        return ''
    return line


def classify_secret_findings(scan, files, controller_sha):
    """Retain every observation; recognize only exact reviewed text/computed hashes."""
    rules=load_json(ROOT/'modules/releases/scanner-triage.json')
    need(rules['contract']==CONTRACT,'Triage policy mismatch')
    manifest={'kind':'homelab-source-release-manifest','contract':releases.CONTRACT,'version':__version__,
              'source_commit':controller_sha,'stable_publication_allowed':False,
              'files':{name:hashlib.sha256(payload).hexdigest() for name,payload in sorted(files.items())}}
    payload=releases.json_bytes(manifest); lines=payload.splitlines()
    archive_path=f'HomeLab-SelfHosting-{__version__}.zip!HomeLab-SelfHosting-{__version__}/RELEASE-MANIFEST.json'
    archive_prefix=f'HomeLab-SelfHosting-{__version__}.zip!HomeLab-SelfHosting-{__version__}/'
    output=[]
    for source in scan['findings']:
        item={key:source[key] for key in ('rule_id','path','line','commit','fingerprint_sha256')}
        classification='unreviewed'; binding=''
        if item['rule_id']=='generic-api-key':
            document_path=(item['path'][len(archive_prefix):] if item['commit']=='' and item['path'].startswith(archive_prefix) else item['path'])
            reviewed = reviewed_registry_signature(item, document_path, files)
            if reviewed:
                classification = 'verified-npm-registry-public-key'
                binding = reviewed
            for rule in rules['documentation']:
                if (document_path,item['commit'],item['line'])!=(rule['path'],rule['commit'],rule['line']): continue
                blob=(releases.git(ROOT,'show',item['commit']+':'+document_path) if item['commit'] else files.get(document_path,b''))
                contents=blob.splitlines()
                if (hashlib.sha256(blob).hexdigest()==rule['blob_sha256'] and 0<item['line']<=len(contents)
                    and hashlib.sha256(contents[item['line']-1]).hexdigest()==rule['line_sha256']):
                    classification='reviewed-documentation'; binding=rule['line_sha256']
            if item['path']==archive_path and item['commit']=='' and 0<item['line']<=len(lines):
                line=lines[item['line']-1].decode()
                match=re.fullmatch(r'\s*"([^"]+)": "([a-f0-9]{64})",?\s*',line)
                if match and manifest['files'].get(match[1])==match[2]:
                    classification='verified-generated-file-checksum'; binding=hashlib.sha256(payload).hexdigest()
        output.append({**item,'classification':classification,'review_binding_sha256':binding})
    return {**scan,'findings':output,'reviewed_false_positive_count':sum(row['classification']!='unreviewed' for row in output),
            'unreviewed_finding_count':sum(row['classification']=='unreviewed' for row in output)}


def validate_reduced(row):
    need(row.get('status') in ('scanned','error'), 'Missing scan status')
    if row['status']=='error':
        need(set(row)<= {'image','status','error_class'} and row.get('error_class') in
             ('scanner-failed','scanner-timeout','report-invalid','insufficient-scratch-space'), 'Unreviewed failure payload')
        return
    need(set(row)<= {'image','status','vulnerability_counts','vulnerabilities','package_count','license_occurrences',
                     'license_legal_clearance','canonical_report_sha256','filters_or_suppressions_applied','database',
                     'lockfiles_expected','lockfiles_observed'}, 'Unreviewed raw scanner fields are forbidden')
    need(row.get('filters_or_suppressions_applied') is False and row.get('license_legal_clearance') is False,
         'Suppressions or legal clearance require explicit review')
    need(type(row.get('package_count')) is int and row['package_count']>=0
         and isinstance(row.get('vulnerabilities'),list) and isinstance(row.get('license_occurrences'),dict), 'Incomplete scanner reduction')
    counts=Counter()
    for vulnerability in row['vulnerabilities']:
        need(set(vulnerability)=={'id','severity','package','installed','fixed'},'Raw vulnerability fields are forbidden')
        need(vulnerability.get('severity') in SEVERITIES,'Invalid vulnerability')
        for key in ('id','package','installed','fixed'): text(vulnerability[key])
        counts[vulnerability['severity']]+=1
    need(row['vulnerability_counts']=={name:counts[name] for name in SEVERITIES},'Vulnerability totals do not match evidence')
    for identifier,count in row['license_occurrences'].items():
        text(identifier)
        need(type(count) is int and count>=0,'Invalid license count')
    need(isinstance(row.get('canonical_report_sha256'),str) and re.fullmatch('[a-f0-9]{64}',row['canonical_report_sha256']), 'Raw report digest missing')


def verify(reports, controller_sha, tls_proof=None):
    specification=policy()
    need(re.fullmatch('[a-f0-9]{40}',controller_sha),'Exact security controller required')
    need(isinstance(reports,list) and len(reports)==7,'All seven scanner source/shard reports required')
    need(isinstance(tls_proof,dict) and tls_proof.get('kind')=='homelab-portainer-pinned-tls-proof'
         and set(tls_proof)=={'kind','controller_commit','certificate_from_owned_container','chain_verification_required',
                              'wrong_peer_pin_refused','authenticated_nested_control_passed','host_engine_access',
                              'production_data_used','public_access_tested'}
         and tls_proof.get('controller_commit')==controller_sha
         and all(tls_proof.get(name) is True for name in ('certificate_from_owned_container','chain_verification_required',
                                                        'wrong_peer_pin_refused','authenticated_nested_control_passed'))
         and all(tls_proof.get(name) is False for name in ('host_engine_access','production_data_used','public_access_tested')),
         'Actual scoped Portainer TLS evidence is required')
    current,files,_=source_files()
    need(current==controller_sha,'Review must bind the current exact source')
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
                    need(set(finding)=={'rule_id','path','line','commit','fingerprint_sha256','classification','review_binding_sha256'}, 'Raw secret material is forbidden')
                    for name in ('rule_id','path','commit','fingerprint_sha256'): text(finding[name])
                    need(type(finding['line']) is int and finding['line']>0 and not finding['path'].startswith('/')
                         and re.fullmatch('[a-f0-9]{64}',finding['fingerprint_sha256'])
                         and (finding['commit']=='' or re.fullmatch('[a-f0-9]{40}',finding['commit'])), 'Invalid secret observation identifiers')
                need(row==classify_secret_findings(row,files,controller_sha),'Secret triage is not bound to reviewed source bytes')
            validate_reduced(report['dependencies']); source=report
            if source['dependencies']['status']=='scanned':
                expected_locks=[row['source'] for row in inventory(files)['package_locks']]
                need(source['dependencies'].get('lockfiles_expected')==expected_locks
                     and isinstance(source['dependencies'].get('lockfiles_observed'),list)
                     and set(source['dependencies']['lockfiles_observed'])<=set(expected_locks), 'Source lockfile coverage missing')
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
    unreviewed=sum(row['unreviewed_finding_count'] for row in source['secret_scans'].values())
    counts=Counter(); errors=0
    for row in [source['dependencies'],*found.values()]:
        if row['status']=='error': errors+=1
        else: counts.update(row['vulnerability_counts'])
    observed=[item for row in [source['dependencies'],*found.values()] if row['status']=='scanned' for item in row['vulnerabilities']]
    usage={item['reference']:item['usage'] for item in inventory(files)['digest_references']}
    scoped={}
    for scope in ('module-or-build','recovery-or-candidate-only'):
        selected=[row for image,row in found.items() if usage[image]==scope]
        totals=Counter()
        for row in selected:
            if row['status']=='scanned':totals.update(row['vulnerability_counts'])
        scoped[scope]={'image_references':len(selected),'operational_scan_errors':sum(row['status']=='error' for row in selected),
                       'vulnerability_counts':{name:totals[name] for name in SEVERITIES}}
    return {'kind':'homelab-release-security-review','contract':CONTRACT,'controller_commit':controller_sha,
            'tool_policy_sha256':tool_hash,'scanner_versions':{name:specification[name]['version'] for name in ('gitleaks','trivy')},
            'secret_findings':secret_count,'reviewed_false_positive_count':secret_count-unreviewed,
            'unreviewed_secret_findings':unreviewed,'full_history_and_release_secret_scan_passed':unreviewed==0,
            'image_references_expected':len(expected),'image_references_scanned':sum(row['status']=='scanned' for row in found.values()),
            'operational_scan_errors':errors,'vulnerability_counts':{name:counts[name] for name in SEVERITIES},
            'distinct_critical_advisory_ids':len({row['id'] for row in observed if row['severity']=='CRITICAL'}),
            'critical_occurrences_with_reported_fix':sum(row['severity']=='CRITICAL' and bool(row['fixed']) for row in observed),
            'count_scope':'package/advisory occurrences across image references; not distinct exploitable production issues',
            'image_counts_by_reference_usage':scoped,
            'images':list(found.values()),'source_dependencies':source['dependencies'],
            'source_history_commits':source['history_commits'],'source_scan_time_utc':source['scan_time_utc'],
            'source_lockfile_coverage_complete':source['dependencies'].get('lockfiles_observed')==source['dependencies'].get('lockfiles_expected')
                if source['dependencies']['status']=='scanned' else False,
            'portainer_tls':tls_proof,
            'secret_scans':source['secret_scans'],'status':'blocked','stable_publication_allowed':False,
            'licenses_legally_cleared':False,'custom_builds_scanned':False,'non_amd64_images_scanned':False,
            'services_changed':False,'phase10_complete':False,'raw_reports_public':False}
