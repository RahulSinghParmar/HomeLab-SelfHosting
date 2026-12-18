"""Re-check three unmodified job archives without running containers or unpacking code."""
import argparse
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from homelab.config import need
from security.media_updates import report as previous
from security.media_updates.verify import delta
from security.node_updates import report as node
from security.reconcile import summarize
from security.spawn_updates import build, verify

HISTORY = 'fedf3118baa7c3bffe655686fe234feb922c17f1784befa92efbefc0153a688a'
ROLES = {**node.ROLES,'seerr':(4,'media-request','after-seerr')}


def baseline():
    rows = previous.baseline()
    raw = (ROOT/'docs/validation/media-dependency-security.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha256(raw).hexdigest()==HISTORY,'Previous ledger changed')
    report = json.loads(raw)
    need(report['previous_lf_sha256']==previous.PREVIOUS and summarize(rows.values())==report['previous_summary'],
         'Missing earlier evidence')
    for profile in report['profiles'].values():
        for variant,result in profile['comparisons'].items():
            row = rows[tuple(result['role'])]
            need(row['image_id']==result['previous_image_id'],'Earlier role changed')
            row.update(image_id=profile['images'][variant],
                       severity_counts=profile['scans'][variant]['vulnerability_counts'],
                       critical_occurrences=[v for v in result['remaining_high_or_critical'] if v['severity']=='CRITICAL'])
    need(summarize(rows.values())==report['summary'],'Previous comparison differs')
    return rows


def review(name,source,rows):
    path,producer,url,checksum = source
    need(Path(path).is_file() and node.JOBS.fullmatch(url) and re.fullmatch(verify.HEX,checksum),
         'Use the original ZIP, public job link and archive digest')
    digests = {}
    members = node._read(name,Path(path),checksum,digests,phases=verify.PHASES)
    r = members[name+'-proof.json']
    sboms = {k:members[name+'-'+k+'-sbom.json'] for k in verify.PHASES}
    verify.verify(name,producer,r,sboms)
    key = ROLES[name]
    prior = rows[key]
    if name=='seerr':
        need(prior['image_id']==r['images']['original'],'Publisher baseline changed')
    else:
        prior_record = json.loads((ROOT/'docs/validation/node-dependency-security.json').read_bytes())['profiles'][name]
        need(prior['reference']==r['policy_input']['after'][name]
             and prior_record['images']['candidate']==prior['image_id']
             and prior_record['context_sha256']['parent']==(
                 r['perl_build']['context']['sha256'] if name=='affine' else r['os_build']['context']['sha256']),
             'Rebuilt parent differs from prior inputs')
    need(datetime.fromisoformat(r['scan_time_utc']).utcoffset()==timedelta(0),'Expected UTC')
    scans = r['scans']
    summary = {k:r[k] for k in ('controller_commit','lock_sha256','images','contexts','policy_input','checks',
                                'details','scanner_version','scan_time_utc','frozen_databases','os_build','perl_build')}
    high = [v for v in scans['candidate']['vulnerabilities'] if v['severity'] in ('HIGH','CRITICAL')]
    summary.update(role=list(key),job=url,archive_sha256=checksum,member_sha256=digests,
                   prior_image_id=prior['image_id'],prior_counts=prior['severity_counts'],
                   removed=delta(scans['original'],scans['candidate']),
                   added=delta(scans['candidate'],scans['original']),
                   remaining_high_or_critical=high, runtime_smoke=r['runtime_smoke'],
                   scans={k:{f:s[f] for f in ('vulnerability_counts','license_occurrences',
                                              'package_count','canonical_report_sha256')} for k,s in scans.items()})
    prior.update(image_id=r['images']['candidate'],severity_counts=scans['candidate']['vulnerability_counts'],
                 critical_occurrences=[v for v in high if v['severity']=='CRITICAL'])
    return summary


def report(inputs):
    need(set(inputs)==set(ROLES),'Each profile requires its own archive')
    rows = baseline()
    earlier = summarize(rows.values())
    profiles = {k:review(k,v,rows) for k,v in inputs.items()}
    jobs = [node.JOBS.fullmatch(p['job']) for p in profiles.values()]
    need(len({m[2] for m in jobs})==len({p['archive_sha256'] for p in profiles.values()})==3,
         'Reused job or archive')
    need(len({m[1] for m in jobs})==len({(m[1],p['controller_commit']) for m,p in zip(jobs,profiles.values())}),
         'Conflicting commits for the same workflow run')
    return {'kind':'homelab-cross-spawn-review-v1','platform':'linux/amd64','profiles':profiles,
            'previous_lf_sha256':HISTORY,'previous_summary':earlier,'summary':summarize(rows.values()),
            'verified_copies':sum(len(build.paths(n,'7.1.2')) for n in profiles),
            'total_recovery_checks':sum(len(p['checks']) for p in profiles.values()),
            'mixed_date_comparison':True,'retained_historical_roles':len(rows)-len(profiles),
            'github_job_and_zip_metadata':'operator-supplied','automatic_promotion_allowed':False,
            'live_images_scanned':False,'stable_publication_allowed':False,**dict.fromkeys(verify.node.SCOPE,False)}


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ROLES:
        parser.add_argument('--'+name,nargs=4,required=True,metavar=('ZIP','PRODUCER','JOB_URL','ZIP_SHA256'))
    print(json.dumps(report(vars(parser.parse_args())),sort_keys=True,indent=2,allow_nan=False))
