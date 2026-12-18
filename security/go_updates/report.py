"""Check original hosted archives offline and replace three reviewed roles."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from homelab.config import need
from security.go_updates import build, verify
from security.media_updates.verify import delta
from security.node_updates import report as node
from security.reconcile import summarize
from security.spawn_updates import report as prior

HISTORY = '0c35f00db89f4120962ccc38317f66a6d5b9e3dc61c9d401ae28ff6f9f3319de'


def baseline():
    rows = prior.baseline()
    raw = (ROOT/'docs/validation/cross-spawn-security.json').read_bytes().replace(b'\r\n',b'\n')
    need(build.digest(raw)==HISTORY,'Cross-spawn evidence drift')
    history = json.loads(raw)
    need(history['previous_lf_sha256']==prior.HISTORY and history['previous_summary']==summarize(rows.values()),
         'Invalid prior baseline')
    for name,p in history['profiles'].items():
        row = rows[prior.ROLES[name]]
        need(p['prior_image_id']==row['image_id'] and tuple(p['role'])==prior.ROLES[name],
             'Prior application identity changed')
        row.update(image_id=p['images']['candidate'],
                   severity_counts=p['scans']['candidate']['vulnerability_counts'],
                   critical_occurrences=[v for v in p['remaining_high_or_critical'] if v['severity']=='CRITICAL'])
    need(summarize(rows.values())==history['summary'],'Different cross-spawn totals')
    return rows


def review(name,source,rows):
    path,producer,url,checksum = source
    need(Path(path).is_file() and node.JOBS.fullmatch(url) and re.fullmatch(verify.spawn.HEX,checksum),
         'Require original ZIP, SHA256 and public job')
    digests = {}
    phases = verify.phases(name)
    members = node._read(name,Path(path),checksum,digests,phases=phases)
    r = members[name+'-proof.json']
    sboms = {k:members[name+'-'+k+'-sbom.json'] for k in phases}
    verify.verify(name,producer,r,sboms)
    profiles = {}
    for role in build.ROLES[name]:
        key = (3,name,'after-'+role)
        row = rows[key]
        src,dst = verify.keys(role)
        need(row['reference']==r['policy_input']['after'][role],'Reference changed')
        if role=='kuma':
            earlier = json.loads((ROOT/'docs/validation/cross-spawn-security.json').read_bytes())['profiles'][name]
            need(earlier['os_build']==r['lineage']['os_build'] and earlier['images']['candidate']==row['image_id']
                 and earlier['contexts']['candidate']['files']==r['contexts'][src]['files']
                 and earlier['contexts']['original']['files']==r['lineage']['node_context']['files'],
                 'Different rebuild inputs')
        else:
            need(row['image_id']==r['images'][src],'Prior Matrix image mismatch')
        original,candidate = (r['scans'][k] for k in (src,dst))
        high = [v for v in candidate['vulnerabilities'] if v['severity'] in ('HIGH','CRITICAL')]
        original_go = verify.go_findings(original,sboms[src]['sbom'])
        candidate_go = verify.go_findings(candidate,sboms[dst]['sbom'])
        go = [v for v in original_go if v['package']=='stdlib']
        profiles[role] = dict(role=list(key),previous_image_id=row['image_id'],previous_counts=row['severity_counts'],
                              before=src,after=dst,original_runtimes=verify.BASE[role],
                              candidate_runtimes=dict.fromkeys(verify.BASE[role],verify.GO),
                              original_stdlib_findings=go,
                              original_module_findings=[v for v in original_go if v['package']!='stdlib'],
                              candidate_go_findings=candidate_go,
                              stdlib_removed_by_severity=dict(Counter(v['severity'] for v in go)),
                              removed=delta(original,candidate),added=delta(candidate,original),
                              remaining_high_or_critical=high)
        row.update(image_id=r['images'][dst],severity_counts=candidate['vulnerability_counts'],
                   critical_occurrences=[v for v in high if v['severity']=='CRITICAL'])
    data = {k:r[k] for k in ('controller_commit','lock_sha256','images','contexts','policy_input','checks',
                              'details','scanner_version','scan_time_utc','frozen_databases','lineage','runtime_smoke')}
    return dict(data,job=url,archive_sha256=checksum,member_sha256=digests,comparisons=profiles,
                scans={k:{f:s[f] for f in ('vulnerability_counts','license_occurrences','package_count',
                                            'canonical_report_sha256')} for k,s in r['scans'].items()})


def report(inputs):
    need(set(inputs)==set(build.ROLES),'Both application jobs required')
    rows = baseline()
    earlier = summarize(rows.values())
    profiles = {k:review(k,v,rows) for k,v in inputs.items()}
    jobs = [node.JOBS.fullmatch(p['job']) for p in profiles.values()]
    need(len({m[2] for m in jobs})==len({p['archive_sha256'] for p in profiles.values()})==2,
         'Reused job or archive')
    need(len({m[1] for m in jobs})==len({(m[1],p['controller_commit']) for m,p in zip(jobs,profiles.values())}),
         'Conflicting commits for the same workflow run')
    compared = [v for p in profiles.values() for v in p['comparisons'].values()]
    return dict(kind='homelab-go-runtime-review-v1',platform='linux/amd64',profiles=profiles,
                previous_lf_sha256=HISTORY,previous_summary=earlier,summary=summarize(rows.values()),
                stdlib_removed_by_severity=dict(Counter(v['severity'] for c in compared
                                                        for v in c['original_stdlib_findings'])),
                go_removed_by_severity=dict(Counter(v['severity'] for c in compared
                                                    for v in c['original_stdlib_findings']+c['original_module_findings'])),
                total_recovery_checks=sum(len(p['checks']) for p in profiles.values()),
                mixed_date_comparison=True,retained_historical_roles=len(rows)-len(compared),
                github_job_and_zip_metadata='operator-supplied',automatic_promotion_allowed=False,
                live_images_scanned=False,stable_publication_allowed=False,**dict.fromkeys(verify.SCOPE,False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in build.ROLES:
        parser.add_argument('--'+name,nargs=4,required=True,metavar=('ZIP','PRODUCER','JOB_URL','ZIP_SHA256'))
    print(json.dumps(report(vars(parser.parse_args())),sort_keys=True,indent=2,allow_nan=False))
