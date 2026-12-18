"""Reconcile the verified single-role result with the previous Go comparison."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from homelab.config import need
from security.go_updates import report as previous
from security.kuma_updates import build, verify
from security.media_updates.verify import delta
from security.node_updates import report as node
from security.reconcile import summarize

HISTORY = 'a5e19fdf57c9c1e08f6007b6202da1c64e69279639ff167e1202fab7d14bfc3c'
ROLE = (3,'kuma','after-kuma')


def baseline():
    rows = previous.baseline()
    raw = (ROOT/'docs/validation/go-runtime-security.json').read_bytes().replace(b'\r\n',b'\n')
    need(build.packages.digest(raw)==HISTORY,'Earlier evidence changed')
    history = json.loads(raw)
    need(history['previous_lf_sha256']==previous.HISTORY and
         history['previous_summary']==summarize(rows.values()),'Invalid prior baseline')
    for profile in history['profiles'].values():
        for c in profile['comparisons'].values():
            row = rows[tuple(c['role'])]
            need(row['image_id']==c['previous_image_id'],'Role drift')
            row.update(image_id=profile['images'][c['after']],
                       severity_counts=profile['scans'][c['after']]['vulnerability_counts'],
                       critical_occurrences=[v for v in c['remaining_high_or_critical'] if v['severity']=='CRITICAL'])
    need(history['summary']==summarize(rows.values()),'Previous totals differ')
    return rows,history['profiles']['kuma']


def report(path,producer,url,checksum):
    need(Path(path).is_file() and node.JOBS.fullmatch(url) and re.fullmatch(verify.HEX,checksum),
         'Original ZIP, job and digest required')
    digests = {}
    members = node._read('kuma',Path(path),checksum,digests,phases=verify.PHASES)
    r = members['kuma-proof.json']
    sboms = {k:members['kuma-'+k+'-sbom.json'] for k in verify.PHASES}
    verify.verify(producer,r,sboms)
    rows,history = baseline()
    earlier = summarize(rows.values())
    row = rows[ROLE]
    need(r['policy_input']==history['policy_input'] and r['lineage']['os_build']==history['lineage']['os_build']
         and r['lineage']['node_context']['files']==history['lineage']['node_context']['files']
         and r['lineage']['js_context']['files']==history['contexts']['original']['files']
         and all(r['contexts']['original'][k]==history['contexts']['candidate'][k]
                 for k in ('recipe','flags','builder','lock','helper_sha256')),'Unmatched prior inputs')
    old,new = (r['scans'][k] for k in ('original','candidate'))
    targets = [v for v in old['vulnerabilities'] if v['package']=='mongodb' or
               (v['package']=='tar' and v['installed'] in ('6.2.1','7.5.22'))]
    high = [v for v in new['vulnerabilities'] if v['severity'] in ('HIGH','CRITICAL')]
    data = {k:r[k] for k in ('controller_commit','lock_sha256','images','contexts','policy_input','checks',
                             'details','scanner_version','scan_time_utc','frozen_databases','lineage',
                             'archive_roundtrip','runtime_smoke')}
    data.update(job=url,archive_sha256=checksum,member_sha256=digests,role=list(ROLE),
                previous_image_id=row['image_id'],previous_counts=row['severity_counts'],
                dependency_changes={k:[v['before'],v['package']['version']] for k,v in build.lock()['replacements'].items()},
                package_paths={k:'app/'+v['path'] for k,v in build.lock()['replacements'].items()},
                removed_npm='10.9.9',removed=delta(old,new),added=delta(new,old),
                original_target_findings=targets,targets_removed_by_severity=dict(Counter(v['severity'] for v in targets)),
                residual_system_tar=[v for v in new['vulnerabilities'] if v['package']=='tar'],
                remaining_high_or_critical=high,
                scans={k:{f:s[f] for f in ('vulnerability_counts','license_occurrences','package_count',
                                          'canonical_report_sha256')} for k,s in r['scans'].items()})
    row.update(image_id=r['images']['candidate'],severity_counts=new['vulnerability_counts'],
               critical_occurrences=[v for v in high if v['severity']=='CRITICAL'])
    return dict(kind='homelab-kuma-dependencies-review-v1',platform='linux/amd64',kuma=data,
                previous_lf_sha256=HISTORY,previous_summary=earlier,summary=summarize(rows.values()),
                application_checks=len(r['checks']),mongodb_observations=len(r['details']['mongodb']['observations']),
                mixed_date_comparison=True,retained_historical_roles=len(rows)-1,
                github_job_and_zip_metadata='operator-supplied',automatic_promotion_allowed=False,
                live_images_scanned=False,stable_publication_allowed=False,**dict.fromkeys(verify.node.SCOPE,False))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kuma',nargs=4,required=True,metavar=('ZIP','PRODUCER','JOB_URL','ZIP_SHA256'))
    print(json.dumps(report(*parser.parse_args().kuma),sort_keys=True,indent=2,allow_nan=False))
